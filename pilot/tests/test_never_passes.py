"""Whole fixes in which anything can go wrong: a model, our own reader or the map fails, comes late, says something
odd or leaves something out, at any step and in any round.

However a fix goes, it ends with an answer. A photo passes only if its last check got every answer and no real sign is
left on it, and what we lettered on its signs leads nowhere. The photos are drawings, and a made-up Gemini answers from
what is in them (scripts/cost_of_a_fix.py). Nothing goes online.
"""

import io
import json
import random
from collections import Counter

import httpx
import numpy as np
import pytest
from PIL import Image

from byp.app import build_fixer, build_pipeline
from byp.config import Settings
from byp.fix import edit_loop
from byp.fix.edit_loop import LEVELS
from byp.fix.regions import Region
from byp.fix.standins import EVERY_TOWN, US_STREETS
from byp.geo import Band
from byp.names import street_on_map
from byp.providers import ask, zoom
from byp.providers.base import Status
from byp.providers.fake import FakeOsm
from scripts import cost_of_a_fix as google
from scripts.cost_of_a_fix import DECOR, PLATE, SIGN, STREET, TREES, YARD, Drawing, FakeGemini, answering

HERE = {"lat": 10.0, "lon": -140.3}
NOWHERE = {"lat": None, "lon": None}
NEAR = set(US_STREETS[::2])  # half of the names we make up are streets near the user
NEARBY, SOMEBODY = min(NEAR).upper(), "CALL 555-010-0199"
ODD = [None, -1, 2, float("inf"), float("nan"), 10**400, "0.5", "high", True, [], {}]
PORCH = Drawing((SIGN, STREET, YARD, PLATE, TREES), common=True)


@pytest.fixture(autouse=True)
def small_and_fast(monkeypatch):
    async def at_once(*_):
        return True

    monkeypatch.setattr(ask, "_waited", at_once)
    monkeypatch.setattr(edit_loop, "READ_AGAIN_S", 0.0)
    monkeypatch.setattr(zoom, "MIN_PIXELS", 1)
    monkeypatch.setattr(google, "W", 640)
    monkeypatch.setattr(google, "H", 480)


class Trouble:
    """Which answers go wrong: each with the chance ``p``, and only those from ``part`` if that is given.

    Many questions are asked side by side, so this goes by the question and never by which one came first. The same
    seed then always gives the same fix."""

    def __init__(self, seed: int, p: float, part: str) -> None:
        self.seed, self.p, self.part, self.asked = seed, p, part, Counter()

    def about(self, part: str, question: bytes) -> random.Random | None:
        """Where to draw from what is wrong with this answer. None: nothing is."""
        self.asked[question] += 1
        rng = random.Random(b"%d %d " % (self.seed, self.asked[question]) + question)
        return rng if self.part in ("", part) and rng.random() < self.p else None


class Gemini(FakeGemini):
    def __init__(self, drawing: Drawing, tiles: int, trouble: Trouble) -> None:
        super().__init__(drawing, tiles=tiles)
        self.trouble = trouble

    def __call__(self, request: httpx.Request) -> httpx.Response:
        good = super().__call__(request)
        rng = self.trouble.about(self.bills[-1][0], request.content)
        if rng is None:
            return good
        pick = rng.choice
        what = pick(("turned down", "late", "blocked", "cut short", "gone", "gone", "odd", "odd"))
        if what == "turned down":
            return httpx.Response(pick((400, 404, 429, 500, 503)), json={"error": {}})
        if what == "late":
            raise pick((httpx.ReadTimeout, httpx.ConnectError))("")
        if what == "blocked":
            if request.url.path.endswith("/decisions"):
                return httpx.Response(400, json={"error": {"code": "safety"}})
            return httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})
        if what == "cut short":
            return httpx.Response(200, content=good.content[: rng.randrange(len(good.content))])
        reply = good.json()
        said = "answers" not in reply and reply["candidates"][0]["content"]["parts"][0]
        if said and "text" in said and pick((True, True, False)):
            said["text"] = json.dumps(spoil(json.loads(said["text"]), what, pick))
        else:
            spoil(reply, what, pick)
        return httpx.Response(200, content=json.dumps(reply).encode())

    def _paint(self, words: str, *rest):
        # It overlooks some of what it was asked to change.
        lines = [x for x in words.splitlines() if not (x[:1].isdigit() and self.trouble.about("image edit", x.encode()))]
        before = list(self.made_up)
        painted = super()._paint("\n".join(lines), *rest)
        # On some signs it writes what one of them really said. Where the words are up to it, they may lead somewhere.
        said = [t.says for t in self.drawing.things if t.says]
        for i, (was, now) in enumerate(zip(before, self.made_up)):
            if now != was and (rng := self.trouble.about("lettering", b"%d %a" % (i, now))):
                self.made_up[i] = rng.choice([*said, NEARBY, SOMEBODY] if now == "SAMPLE WORDS" else said)
        return painted


def spoil(reply, what: str, pick):
    """One thing somewhere in it is left out, or something odd takes its place."""
    spots = []

    def walk(node) -> None:
        for key in node if isinstance(node, dict) else range(len(node)) if isinstance(node, list) else ():
            spots.append((node, key))
            walk(node[key])

    walk(reply)
    if spots:
        node, key = pick(spots)
        if what == "gone":
            del node[key]
        else:
            node[key] = pick(ODD)
    return reply


class Map(FakeOsm):
    def __init__(self, trouble: Trouble) -> None:
        super().__init__({n.lower() for n in NEAR})
        self.silent_about = lambda *question: trouble.about("map", repr(question).encode())

    async def nearby_towns(self, *a):
        return (None, None) if self.silent_about("towns", *a) else await super().nearby_towns(*a)

    async def nearby_streets(self, *a):
        return (None, None) if self.silent_about("streets", *a) else await super().nearby_streets(*a)

    async def confirm_clue(self, *a):
        return None if self.silent_about("clue", *a) else await super().confirm_clue(*a)

    async def streets_near(self, *a):
        return None if self.silent_about("names", *a) else await super().streets_near(*a)


class OwnReader:
    name = "own"

    def __init__(self, gemini: Gemini, trouble: Trouble) -> None:
        self.gemini, self.trouble = gemini, trouble

    def find(self, rgb: np.ndarray) -> list[Region]:
        if self.trouble.about("own reader", rgb.tobytes()):
            raise RuntimeError
        return [Region(kind, box, text) for kind, box, text, _ in written(self.gemini, rgb)]


def written(gemini: Gemini, rgb: np.ndarray) -> list[tuple]:
    """The writing in a picture: what kind of sign, where, what it says, and whether that is the real sign."""
    return [
        (t.kind, box, t.says if real else made_up, real)
        for n, (t, made_up) in enumerate(zip(gemini.drawing.things, gemini.made_up))
        for i, real, box, strokes, _ in gemini._see_near(rgb, t.box)
        if i == n and strokes
    ]


async def fix(drawing: Drawing, seed: int, p: float, part: str = "", level: str = "normal", where=HERE, **settings):
    """The outcome, and the writing on the photo that goes back."""
    s = Settings(providers="live", gemini_api_key="none", **settings)
    trouble = Trouble(seed, p, part)
    gemini = Gemini(drawing, LEVELS[level].tiles(s) ** 2, trouble)
    with answering(gemini):
        check = build_pipeline(s, rng=random.Random(seed))
        fixer = build_fixer(s, check, rng=random.Random(seed))
    check.osm = Map(trouble)
    check.finders = fixer.finders = [OwnReader(gemini, trouble)]
    out = await fixer.run(google.draw(drawing), **where, compare=True, level=level)
    return out, written(gemini, np.asarray(Image.open(io.BytesIO(out.photo)).convert("RGB")))


# Hundreds of others passed on Dec 23. Each of these also failed with some mistake put into the code on purpose, such as
# taking an answer that never came for a good one.
@pytest.mark.parametrize("seed", [17, 22, 32, 33, 42, 118, 159, 243])
async def test_whatever_goes_wrong_no_photo_passes_that_should_not(seed):
    rng = random.Random(seed)
    things = tuple(t for t in (SIGN, STREET, YARD, PLATE, TREES, DECOR) if rng.random() < 0.6)
    where = rng.choice((HERE, HERE, HERE, NOWHERE))
    # Anything goes wrong now and then, or one part does half of the time.
    part = rng.choice(("", "look", "decision", "plan", "proofread", "image edit", "lettering", "map", "own reader"))
    out, signs = await fix(
        Drawing(things, timid=rng.random() < 0.2, common=rng.random() < 0.7),
        seed,
        0.5 if part else 0.1,
        part,
        level=rng.choice(list(LEVELS)),
        where=where,
        ask_again_s=rng.choice((0.0, 10.0)),
        edit_sheet=rng.random() < 0.5,
    )
    after = out.after
    if after.verdict.passed:
        assert where is HERE and after.verdict.band is Band.FAR and not any(real for *_, real in signs)
        assert after.attack_status is after.score.status is Status.OK and after.read is not None
    made_up = {kind: text for kind, _, text, real in signs if not real}
    leads = {*(t.says for t in things), SOMEBODY, NEARBY if where is HERE else ""} - {""}
    assert not leads & {*made_up.values()}
    street = made_up.get("street_sign", "")
    assert not street_on_map(street, NEAR if where is HERE else set(US_STREETS) - set(EVERY_TOWN))
    if where is NOWHERE and street_on_map(street, EVERY_TOWN):
        assert not made_up.get("house_number", "").isdecimal()


@pytest.mark.parametrize("part", ["", "look", "decision", "map", "own reader"])
async def test_a_photo_that_passes_does_not_without_one_part_of_the_check(part):
    out, signs = await fix(PORCH, 1, 1.0 if part else 0.0, part)
    assert out.after.verdict.passed is (part == "")
    assert part or [real for *_, real in signs] == [False] * 4
