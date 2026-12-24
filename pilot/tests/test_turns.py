"""Many photos and one reader: a page of small print must not hold up everybody else's photo.

The reader works on one photo at a time, a few lines each turn. The second half needs the real one
(pip install -e ".[fix]").
"""

import asyncio
import importlib.util
import math
import random
import time

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from byp.fix import finders, own_reader, regions
from byp.fix.finders import Page, TextFinder, finish
from byp.fix.own_reader import Reading, read_lines
from byp.fix.regions import Region, merge
from byp.images import Box
from byp.providers.planner import FakePlanner

SMALL, PAGE = np.zeros((8, 8, 3), np.uint8), np.zeros((64, 8, 3), np.uint8)  # as many turns as eights in their height


class Turned:
    """A reader that notes who had a turn."""

    name = "text"

    def __init__(self):
        self.turns: list[int] = []
        self.seen: list[dict] = []

    def in_turns(self, rgb, seen):
        self.seen.append(seen)
        for _ in range(len(rgb) // 8):
            time.sleep(0.01)
            self.turns.append(len(rgb))
            yield
        return [Region("street_sign", Box(0, 0, 1, 1), f"{len(rgb)} EXAMPLE ST")]


async def test_a_photo_goes_between_two_turns_of_a_page():
    reader = Turned()
    page = asyncio.create_task(read_lines([reader], PAGE))
    await asyncio.sleep(0.02)
    small = await read_lines([reader], SMALL)
    assert not page.done() and [r.text for r in small] == ["8 EXAMPLE ST"]
    assert [r.text for r in await page] == ["64 EXAMPLE ST"]
    assert reader.turns.count(64) == 8 and reader.turns.index(8) <= 4


async def test_a_photo_that_takes_too_long_has_no_answer_and_no_more_turns(monkeypatch):
    reader = Turned()
    monkeypatch.setattr(own_reader, "LONGEST_READ_S", 0.05)
    assert await read_lines([reader], np.zeros((8000, 8, 3), np.uint8)) is None
    had = len(reader.turns)
    await asyncio.sleep(0.05)
    assert len(reader.turns) <= had + 1 < 1000  # one may have been under way


async def test_a_turn_finishing_at_the_photo_deadline_cannot_hide_the_timeout(monkeypatch):
    loop = asyncio.get_running_loop()
    turn = loop.create_future()
    # Both callbacks run before the reader resumes. No sleeps or worker timing involved.
    loop.call_soon(turn.set_result, None)
    monkeypatch.setattr(loop, "run_in_executor", lambda *_: turn)
    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0):
            await own_reader.in_turn(lambda: None)


async def test_what_was_seen_stays_with_its_own_photo():
    reader = Turned()
    one, other = (Reading([reader], FakePlanner()) for _ in range(2))
    for reading in (one, other, one):
        await reading.look(SMALL)
    a, b, c = reader.seen
    assert a is c is one.seen and b is other.seen and a is not b


# --- a page has half a million pairs of lines ------------------------------------------


def one_sign(a: Region, b: Region, w: int, h: int) -> bool:
    """Whether two lines belong together, pair by pair."""
    a, b = own_reader._level([a, b], w, h)
    small, large = sorted((a.y1 - a.y0, b.y1 - b.y0))
    down, across = min(a.y1, b.y1) - max(a.y0, b.y0), min(a.x1, b.x1) - max(a.x0, b.x0)
    if small < 0.3 * large:
        return False
    if down >= 0.5 * small:
        return -across <= 1.2 * large
    return -down <= 0.8 * small and across >= 0.5 * min(a.x1 - a.x0, b.x1 - b.x0)


@pytest.mark.parametrize("tilt", [0, 12, 80])
def test_all_pairs_at_once_say_the_same_as_one_by_one(tilt):
    rng, w, h, lines = random.Random(tilt), 1500, 2000, []
    for _ in range(90):
        x, y, long, high = rng.uniform(0, 600), rng.uniform(0, 600), rng.uniform(5, 220), rng.uniform(6, 60)
        way = math.radians(rng.choice((0, 0, tilt, rng.uniform(-tilt, tilt))))
        c, s = math.cos(way), math.sin(way)
        quad = tuple(
            ((x + u * c - v * s) / w, (y + u * s + v * c) / h) for u, v in ((0, 0), (long, 0), (long, high), (0, high))
        )
        lines.append(Region("", Box(*map(min, zip(*quad)), *map(max, zip(*quad))), "x", quad))
    near = own_reader._together(lines, w, h)
    pairs = [(i, j) for i in range(len(lines)) for j in range(i)]
    assert [bool(near[i][j]) for i, j in pairs] == [one_sign(lines[i], lines[j], w, h) for i, j in pairs]
    assert 100 < sum(bool(near[i][j]) for i, j in pairs) < len(pairs) / 2


def test_lines_that_do_not_touch_are_not_measured(monkeypatch):
    measured = []
    monkeypatch.setattr(regions, "_common", lambda a, b: measured.append((a, b)) or a)
    lines = [Region("", Box(0.1 * x, 0.1 * y, 0.1 * x + 0.08, 0.1 * y + 0.05), "x") for x in range(9) for y in range(9)]
    assert merge(lines) == lines and not measured
    assert len(merge([*lines, lines[0]])) == len(lines) and measured


# --- a line that didn't change ----------------------------------------------------------


def board(*rows: str, ink: int = 40) -> np.ndarray:
    img = Image.new("RGB", (600, 60 * len(rows) + 20), (214, 210, 200))
    for i, text in enumerate(rows):
        ImageDraw.Draw(img).text((30, 60 * i + 20), text, font=ImageFont.load_default(size=28), fill=(ink,) * 3)
    return np.asarray(img)


@pytest.mark.parametrize(("new", "same"), [("4821 FERN LN", True), ("4827 FERN LN", False), ("4821 FERN IN", False)])
@pytest.mark.parametrize("ink", [40, 150])  # clear print and faint print
def test_a_line_is_known_again_only_if_nothing_in_it_changed(new, same, ink):
    line = np.array([(28, 20), (240, 20), (240, 52), (28, 52)], float)
    page = Page(board("4821 FERN LN", ink=ink), line[None], [("4821 FERN LN", 0.98)])
    noise = np.random.default_rng(1).integers(-3, 4, (80, 600, 3))  # what saving a JPEG again does
    copy = np.clip(board(new, ink=ink).astype(int) + noise, 0, 255).astype(np.uint8)
    assert page.still(copy, line + 1) == (("4821 FERN LN", 0.98) if same else None)
    assert page.still(copy, line + 9) is None  # another line
    assert page.still(copy[:70], line) is None  # another picture


real = pytest.mark.skipif(importlib.util.find_spec("rapidocr") is None, reason="needs the fix extra")


def counted(finder: TextFinder, monkeypatch) -> list[int]:
    """How many lines the reader is given, call by call."""
    given, was = [], finder._engine.recognize_txt
    monkeypatch.setattr(finder._engine, "recognize_txt", lambda lines: given.append(len(lines)) or was(lines))
    return given


@real
def test_an_edited_copy_is_read_only_where_it_changed(monkeypatch):
    finder, seen = TextFinder(), {}
    given = counted(finder, monkeypatch)
    said = lambda photo: sorted(r.text for r in finish(finder.in_turns(photo, seen)))  # noqa: E731
    assert said(board("4821", "WRENFIELD LN", "OPEN DAILY")) == ["4821", "OPEN DAILY", "WRENFIELD LN"]
    assert sum(given) == 3
    assert said(board("7305", "WRENFIELD LN", "OPEN DAILY")) == ["7305", "OPEN DAILY", "WRENFIELD LN"]
    assert sum(given) == 4


@real
def test_a_line_turned_upside_down_by_mistake_is_read_both_ways(monkeypatch):
    finder = TextFinder()
    was = finder._engine.cls_and_rotate

    def mistaken(lines):
        _, sides = was(lines)
        sides.cls_res = [("180", 0.95)] * len(lines)
        return [np.ascontiguousarray(line[::-1, ::-1]) for line in lines], sides

    monkeypatch.setattr(finder._engine, "cls_and_rotate", mistaken)
    assert sorted(r.text for r in finder.find(board("89401", "WRENFIELD LN"))) == ["89401", "WRENFIELD LN"]


@real
def test_a_page_read_in_turns_says_what_the_engine_says_in_one_go(monkeypatch):
    finder, rng = TextFinder(), random.Random(3)
    monkeypatch.setattr(finders, "LINES_AT_A_TIME", 6)
    page = board(*(f"{rng.randrange(100, 9999)} EXAMPLE {'FIELD ' * rng.randrange(3)}LN" for _ in range(14)))
    at_once = finder._engine(np.ascontiguousarray(page[..., ::-1]))
    work, turns = finder.in_turns(page), 0
    try:
        while True:
            next(work)
            turns += 1
    except StopIteration as done:
        assert sorted(r.text for r in done.value) == sorted(at_once.txts)
    assert turns == 2
