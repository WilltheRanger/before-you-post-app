"""Does a whole fix work with the real Google models? One command, for before a demo and after a big change.

    GEMINI_API_KEY=... python scripts/live_test.py --rehearse    # online, Decisions calls can be billed
    GEMINI_API_KEY=... python scripts/live_test.py               # the real thing: about $1 and four minutes
    GEMINI_API_KEY=... python scripts/live_test.py --only porch --record    # and the app's sample plays this answer

The rehearsal fixes a drawing. A made-up Gemini answers, but every request goes to Google first, to ask whether it
would have taken it: looks and image edits through its free token counter, and questions to Decisions as they are,
which costs a cent, or nothing while the credits are used up, because Google checks the format before the money. A
wrong field or a renamed model shows up here without paying for a single picture.

The real thing sends the app's own sample photos through the server, one after the other and the way the app does,
and says for each whether it passed, how long it took and what it cost. It stops at --budget-usd. The photos before
and after go to out/live-test/, because only a person can say whether a fix looks right. Nearby towns are made up,
so it doesn't need the map, and there is no photo of a teammate's home in it.

Somebody who tries the porch in the app sees a recording: what the server answered, line by line, and the photo it sent
back. --record makes a new one (web/src/assets/recordings/), if the photo passes. Do that when a fix comes out
differently from the recording, so that the app doesn't show something the server no longer does.

Google is asked everything afresh, unless --replay lets it take answers that are already paid for (scripts/replay.py).

The Claude cloud environment puts the real key in on the way: GEMINI_API_KEY=dummy.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import logging
import statistics
import sys
import tempfile
import time
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from byp.app import create_app  # noqa: E402
from byp.config import Settings  # noqa: E402
from byp.fix.edit_loop import LEVELS, SIGN_KINDS  # noqa: E402
from byp.fix.own_reader import read_jpeg  # noqa: E402
from byp.fix.standins import lettering_leaks  # noqa: E402
from byp.images import Box, encode_jpeg  # noqa: E402
from byp.providers.base import Status  # noqa: E402
from byp.providers.planner import Candidate  # noqa: E402
from scripts.cost_of_a_fix import DRAWINGS, PLATE, SIGN, Drawing, FakeGemini, draw  # noqa: E402
from scripts.replay import PLACE, Tape, porch  # noqa: E402

PHOTOS = Path(__file__).resolve().parents[2] / "web/src/assets/photos"
OUT = Path(__file__).resolve().parents[1] / "out/live-test"
RECORDINGS = PHOTOS.parent / "recordings"
TRIED = ("porch.webp",)  # the photos that people can try in the app, and that the server fixes for real
# What the app reads of each line of the answer. The rest says how fast it was and which request it was.
READ = {
    "found": ("clues",),
    "fixed": ("kind", "box"),
    "checking": (),
    "again": (),
    "result": ("fixes", "not_fixed", "before", "after"),
}
Phone = httpx.AsyncClient  # talks to our server; the clients made later talk to Google
NO_MONEY = 402


@dataclass(frozen=True)
class Step:
    name: str
    about: str
    photo: str  # one of the app's samples
    drawing: Drawing  # what the rehearsal fixes instead
    changes: frozenset[str]  # what has to be changed in it
    level: str = "normal"
    located: bool = True


STEPS = (
    Step("porch", "the porch, sent the way the app does", "porch.webp", DRAWINGS["front porch"], frozenset({"street_sign"})),
    Step("again", "that fixed porch, sent once more", "porch-fixed.webp", DRAWINGS["front porch"], frozenset()),
    Step("nowhere", "street signs, without a location", "row/street-sign.webp", DRAWINGS["front porch"],
         frozenset({"street_sign"}), located=False),
    Step("plate", "a car's plate", "row/car-plate.webp", Drawing((PLATE,)), frozenset({"license_plate"})),
    Step("strong", "a front door, on Strong", "row/house-number.webp", DRAWINGS["front porch"],
         frozenset({"house_number"}), level="strong"),
)
WORDS = "words"  # the last step: is a number on a door or on a shirt?
DOOR, DOOR_BOX = "row/house-number.webp", Box(0.375, 0.29, 0.445, 0.415)


class Line:
    """The line to Google. It counts what goes over it, and keeps no photo and no answer."""

    def __init__(self, stand_in: FakeGemini | None = None) -> None:
        self.stand_in = stand_in  # answers in a rehearsal, where Google is only asked what it would take
        self.seconds: dict[str, list[float]] = defaultdict(list)  # per model, for the requests that were answered
        self.refused: Counter[tuple[str, int, str]] = Counter()  # model, status and what Google says is wrong

    @contextmanager
    def listening(self):
        """Every client made inside talks to Google over this line."""
        line, real = self, httpx.AsyncClient
        google = real(timeout=60) if self.stand_in else None

        class Heard(real):
            def __init__(self, **kwargs) -> None:
                if google:
                    kwargs["transport"] = httpx.MockTransport(lambda request: line.rehearse(google, request))
                super().__init__(**kwargs)

            async def send(self, request, **kwargs):
                began = time.perf_counter()
                response = await super().send(request, **kwargs)
                await response.aread()
                line.note(_model(request), response, time.perf_counter() - began)
                return response

        httpx.AsyncClient = Heard
        try:
            yield
        finally:
            httpx.AsyncClient = real

    async def rehearse(self, google: httpx.AsyncClient, request: httpx.Request) -> httpx.Response:
        """The stand-in's answer if Google would have taken the request, and what Google says if not."""
        url, body = str(request.url), json.loads(request.content)
        if not url.endswith("/decisions"):
            url = url.replace(":generateContent", ":countTokens")
            body = {"generateContentRequest": {"model": f"models/{_model(request)}", **body}}
        said = await google.post(url, json=body, headers={"x-goog-api-key": request.headers["x-goog-api-key"]})
        if said.status_code in (200, NO_MONEY):
            return self.stand_in(request)
        return httpx.Response(said.status_code, content=said.content)

    def note(self, model: str, response: httpx.Response, seconds: float) -> None:
        if response.status_code == 200:
            self.seconds[model].append(seconds)
            return
        try:
            words = str(response.json()["error"]["message"]).split("\n")[0]
        except (ValueError, KeyError, TypeError):
            words = ""
        self.refused[model, response.status_code, words[:200]] += 1


def _model(request: httpx.Request) -> str:
    if request.url.path.endswith("/decisions"):
        return json.loads(request.content)["model"]
    return request.url.path.rsplit("/", 1)[-1].partition(":")[0]


class Lost(logging.Handler):
    """Image edits that were paid for and thrown away, from the server's log."""

    def __init__(self) -> None:
        super().__init__()
        self.why: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        kind, _, why = record.getMessage().partition("=")
        if kind == "edit lost":
            self.why.append(why)


async def send(app, photo: bytes, step: Step) -> list[dict]:
    """The app's own request (web/src/lib/api.ts), and every line of the answer. The last one is the result."""
    form = {"level": step.level, **dict.fromkeys(("consent", "consent_original", "age_18_plus", "stream"), "true")}
    if step.located:
        form |= {**{k: str(v) for k, v in PLACE.items()}, "compare": "true"}
    async with Phone(transport=httpx.ASGITransport(app=app), base_url="http://server", timeout=None) as phone:
        response = await phone.post("/v1/fix", data=form, files={"image": ("photo", photo, "image/jpeg")})
    if response.status_code != 200:
        return [{"type": "error", "detail": f"{response.status_code} {response.json().get('detail')}"}]
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def complaints(step: Step, result: dict, still: int, lost: list[str]) -> list[str]:
    """What isn't as it should be, in words."""
    if result["type"] != "result":
        return [f"no answer: {result.get('detail')}"]
    after, wrong = result["after"], []
    if not (after["passed"] if step.located else after["reasons"] == ["no_location"]):
        wrong.append("did not pass: " + ", ".join(after["reasons"]))
    if untouched := step.changes - {f["kind"] for f in result["fixes"]}:
        wrong.append("not changed: " + ", ".join(sorted(untouched)))
    if plain := {f["kind"] for f in result["fixes"] if f["action"] == "filled"} & SIGN_KINDS:
        wrong.append("left without lettering: " + ", ".join(sorted(plain)))
    # (Normal leaves the view in on purpose.)
    if left := sorted(n["kind"] for n in result["not_fixed"] if n["reason"] != "part_of_the_scene"):
        wrong.append("still there: " + ", ".join(left))
    if still:
        wrong.append(f"{still} real sign(s) can still be read")
    if lost:
        wrong.append("edits thrown away: " + ", ".join(f"{why} x{n}" for why, n in Counter(lost).items()))
    return wrong


async def still_readable(finders, before: bytes, after: bytes) -> int:
    """How many of the signs that our own reader reads on the photo it can still read on the fixed one."""
    was, now = await read_jpeg(finders, before) or [], await read_jpeg(finders, after) or []
    return sum(bool(w.text) and any(n.text and lettering_leaks(w.kind, n.text, w.text) for n in now) for w in was)


def side_by_side(before: bytes, after: bytes) -> Image.Image:
    a, b = (Image.open(io.BytesIO(data)).convert("RGB") for data in (before, after))
    out = Image.new("RGB", (a.width + b.width + 12, max(a.height, b.height)), "white")
    out.paste(a, (0, 0))
    out.paste(b, (a.width + 12, 0))
    return out


def record(photo: str, lines: list[dict], after: bytes) -> None:
    """Keep an answer for the app to play: its lines in their order, and the fixed photo as large as the sample."""
    name, today = Path(photo).stem, date.today()
    kept = [{key: line[key] for key in ("type", *READ[line["type"]])} for line in lines]
    kept[-1]["after"] = {key: value for key, value in kept[-1]["after"].items() if key != "timings_ms"}
    RECORDINGS.mkdir(parents=True, exist_ok=True)
    said = ",\n    ".join(json.dumps(line) for line in kept)
    (RECORDINGS / f"{name}.json").write_text(f'{{\n  "on": "{today:%b} {today.day}",\n  "lines": [\n    {said}\n  ]\n}}\n')
    with Image.open(PHOTOS / photo) as original:
        size = original.size
    fixed = Image.open(io.BytesIO(after)).convert("RGB").resize(size, Image.LANCZOS)
    fixed.save(RECORDINGS / f"{name}.webp", quality=90, method=6)


def shirt() -> tuple[np.ndarray, Box]:
    """A drawn shirt with a number on it, and where the number is."""
    img = Image.new("RGB", (900, 900), (214, 220, 224))
    pen = ImageDraw.Draw(img)
    sleeves = [(300, 170), (120, 300), (190, 420), (290, 360), (290, 780), (610, 780), (610, 360), (710, 420), (780, 300), (600, 170)]
    pen.polygon(sleeves, fill=(176, 40, 48))
    pen.ellipse((370, 120, 530, 220), fill=(214, 220, 224))  # the neck
    pen.text((450, 480), "23", font=ImageFont.load_default(size=230), fill=(245, 245, 240), anchor="mm")
    return np.asarray(img), Box(0.33, 0.42, 0.67, 0.65)


async def door_or_shirt(planner, door: tuple[np.ndarray, Box], clothes: tuple[np.ndarray, Box]) -> list[str]:
    """The question about writing that only our own reader saw. A house number has to count, a shirt's must not."""
    wrong = []
    for (rgb, box), counts, where in ((door, True, "a front door"), (clothes, False, "a shirt")):
        plan = await planner.plan(rgb, [Candidate("house_number", box, "unsure")], [])
        if plan.status is not Status.OK:
            wrong.append(f"no answer about {where}: {plan.detail or plan.status.value}")
        elif bool(plan.edits) is not counts:
            wrong.append(f"a number on {where} {'does not count' if counts else 'counts as a clue'}")
    return wrong


def pixels(jpeg: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(jpeg)).convert("RGB"))


def sample(name: str) -> bytes:
    """One of the app's own sample photos, as a phone would send it."""
    return porch() if name == "porch.webp" else encode_jpeg(Image.open(PHOTOS / name).convert("RGB"), 95)


async def main(argv: list[str] | None = None) -> int:
    names = [*(step.name for step in STEPS), WORDS]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rehearse", action="store_true", help="check request formats online (Decisions calls can be billed)")
    ap.add_argument("--only", default=",".join(names), help=f"some of {','.join(names)}")
    ap.add_argument("--budget-usd", type=float, default=2.0)
    ap.add_argument("--replay", action="store_true", help="don't pay again for an answer kept by scripts/replay.py")
    ap.add_argument("--record", action="store_true", help="the app's sample plays this answer from now on")
    args = ap.parse_args(argv)
    if args.record and args.rehearse:
        ap.error("a rehearsal is made up, and the app plays only what really happened")
    only = args.only.split(",")
    if unknown := set(only) - set(names):
        ap.error(f"no such part: {', '.join(sorted(unknown))}")
    settings = Settings()
    if not settings.gemini_api_key:
        print("GEMINI_API_KEY is not set")
        return 2
    # The server's own settings, but not its bot check, its database or its daily limit: the tape has a budget.
    # Our own reader has nothing to read on a drawing.
    settings = replace(settings, providers="live", finders="" if args.rehearse else settings.finders or "text,barcodes",
                       turnstile_secret="", supabase_url="", daily_spend_limit_usd=float("inf"))  # fmt: skip
    line = Line(FakeGemini(DRAWINGS["front porch"]) if args.rehearse else None)
    with tempfile.TemporaryDirectory() as nothing_kept:
        tape = Tape(args.budget_usd, None if args.replay and not args.rehearse else Path(nothing_kept))
        with line.listening():
            check, fixer = tape.build(settings)
        app = create_app(settings, check, fixer)
        if not check.finders and not args.rehearse:
            print('Our own reader is not installed here, so it is left out: pip install -e ".[fix]"')
        lost = Lost()
        logging.getLogger("byp").addHandler(lost)
        try:
            bad = await run(only, app, fixer, line, tape, lost, recording=args.record)
        finally:
            logging.getLogger("byp").removeHandler(lost)
    if tape.turned_down[NO_MONEY]:
        print("The Gemini credits are used up, so this stopped. Nothing is billed without them. An adult can add some at")
        print("https://aistudio.google.com/billing. Until then, --rehearse works.")
        return 2
    print("\nRequests to Google" + (", which would have taken" if args.rehearse else ""))
    for model, seconds in sorted(line.seconds.items()):
        speed = "" if args.rehearse else f"{statistics.median(seconds):6.1f} s each, the slowest {max(seconds):.1f} s"
        print(f"  {model:<22}{len(seconds):4}{speed}")
    for (model, status, words), n in line.refused.items():
        # Decisions doesn't know this field. Our code leaves it out from then on.
        expected = status == 400 and "'store'" in words
        # A live run asks again when Google is busy, and what comes of it is what counts.
        bad += args.rehearse and not expected
        print(f"  {model:<22}{n:4} refused with {status}: {words}{' (expected)' if expected else ''}")
    if not args.rehearse:
        print(f"\n{tape}\nBefore and after, side by side: {OUT}. Please look at them.")
    return 1 if bad else 0


async def run(only: list[str], app, fixer, line: Line, tape: Tape, lost: Lost, recording: bool = False) -> int:
    """How many parts were not as they should be."""
    rehearsal, bad, fixed = line.stand_in, 0, b""

    def report(name: str, about: str, wrong: list[str], began: float, spent: float) -> None:
        nonlocal bad
        bad += bool(wrong)
        bill = "" if rehearsal else f"{time.perf_counter() - began:5.0f} s{100 * (tape.paid_usd - spent):7.1f} cents"
        print(f"  {'LOOK' if wrong else 'ok':<6}{name:<9}{about:<39}{bill}  {'; '.join(wrong)}".rstrip(), flush=True)

    for step in STEPS:
        if step.name not in only:
            continue
        if step.name == "again" and fixed:
            photo = fixed
        elif rehearsal:
            photo, rehearsal.drawing = draw(step.drawing), step.drawing
            rehearsal.made_up = [""] * len(step.drawing.things)
        else:
            photo = sample(step.photo)
        if rehearsal:
            rehearsal.tiles = LEVELS[step.level].tiles(app.state.settings) ** 2
        began, spent, still = time.perf_counter(), tape.paid_usd, 0
        lost.why.clear()
        lines = await send(app, photo, step)
        result = lines[-1]
        if tape.turned_down[NO_MONEY]:
            return 0
        if result["type"] == "result":
            after = base64.b64decode(result["photo"].partition(",")[2])
            if step.name == "porch":
                fixed = after
            if step.name != "again":  # everything on that one is made up already
                still = await still_readable(fixer.finders, photo, after)
            if not rehearsal:
                OUT.mkdir(parents=True, exist_ok=True)
                side_by_side(photo, after).save(OUT / f"{step.name}.jpg", quality=92)
            if recording and step.photo in TRIED:
                if result["after"]["passed"] and not still:
                    record(step.photo, lines, after)
                    print(f"        The app plays this answer now: {RECORDINGS / Path(step.photo).stem}.json and .webp")
                else:
                    print("        Not recorded: the photo has to pass, with no real sign left to read")
        report(step.name, step.about, complaints(step, result, still, lost.why), began, spent)
    if WORDS in only:
        began, spent = time.perf_counter(), tape.paid_usd
        door, clothes = (pixels(sample(DOOR)), DOOR_BOX), shirt()
        if rehearsal:
            rehearsal.drawing, rehearsal.tiles = Drawing((SIGN,)), 0
            door, clothes = (pixels(draw(rehearsal.drawing)), SIGN.box), (pixels(draw(Drawing(()))), SIGN.box)
        wrong = await door_or_shirt(fixer.planner, door, clothes)
        report(WORDS, "is a number on a door or on a shirt?", wrong, began, spent)
    return bad


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
