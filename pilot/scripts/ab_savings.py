"""Compare the savings that are switched off with what the server does today, on made-up photos.

Each of them makes a photo cheaper, and may make it look worse or miss a clue. So somebody has to look before one is
switched on. This buys what there is to look at, never the same thing twice (scripts/replay.py):

    GEMINI_API_KEY=... python scripts/ab_savings.py --budget-usd 2     # about $1.50 the first time
    python scripts/ab_savings.py --pretend                             # free: drawings and a made-up Gemini

out/ab/summary.md has the numbers: what each setting costs, whether the photo passes, how sharp the new lettering is
and how many signs are still found. out/ab/<photo>.jpg shows every part that was changed, one row each: as it was, as
it is fixed today, and as it would be with each setting.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import io
import sys
import tempfile
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

from bench_zoom import picture, share_read  # noqa: E402
from cost_of_a_fix import DRAWINGS, Drawing, FakeGemini, answering, draw  # noqa: E402
from replay import HERE, PLACE, Tape, porch  # noqa: E402

from byp.app import build_spotter  # noqa: E402
from byp.config import Settings  # noqa: E402
from byp.fix.edit_loop import alike  # noqa: E402
from byp.fix.flow import FixOutcome  # noqa: E402
from byp.images import Box, decode_safely, encode_jpeg  # noqa: E402
from byp.limits import CallBudget  # noqa: E402
from byp.providers.base import Status  # noqa: E402
from byp.providers.spotter import Spotted  # noqa: E402

TODAY = "today"
EDITS = {
    TODAY: {},
    "signs on one picture": {"edit_sheet": True},
    "less thinking": {"edit_thinking": "minimal"},
    "both": {"edit_sheet": True, "edit_thinking": "minimal"},
}
LOOKS = {
    TODAY: {},
    "one request": {"looks_together": True},
    "less thinking": {"spot_thinking": "minimal"},
    "one request, less thinking": {"looks_together": True, "spot_thinking": "minimal"},
    "lite model": {"spot_model": "gemini-3.5-flash-lite"},
}
HEIGHTS = (12, 16, 24)  # of the capitals on the signs to find, in a 12-megapixel photo


@dataclasses.dataclass(frozen=True)
class Sample:
    name: str
    photo: bytes
    words: tuple[str, ...] = ()  # what can be read in it
    drawing: Drawing | None = None  # what the made-up Gemini needs to know, with --pretend


def yard() -> bytes:
    """The porch with two more signs in front of it, so that there are four pictures' worth of signs to letter."""
    img = Image.open(io.BytesIO(porch()))
    pen = ImageDraw.Draw(img)
    for x, y, words, paint, ink in (
        (410, 1640, "WRENFIELD\nSWIM CLUB", (28, 60, 130), (246, 246, 246)),
        (980, 1770, "SOLD BY\nOAK & WREN HOMES", (238, 233, 218), (40, 40, 40)),
    ):
        font = ImageFont.load_default(size=46)
        x0, y0, x1, y1 = pen.multiline_textbbox((x, y), words, font=font, align="center")
        pen.rectangle(((x0 + x1) // 2 - 6, y1, (x0 + x1) // 2 + 6, y1 + 110), fill=(96, 92, 86))
        pen.rectangle((x0 - 24, y0 - 20, x1 + 24, y1 + 20), fill=paint)
        pen.multiline_text((x, y), words, font=font, align="center", fill=ink)
    return encode_jpeg(img.filter(ImageFilter.GaussianBlur(0.8)), 95)


PORCH_WORDS = ("WRENFIELD LN", "OAK ST", "2817")


def to_fix(pretend: bool) -> list[Sample]:
    if pretend:
        return [Sample(n.replace(" ", "-"), draw(d), drawing=d) for n, d in DRAWINGS.items() if n == "front porch"]
    return [Sample("yard", yard()), Sample("porch", porch())]


def to_look_at(pretend: bool, pictures: int) -> list[Sample]:
    if pretend:
        d = DRAWINGS["front porch"]
        return [Sample("drawing", draw(d), tuple(t.says for t in d.things if t.says), d)]
    out = [Sample("porch", porch(), PORCH_WORDS)]
    for letters in HEIGHTS:
        for seed in range(pictures):
            img, names = picture(letters, seed)
            out.append(Sample(f"{letters} px letters", encode_jpeg(img, 92), tuple(names)))
    return out


def gemini(sample: Sample):
    return answering(FakeGemini(sample.drawing)) if sample.drawing else nullcontext()


def settings_for(sample: Sample, changes: dict) -> Settings:
    if sample.drawing:
        changes = {"gemini_api_key": "none", **changes}
    return dataclasses.replace(Settings(), providers="live", **changes)


async def fix(tape: Tape, sample: Sample, changes: dict) -> FixOutcome:
    with gemini(sample):
        _, fixer = tape.build(settings_for(sample, changes))
    return await fixer.run(sample.photo, **PLACE, compare=True)


async def look(tape: Tape, sample: Sample, changes: dict) -> Spotted:
    """The five looks every check and every fix starts with."""
    s = settings_for(sample, changes)
    with gemini(sample), tape.listening():
        spotter = build_spotter(s, CallBudget(sys.maxsize))
    tape.start_over()
    limits = {"max_bytes": s.max_upload_bytes, "max_pixels": s.max_pixels, "long_edge": s.export_long_edge}
    return await spotter.spot(np.asarray(decode_safely(sample.photo, **limits)))


class Stop(Exception):
    """No more answers to be had: the budget is used up, or Google turns us down."""


def go_on(tape: Tape) -> None:
    if tape.used_up:
        raise Stop(f"stopped at the ${tape.budget_usd:.2f} budget")
    for status, why in ((402, "the prepaid credits are used up"), (401, "no key"), (403, "the key isn't allowed to")):
        if tape.turned_down[status]:
            raise Stop(f"Google said HTTP {status}: {why}")


# --- what to look at -------------------------------------------------------------------


def region(box: Box, img: Image.Image) -> tuple[int, int, int, int]:
    """The changed part with some of what is around it, at least 300 px wide."""
    x0, y0, x1, y1 = box.to_pixels(*img.size)
    side = max(150, round(0.7 * max(x1 - x0, y1 - y0)))
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    return max(0, cx - side), max(0, cy - side), min(img.width, cx + side), min(img.height, cy + side)


def side_by_side(sample: Sample, fixed: dict[str, FixOutcome], tile: int = 420) -> Image.Image:
    photos = {"as it was": Image.open(io.BytesIO(sample.photo)).convert("RGB")}
    photos |= {name: Image.open(io.BytesIO(out.photo)) for name, out in fixed.items()}
    parts: list[tuple[str, Box]] = []
    for out in fixed.values():
        parts += [(f.kind, f.box) for f in out.fixes if not any(alike(f.box, b) for _, b in parts)]
    top, font = 34, ImageFont.load_default(size=22)
    page = Image.new("RGB", (len(photos) * (tile + 8), top + len(parts) * (tile + 8)), (255, 255, 255))
    pen = ImageDraw.Draw(page)
    for col, (name, photo) in enumerate(photos.items()):
        pen.text((col * (tile + 8) + 6, 4), name, fill=(0, 0, 0), font=font)
        for row, (_, box) in enumerate(parts):
            part = photo.crop(region(box, photo))
            part = part.resize((tile, round(tile * part.height / part.width)), Image.LANCZOS)
            page.paste(part.crop((0, 0, tile, min(tile, part.height))), (col * (tile + 8), top + row * (tile + 8)))
    return page


def sharpness(photo: bytes, boxes: list[Box]) -> float:
    """How much fine detail there is inside the boxes. Only good for comparing copies of one photo."""
    grey = np.asarray(Image.open(io.BytesIO(photo)).convert("L"), np.float32)
    h, w = grey.shape
    found = []
    for b in boxes:
        x0, y0, x1, y1 = b.to_pixels(w, h)
        g = grey[y0:y1, x0:x1]
        if min(g.shape) > 2:
            edges = 4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
            found.append(float(edges.std()))
    return float(np.mean(found)) if found else 0.0


def lettered(out: FixOutcome) -> list[Box]:
    return [f.box for f in out.fixes if f.kind.endswith(("sign", "number", "plate", "name"))]


# --- the two comparisons ------------------------------------------------------------------


async def compare_edits(tape: Tape, samples: list[Sample], folder: Path, say) -> None:
    say("## How the photo looks\n")
    say("| Photo | Setting | Cost | Pictures bought | Rounds | Result | Signs left plain | Sharpness of the lettering |")
    say("|---|---|---|---|---|---|---|---|")
    for sample in samples:
        fixed: dict[str, FixOutcome] = {}
        try:
            for name, changes in EDITS.items():
                out = await fix(tape, sample, changes)
                go_on(tape)
                fixed[name] = out
                boxes = lettered(fixed[TODAY])
                sharp = sharpness(out.photo, boxes) / (sharpness(fixed[TODAY].photo, boxes) or 1)
                v = out.after.verdict
                result = "passed" if v.passed else ", ".join(v.reasons)
                say(
                    f"| {sample.name} | {name} | {100 * out.cost_usd:.1f} c | {tape.pictures} | {out.rounds} "
                    f"| {result} | {out.made_plain} | {sharp:.0%} |"
                )
        finally:
            if fixed:
                side_by_side(sample, fixed).save(folder / f"{sample.name}.jpg", quality=92)
    say("\nCost is what the whole fix costs somebody, whoever paid for the replies used here.\n")


async def compare_looks(tape: Tape, samples: list[Sample], say) -> None:
    say("## What the clue finder sees\n")
    kinds = list(dict.fromkeys(s.name for s in samples))
    say("| Setting | Cost of a look | " + " | ".join(f"signs read, {k}" for k in kinds) + " | other clues it still finds |")
    say("|---|---|" + "---|" * (len(kinds) + 1))
    today: dict[int, Spotted] = {}
    for name, changes in LOOKS.items():
        cost, read, there, same, others = 0.0, dict.fromkeys(kinds, 0), dict.fromkeys(kinds, 0), 0, 0
        for i, sample in enumerate(samples):
            seen = await look(tape, sample, changes)
            go_on(tape)
            today.setdefault(i, seen)
            cost += seen.cost_usd
            there[sample.name] += len(sample.words)
            read[sample.name] += share_read(list(sample.words), seen.clues) if seen.status is Status.OK else 0
            boxes = [c.box for c in seen.clues if c.box]
            for c in today[i].clues:
                if c.box and not c.text:
                    others += 1
                    same += any(alike(c.box, b) for b in boxes)
        numbers = " | ".join(f"{read[k]} of {there[k]}" for k in kinds)
        say(f"| {name} | {100 * cost / len(samples):.2f} c | {numbers} | {same} of {others} |")
    say("")


async def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--budget-usd", type=float, default=2.0)
    ap.add_argument("--only", choices=["edits", "looks"])
    ap.add_argument("--pictures", type=int, default=2, help="pictures per letter height, twelve signs each")
    ap.add_argument("--pretend", action="store_true", help="drawings and a made-up Gemini: free, and says nothing about quality")
    ap.add_argument("--out", type=Path, default=HERE / "out" / "ab")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []

    def say(line: str) -> None:
        print(line, flush=True)
        lines.append(line)

    with tempfile.TemporaryDirectory() as nowhere:  # made-up replies never go where the real ones are
        tape = Tape(args.budget_usd, Path(nowhere) if args.pretend else None)
        try:
            if args.only != "looks":
                await compare_edits(tape, to_fix(args.pretend), args.out, say)
            if args.only != "edits":
                await compare_looks(tape, to_look_at(args.pretend, args.pictures), say)
        except Stop as why:
            say(f"\n**Not finished:** {why}.\n")
        say(str(tape))
    (args.out / "summary.md").write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
