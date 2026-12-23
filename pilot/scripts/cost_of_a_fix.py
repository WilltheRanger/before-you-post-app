"""What one photo costs, worked out without spending anything.

Runs the real check and the real fix against a made-up Gemini and drawings instead of photos: a coloured board with
strokes on it is a sign, a coloured patch is a tree or a hill, and editing one changes its colour. So the clue finder,
Decisions, the proofreader and the image model each answer from what is really in the picture they were sent. Every
request is counted and priced from its own pictures and words, at Google's prices.

    python scripts/cost_of_a_fix.py
    python scripts/cost_of_a_fix.py --day 2027-01-02      # once Gemini 3.8 Flash costs twice as much
    BYP_ZOOM=0 python scripts/cost_of_a_fix.py            # any setting of the server's

The number of calls is exact for these drawings. How long each model thinks (THINKS) is what it took on average for
200 live answers about made-up photos on Dec 22. The server's log has the real figure for every live photo (``usd=``).
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import dataclasses
import io
import json
import re
import sys
from collections import Counter
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import httpx
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from byp.app import build_fixer, build_pipeline  # noqa: E402
from byp.config import Settings  # noqa: E402
from byp.fix.edit_loop import LEVELS  # noqa: E402
from byp.fix.shape import SHAPES  # noqa: E402
from byp.images import Box, encode_jpeg  # noqa: E402
from byp.providers.fake import FakeOsm  # noqa: E402
from byp.providers.prices import IMAGE_TOKENS_1K, IMAGE_TOKENS_2K, decision_cost, reply_cost  # noqa: E402

W, H = 2048, 1536  # as large as a fixed photo goes back
GREY, WHITE = (128, 128, 128), (250, 250, 250)
IMAGE_TOKENS_IN = 1120  # any picture we send, whatever its size
# Tokens of thinking, on average. The look and the proofreader mostly don't. The image model on its own choice takes
# anything from 600 to 11,000, and 300 to 700 when it is asked for "minimal".
THINKS = {"look": 90, "read": 80, "edit": 2750}
THINKS_MINIMAL = 490


@dataclasses.dataclass(frozen=True)
class Thing:
    """A sign (it says something) or a part of the scenery (it doesn't)."""

    kind: str
    box: Box
    says: str = ""


@dataclasses.dataclass(frozen=True)
class Drawing:
    things: tuple[Thing, ...]
    stubborn: bool = False  # Decisions still knows the town whatever is changed
    timid: bool = False  # the image model hands scenery back as it was until it is told to try harder
    common: bool = False  # its scenery could be in many places: the photo passes with it as it is


SIGN = Thing("house_number", Box(0.42, 0.30, 0.52, 0.37), "4821")
STREET = Thing("street_sign", Box(0.06, 0.10, 0.22, 0.17), "EXAMPLE ST")
YARD = Thing("yard_sign", Box(0.66, 0.72, 0.80, 0.84), "ACME FOR MAYOR")
PLATE = Thing("license_plate", Box(0.24, 0.80, 0.34, 0.86), "ABC 1234")
TREES = Thing("vegetation", Box(0.60, 0.05, 0.92, 0.40))
HILLS = Thing("skyline", Box(0.24, 0.05, 0.56, 0.20))
TOWERS = Thing("skyline", Box(0.24, 0.24, 0.40, 0.29))  # far off: 0.8% of the photo
PEAK = Thing("landmark", Box(0.24, 0.24, 0.58, 0.62))
DECOR = Thing("yard_decor", Box(0.06, 0.55, 0.16, 0.68))
HOUSE = Thing("house", Box(0.42, 0.42, 0.90, 0.92))

DRAWINGS = {
    "nothing to fix": Drawing(()),
    "one house number": Drawing((SIGN,)),
    "house with trees": Drawing((SIGN, STREET, TREES), common=True),
    "house with palms": Drawing((SIGN, STREET, TREES)),
    "house with towers": Drawing((SIGN, STREET, TOWERS)),
    "unusual house": Drawing((SIGN, STREET, TOWERS, HOUSE)),
    "front porch": Drawing((SIGN, STREET, YARD, PLATE, TREES, DECOR), common=True),
    "porch with palms": Drawing((SIGN, STREET, YARD, PLATE, TREES, DECOR)),
    # As busy as Thursday's photos: until Dec 23 it took about eight pictures and 41 cents, too, at Normal and then Strong.
    "busy street": Drawing((SIGN, STREET, YARD, TOWERS, DECOR, TREES), stubborn=True),
    "shy image model": Drawing((SIGN, STREET, TREES, HILLS), timid=True),
    "never passes": Drawing((SIGN, STREET, TREES, HILLS), stubborn=True),
    "famous mountain": Drawing((PEAK, HILLS, TREES)),
}
# Boards and patches as they are in the photo, and once the image model has changed them.
REAL = [(225, 40, 40), (40, 170, 60), (50, 70, 225), (225, 190, 40), (190, 50, 200), (40, 190, 200)]
DONE = [tuple((v + 2 * 128) // 3 for v in c) for c in REAL]


def draw(drawing: Drawing) -> bytes:
    img = Image.new("RGB", (W, H), GREY)
    for i, t in enumerate(drawing.things):
        _patch(img, t.box, REAL[i], strokes=bool(t.says))
    # A little grain, like any photo.
    noise = np.random.default_rng(0).normal(0, 2, (H, W, 1))
    return encode_jpeg(Image.fromarray(np.clip(np.asarray(img) + noise, 0, 255).astype(np.uint8)), 95)


def _patch(img: Image.Image, box: Box, colour: tuple[int, int, int], strokes: bool) -> None:
    x0, y0, x1, y1 = box.to_pixels(*img.size)
    pen = ImageDraw.Draw(img)
    pen.rectangle((x0, y0, x1, y1), fill=colour)
    if strokes:
        w, h = x1 - x0, y1 - y0
        for i in range(5):
            left = x0 + w * (0.12 + 0.17 * i)
            pen.rectangle((left, y0 + 0.25 * h, left + 0.07 * w, y1 - 0.25 * h), fill=WHITE)


class FakeGemini:
    """Every Gemini endpoint the server uses, answering from the drawing it is shown."""

    def __init__(self, drawing: Drawing, day: date | None = None, tiles: int = 9) -> None:
        self.drawing, self.day = drawing, day
        self.tiles = tiles  # how many of the parts Decisions is asked about are only tiles of the grid
        self.made_up = ["" for _ in drawing.things]  # what the image model lettered on each sign
        self.bills: list[tuple[str, float]] = []  # what each request was for, and its price

    # --- what is in a picture ----------------------------------------------------------

    def _see(self, rgb: np.ndarray) -> list[tuple[int, bool, Box, bool, float]]:
        """Per thing in view: which, whether it is still the real one, where, whether it has strokes, its share."""
        n = len(self.drawing.things)
        if not n:
            return []
        step = max(1, max(rgb.shape[:2]) // 320)
        red, green, blue = (rgb[::step, ::step, c].astype(np.int16) for c in range(3))
        h, w = red.shape

        def near(colour: tuple[int, int, int], by: int) -> np.ndarray:
            r, g, b = colour
            return (abs(red - r) < by) & (abs(green - g) < by) & (abs(blue - b) < by)

        out = []
        white = near(WHITE, 40)
        for i in range(n):
            for real, colour in ((True, REAL[i]), (False, DONE[i])):
                ys, xs = np.nonzero(near(colour, 24))
                if len(ys) < 12:
                    continue
                # The middle of the patch, so stray pixels on a soft edge don't stretch it.
                x0, x1 = np.percentile(xs, (1, 99))
                y0, y1 = np.percentile(ys, (1, 99))
                if min(x1 - x0, y1 - y0) < 2:
                    continue  # the soft edge of a patch
                box = Box(x0 / w, y0 / h, (x1 + 1) / w, (y1 + 1) / h)
                inside = white[int(y0) : int(y1) + 1, int(x0) : int(x1) + 1]
                if len(ys) < 0.4 * inside.size:
                    continue  # not a patch: edges here and there where two others blend into this colour
                out.append((i, real, box, bool(inside.mean() > 0.05), len(ys) / (h * w)))
        return out

    def _see_near(self, rgb: np.ndarray, box: Box) -> list[tuple[int, bool, Box, bool, float]]:
        h, w = rgb.shape[:2]
        mx, my = 0.15 * (box.x1 - box.x0), 0.15 * (box.y1 - box.y0)
        x0, y0, x1, y1 = Box(box.x0 - mx, box.y0 - my, box.x1 + mx, box.y1 + my).clamp().to_pixels(w, h)
        part = rgb[y0:y1, x0:x1]
        ph, pw = part.shape[:2]
        return [
            (i, real, Box((x0 + b.x0 * pw) / w, (y0 + b.y0 * ph) / h, (x0 + b.x1 * pw) / w, (y0 + b.y1 * ph) / h), strokes, share)
            for i, real, b, strokes, share in self._see(part)
            if share > 0.1  # this close, the blurred edge of a patch has colours of its own
        ]

    def _known(self, i: int, real: bool, strokes: bool) -> bool:
        """Whether this still says where the photo was taken."""
        if self.drawing.things[i].says:
            return real and strokes
        return real or self.drawing.stubborn

    # --- the endpoints ------------------------------------------------------------------

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if request.url.path.endswith("/decisions"):
            return self._decide(body)
        model = request.url.path.rsplit("/", 1)[-1].partition(":")[0]
        parts = body["contents"][0]["parts"]
        words = "\n".join(p["text"] for p in [*parts, *body.get("systemInstruction", {}).get("parts", [])] if "text" in p)
        pictures = [_open(p["inline_data"]["data"]) for p in parts if "inline_data" in p]
        config = body.get("generationConfig", {})
        if "responseModalities" in config:
            reply, out, made = self._paint(words, pictures, config)
            what, thinks = "image edit", "edit"
        elif "Transcribe exactly" in words:
            reply, what, thinks, made = self._read(pictures), "proofread", "read", 0
            out = len(json.dumps(reply)) // 4
        else:
            reply, what, thinks, made = self._look(words, pictures[0]), "look", "look", 0
            out = len(json.dumps(reply)) // 4
        little = config.get("thinkingConfig", {}).get("thinkingLevel") == "minimal"
        usage = {
            "promptTokenCount": IMAGE_TOKENS_IN * len(pictures) + len(words) // 4,
            "candidatesTokenCount": out + made,
            "candidatesTokensDetails": [{"modality": "IMAGE", "tokenCount": made}, {"modality": "TEXT", "tokenCount": out}],
            "thoughtsTokenCount": THINKS_MINIMAL if little else THINKS[thinks],
        }
        self.bills.append((what, reply_cost(model, usage, unknown=float("nan"), on=self.day)))
        content = reply if made else [{"text": json.dumps(reply)}]
        return httpx.Response(
            200, json={"candidates": [{"finishReason": "STOP", "content": {"parts": content}}], "usageMetadata": usage}
        )

    def _look(self, words: str, picture: Image.Image) -> dict:
        close_up = "enlarged part" in words
        clues = []
        for i, real, b, strokes, _ in self._see(np.asarray(picture)):
            t = self.drawing.things[i]
            if t.says and not strokes or close_up and not t.says:
                continue
            clues.append(
                {
                    "kind": t.kind,
                    "text": (t.says if real else self.made_up[i]) if t.says else "",
                    "box_2d": [round(v * 1000) for v in (b.y0, b.x0, b.y1, b.x1)],
                }
            )
        return {"clues": clues}

    def _read(self, pictures: list[Image.Image]) -> dict:
        items = []
        for n, picture in enumerate(pictures, 1):
            seen = max(self._see(np.asarray(picture)), key=lambda s: s[4], default=None)
            text = ""
            if seen and seen[3]:
                text = self.drawing.things[seen[0]].says if seen[1] else self.made_up[seen[0]]
            items.append({"n": n, "text": text})
        return {"items": items}

    def _paint(self, words: str, pictures: list[Image.Image], config: dict) -> tuple[list, int, int]:
        img = pictures[0].copy()
        now = np.asarray(img)
        seen = self._see(now)
        sheet = "separate photos on a plain grey background" in words
        for line in words.splitlines():
            hit = re.match(r"\d+\. \[(\d+), (\d+), (\d+), (\d+)\]: ", line)
            if not hit:
                continue
            y0, x0, y1, x1 = (int(v) / 1000 for v in hit.groups())
            box = Box(x0, y0, x1, y1)
            if sheet:  # one thing can be on two of its photos, so look around this box only
                seen = self._see_near(now, box)
            here = [s for s in seen if _inside(s[2], box) > 0.5]
            for i, _, at, _, _ in here:
                t = self.drawing.things[i]
                if not t.says and self.drawing.timid and "barely changed" not in line:
                    continue
                blank = "take off every letter" in line
                if t.says and not blank:
                    exactly = re.search(r'exactly "([^"]*)"', line)
                    self.made_up[i] = exactly.group(1) if exactly else "SAMPLE WORDS"
                gone = "out completely" in line or "take the object out" in line
                m = 0.008  # a little over the edge, so no rim of the old colour is left
                over = Box(at.x0 - m, at.y0 - m, at.x1 + m, at.y1 + m).clamp()
                _patch(img, over, GREY if gone else DONE[i], strokes=bool(t.says) and not blank and not gone)
        asked = config.get("imageConfig") or {}
        big = asked.get("imageSize") == "2K"
        # It makes pictures in fourteen shapes, all with about as many pixels as a square of this size.
        w, h = img.size
        shape = SHAPES.get(asked.get("aspectRatio"), min(SHAPES.values(), key=lambda r: max(w / h / r, h * r / w)))
        wide = round((2048 if big else 1024) * shape**0.5)
        buf = io.BytesIO()
        img.resize((wide, round(wide / shape)), Image.BILINEAR).save(buf, "JPEG", quality=95)
        part = {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}
        return [part], 0, IMAGE_TOKENS_2K if big else IMAGE_TOKENS_1K

    def _decide(self, body: dict) -> httpx.Response:
        pictures = [_open(b["data"]) for b in body["input"] if b["type"] == "image"]
        words = sum(len(b.get("text", "")) for b in body["input"]) + len(json.dumps(body["questions"]))
        tokens = IMAGE_TOKENS_IN * len(pictures) + words // 4
        looks = [self._see(np.asarray(p)) for p in pictures]
        telling = [x for x in looks[0] if not (self.drawing.common and self.drawing.things[x[0]] == TREES)]
        whole = any(self._known(i, real, strokes) for i, real, _, strokes, _ in telling) or self.drawing.stubborn
        answers = {}
        named = len(pictures) - 1 - self.tiles
        for key, q in body["questions"].items():
            if key.startswith("leak_"):
                n = int(key[5:])
                much = 0.1 if n < named else 0.3  # a tile with just the edge of a tree in it says little
                leaks = any(self._known(i, r, s) and share > much for i, r, _, s, share in looks[1 + n])
                answers[key] = {"noul": 0.9 if leaks else 0.1}
            elif q["type"] == "noul":
                answers[key] = {"noul": 0.9 if key == "chk_searchable_town" and whole else 0.02}
            else:
                options = list(q["criteria"])
                likely = {"swap": 0.7, "right": 0.7}
                rest = (1 - sum(likely.get(o, 0) for o in options)) / max(1, sum(o not in likely for o in options))
                answers[key] = {"probabilities": {o: likely.get(o, rest) for o in options}}
        reply = {"answers": answers, "usage": {"total_input_tokens": tokens, "total_output_tokens": 0}}
        what = "plan" if any(k.startswith("leak_") for k in answers) else "decision"
        self.bills.append((what, decision_cost(body["model"], reply, unknown=float("nan"), on=self.day)))
        return httpx.Response(200, json=reply)


def _open(data: str) -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")


def _inside(a: Box, b: Box) -> float:
    w, h = min(a.x1, b.x1) - max(a.x0, b.x0), min(a.y1, b.y1) - max(a.y0, b.y0)
    return max(0.0, w) * max(0.0, h) / max(1e-9, (a.x1 - a.x0) * (a.y1 - a.y0))


@contextmanager
def answering(gemini: FakeGemini):
    """Every client made inside talks to ``gemini`` and to nobody else."""
    real = httpx.AsyncClient

    class Wired(real):
        def __init__(self, **kwargs) -> None:
            super().__init__(**{**kwargs, "transport": httpx.MockTransport(gemini)})

    httpx.AsyncClient = Wired
    try:
        yield
    finally:
        httpx.AsyncClient = real


@dataclasses.dataclass
class Bill:
    calls: Counter
    usd: float
    outcome: object  # what the fix or the check returned

    @property
    def edits(self) -> int:
        return self.calls["image edit"]


async def cost_of(drawing: Drawing, level: str = "normal", *, day: date | None = None, only_check: bool = False, **changes) -> Bill:
    """Run one photo through the server's own code and add up what it asked for."""
    settings = dataclasses.replace(Settings(), **{"providers": "live", "gemini_api_key": "none", **changes})
    gemini = FakeGemini(drawing, day, tiles=LEVELS[level].tiles(settings) ** 2)
    with answering(gemini):
        check = build_pipeline(settings)
        fixer = build_fixer(settings, check)
    check.osm = FakeOsm(set())  # a map on which nothing in the photo is nearby
    where = {"lat": 10.0, "lon": -140.3}
    if only_check:
        out = await check.run(draw(drawing), **where)
    else:
        out = await fixer.run(draw(drawing), **where, compare=True, level=level)  # what the app asks for
    return Bill(Counter(what for what, _ in gemini.bills), sum(usd for _, usd in gemini.bills), out)


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--day", type=date.fromisoformat, help="prices of this day, e.g. 2027-01-02")
    ap.add_argument("--level", default="normal,strong,max")
    ap.add_argument("--drawing", default="", help="only the drawings whose name holds this")
    args = ap.parse_args()
    kinds = ("image edit", "look", "decision", "plan", "proofread")
    print(f"{'drawing':<18}{'level':<8}" + "".join(f"{k + 's':>13}" for k in kinds) + f"{'cost':>9}  result")
    for name, drawing in DRAWINGS.items():
        if args.drawing not in name:
            continue
        for level in args.level.split(","):
            bill = await cost_of(drawing, level, day=args.day)
            v = bill.outcome.after.verdict
            print(
                f"{name:<18}{level:<8}" + "".join(f"{bill.calls[k]:>13}" for k in kinds)
                + f"{'$%.3f' % bill.usd:>9}  {'passed' if v.passed else 'did not pass'}"
                + (f" ({bill.outcome.stopped})" if bill.outcome.stopped else ""),
                flush=True,
            )
    bill = await cost_of(DRAWINGS["front porch"], day=args.day, only_check=True)
    print(f"\na check alone: {sum(bill.calls.values())} calls, ${bill.usd:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
