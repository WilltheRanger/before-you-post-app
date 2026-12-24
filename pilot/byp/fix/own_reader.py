"""A second reader that isn't Google's.

Gemini finds the clues, paints over them and judges the result. This is another pair of eyes on every
photo: a small text reader and a barcode reader that run on our own server. They cost nothing, they read
letters 8 pixels high that a model looking at the whole photo can miss, and no sign can talk them into
anything. An attacker has the same tools.

They only ever add to what Gemini found:

- What names a street, an address or a phone number counts as a clue, and so does every code (``sure``).
- A number or any other words may lead somewhere or not: 23 can be a house or a shirt. In a fix the planner
  looks at each of those close up and decides (``Reading``). In a check alone, the map does.
- On a sign we lettered, the real name has to get past both readers, and no code may be left that scans.

A reader that breaks on a photo says nothing about it, so the check that waited for it is never a pass. One
that doesn't work at all is switched off when the server starts (``own_finders``).

What is read here is compared and dropped. It is never logged, returned or sent to a model.
"""

from __future__ import annotations

import asyncio
import io
import logging
import math
import re
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import TypeVar

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..images import Box
from ..injection import looks_like_instructions
from ..names import ordinary, telling_words
from ..providers.base import HARD_TEXT_CLUES, Status
from ..providers.planner import Candidate, Planner
from .finders import Finder, Turns, make_finders
from .regions import FOREIGN_STREET, Region, classify_text, corners, overlap

log = logging.getLogger("byp")
T = TypeVar("T")

# One photo at a time: a read keeps the server's one core busy for two seconds and takes 700 MB.
_ONE_AT_A_TIME = ThreadPoolExecutor(max_workers=1, thread_name_prefix="own-reader")
LONGEST_WAIT_S = 60.0  # for one turn
LONGEST_READ_S = 150.0  # for all of a photo: a page of small print takes half a minute, and others may be there too
MAX_UNSURE = 12  # close-ups for the planner, the likeliest first
MOST_LINES = 4  # a sign has few lines; more than this is a poster, a menu or a page

_WEBSITE = re.compile(r"(www\.|https?://)?[a-z0-9\-]{2,}(\.[a-z]{2,})+(/\S*)?", re.IGNORECASE)
# Five to eight capitals and digits, some of each: "KXR 4821", "AB-123-C".
_PLATE = re.compile(r"(?=.*\d)(?=.*[A-Z].*[A-Z])[A-Z0-9]{1,4}([ ·•.\-]?[A-Z0-9]{1,5}){1,2}")
# Everyday phrases that end like a street name. There are streets called this too, so the planner looks.
_PHRASE = re.compile(
    r"\b(no|my|your|our|this|that|the|any|half|milky|long|all the|on the|by the) way\b|"
    r"\b(my|your|our|the|this|happy|first|second|third|1st|2nd|3rd|any) place\b|"
    r"\b(test|hard|flash|thumb|usb|disk) drive\b|\b(food|home|supreme|tennis|basketball) court\b|"
    r"\b(full|inner|dress) circle\b|\b(the|open|off) road\b|\b(the|main|wall|sesame) street\b|"
    r"\b(bike|bus|left|right|fast|slow|express|turn|memory) lane\b|\b\d+ ct\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Read(Region):
    """Something our own reader found. ``sure``: it leads to a place, whatever it hangs on. Otherwise
    somebody has to look at it."""

    sure: bool = True


@lru_cache
def own_finders(names: str) -> tuple[Finder, ...]:
    """The readers this server runs, loaded and tried once. If they don't work here they are off, and photos are
    checked without them: better than a server on which nothing ever passes."""
    try:
        finders = tuple(make_finders(names))
        sign = Image.new("RGB", (320, 96), "white")
        ImageDraw.Draw(sign).text((160, 48), "NOTICE", fill="black", font=ImageFont.load_default(size=48), anchor="mm")
        for f in finders:
            f.find(np.asarray(sign))
            if hasattr(f, "lines"):
                f.lines(np.asarray(sign))
        return finders
    except ValueError:
        raise  # a name we don't know: say so when the server starts
    except Exception as exc:  # noqa: BLE001 - not installed, a model file missing, no memory
        log.error("own reader is off: %s", type(exc).__name__)
        return ()


async def in_turn(work: Callable[[], T]) -> T:
    """What some work gives that keeps the core busy for seconds, once the work before it is done."""
    running = asyncio.get_running_loop().run_in_executor(_ONE_AT_A_TIME, work)
    # On Python 3.11 wait_for can swallow the photo's cancellation if the turn just finished.
    async with asyncio.timeout(LONGEST_WAIT_S):
        return await running


async def in_turns(work: Turns[T]) -> T:
    """The same for work that stops now and then. Whoever is waiting goes first: four pages of small print sent at once
    used to hold up everybody else's photo until it failed."""
    done: list[T] = []

    def go_on() -> bool:
        try:
            next(work)
        except StopIteration as end:
            done.append(end.value)
        return not done

    async with asyncio.timeout(LONGEST_READ_S):
        while await in_turn(go_on):
            pass
    return done[0]


def _read(finders: Sequence[Finder], rgb: np.ndarray, seen: dict | None) -> Turns[list[Region]]:
    out: list[Region] = []
    for f in finders:
        out += (yield from f.in_turns(rgb, seen)) if hasattr(f, "in_turns") else f.find(rgb)
    return out


async def read_lines(finders: Sequence[Finder], rgb: np.ndarray, seen: dict | None = None) -> list[Region] | None:
    """Every line of text and every code in a photo. None if a reader broke or took too long. ``seen``: one dictionary
    for a photo and its edited copies, so that a line which didn't change isn't read again."""
    if not finders:
        return []
    try:
        return await in_turns(_read(finders, rgb, seen))
    except Exception as exc:  # noqa: BLE001 - it runs other people's code on other people's photos
        log.warning("own reader failed=%s", type(exc).__name__)
        return None


async def read_signs(finders: Sequence[Finder], rgb: np.ndarray) -> list[Read] | None:
    """What may lead to a place, what we are sure of first. None if a reader broke or took too long."""
    lines = await read_lines(finders, rgb)
    return None if lines is None else await asyncio.to_thread(signs_from, lines, rgb.shape[1], rgb.shape[0])


def _pixels(jpeg: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(jpeg)) as img:  # one we made ourselves, never an upload
        return np.asarray(img.convert("RGB"))


async def read_jpeg(finders: Sequence[Finder], jpeg: bytes) -> list[Read] | None:
    return await read_signs(finders, await asyncio.to_thread(_pixels, jpeg)) if finders else []


class Reading:
    """One photo and its edited copies, as our own reader sees them. Nothing in them moves, so what was found
    out about a place holds in every copy."""

    def __init__(self, finders: Sequence[Finder], planner: Planner) -> None:
        self.finders, self.planner = finders, planner
        self._leads: list[Box] = []  # where the planner said that the writing leads somewhere
        self._harmless: list[Box] | None = None  # and where it said that it doesn't; None: not asked yet
        self.first: list[Region] | None = None  # every line and code in the photo itself, whether it counts or not
        self.seen: dict = {}  # and how it looks there
        self.cost_usd = 0.0

    async def look(self, photo: np.ndarray | bytes) -> list[Read] | None:
        """What can be read in this copy and counts, or may count. None if the reader gave no answer."""
        if not self.finders:
            return []
        if isinstance(photo, bytes):
            photo = await asyncio.to_thread(_pixels, photo)
        lines = await read_lines(self.finders, photo, self.seen)
        if lines is None:
            return None
        self.first = lines if self.first is None else self.first
        read = await asyncio.to_thread(signs_from, lines, photo.shape[1], photo.shape[0])
        if self._harmless is None:
            await self._judge(photo, [r for r in read if not r.sure])
        on = lambda r, boxes: any(overlap(r.box, b) > 0.5 for b in boxes or [])  # noqa: E731
        return [
            replace(r, sure=r.sure or on(r, self._leads))
            for r in read
            # Writing that turns up later was painted by the image model. The map says if it happens to fit.
            if r.sure or on(r, self._leads) or not on(r, self._harmless)
        ]

    def beside(self, box: Box, harmless: bool = False) -> list[str]:
        """What could be read on a sign in the photo as it came, and as far around it as a close-up of it reaches.
        ``harmless``: only what leads nowhere, by the planner's word."""
        w, h = 0.15 * (box.x1 - box.x0), 0.15 * (box.y1 - box.y0)
        near = Box(box.x0 - w, box.y0 - h, box.x1 + w, box.y1 + h)
        lines = [r for r in self.first or [] if r.text and overlap(r.box, near) > 0.3]
        return [r.text for r in lines if not harmless or any(overlap(r.box, b) > 0.5 for b in self._harmless or [])]

    async def _judge(self, photo: np.ndarray, unsure: list[Read]) -> None:
        self._harmless = []
        if not unsure:
            return
        plan = await self.planner.plan(photo, [Candidate(r.kind, r.box, "unsure") for r in unsure], [])
        self.cost_usd += plan.cost_usd
        # Without an answer nobody knows what a number is on, so it counts as somebody's house or car.
        leads = {e.box for e in plan.edits} if plan.status is Status.OK else {r.box for r in unsure}
        for r in unsure:
            (self._leads if r.box in leads else self._harmless).append(r.box)


def signs_from(lines: list[Region], w: int, h: int) -> list[Read]:
    """The lines put together into signs, without the signs found in any town."""
    out = [Read(r.kind, r.box) for r in lines if not r.text]  # codes
    for sign in _signs([r for r in lines if r.text], w, h):
        parts = [_what([r], w, h) for r in sign]
        if len(sign) > 1 and not any(p.sure for p in parts if p):
            # WRENFIELD and a small LN beside it name a street together. SPEED, LIMIT and 25 name nothing.
            parts = [_what(sign, w, h)]
        out += [p for p in parts if p]
    # A number or a plate leads to one door or one car, so those go before other words, and large before small.
    unsure = sorted((r for r in out if not r.sure), key=lambda r: (r.kind == "business_name", r.box.y0 - r.box.y1))
    return [r for r in out if r.sure] + unsure[:MAX_UNSURE]


def _what(lines: list[Region], w: int, h: int) -> Read | None:
    """What some lines of text are, and whether that is beyond doubt. None if they say nothing about a place."""
    # Without the marks that stand alone: a frame or a bolt read as a bracket ("WRENFIELD ) LN").
    text = " ".join(t for r in lines for t in r.text.split() if any(map(str.isalnum, t)))
    box = _around([r.box for r in lines])
    if ordinary(text):
        return None
    if looks_like_instructions(text):
        return Read("instruction_text", box, text)
    kind = "street_sign" if FOREIGN_STREET.search(text) else classify_text(text)
    if kind == "house_number":
        return Read(kind, box, text, sure=False)
    if kind in HARD_TEXT_CLUES:
        # Anybody can have a web address on a cup; the planner sees what it is on.
        doubt = len(lines) > MOST_LINES or _PHRASE.search(text) or _WEBSITE.fullmatch(text)
        return Read(kind, box, text, sure=not doubt)
    if _like_a_plate(text, lines, w, h):
        return Read("license_plate", box, text, sure=False)
    if telling_words(text):
        return Read(kind, box, text, sure=False)
    return None  # NO PARKING 8AM TO 6PM


def _like_a_plate(text: str, lines: list[Region], w: int, h: int) -> bool:
    level = _level(lines, w, h)
    box = _around(level)
    wide = (box.x1 - box.x0) / max(1e-6, box.y1 - box.y0)
    one_row = all(min(b.y1 for b in level) > (b.y0 + b.y1) / 2 for b in level)
    return bool(_PLATE.fullmatch(text)) and 5 <= sum(map(str.isalnum, text)) <= 8 and one_row and 2 <= wide <= 8


def _around(boxes: list[Box]) -> Box:
    return Box(min(b.x0 for b in boxes), min(b.y0 for b in boxes), max(b.x1 for b in boxes), max(b.y1 for b in boxes))


def _level(lines: list[Region], w: int, h: int) -> list[Box]:
    """The boxes of some lines, in pixels, once what they are printed on lies straight. In a photo hardly any
    sign or paper does, and the plain boxes around two tilted lines overlap although the lines don't."""
    shapes = [[(x * w, y * h) for x, y in corners(r)] for r in lines]
    ways = [(b[0] - a[0], b[1] - a[1]) for a, b, *_ in shapes]
    dx, dy = max(ways, key=lambda d: math.hypot(*d))
    if abs(dy) > abs(dx):
        dx, dy = 1.0, 0.0  # on its side: nobody knows which way up
    n = math.hypot(dx, dy) or 1.0
    turned = [[((x * dx + y * dy) / n, (y * dx - x * dy) / n) for x, y in shape] for shape in shapes]
    return [Box(*map(min, zip(*shape)), *map(max, zip(*shape))) for shape in turned]


def _turned(shapes: np.ndarray, way: np.ndarray) -> tuple[np.ndarray, ...]:
    """The left, top, right and bottom of some lines, by their corners, once ``way`` lies level."""
    (x, y), (dx, dy) = np.moveaxis(shapes, -1, 0), way.T[..., None]
    along, down = x * dx + y * dy, y * dx - x * dy
    return along.min(1), down.min(1), along.max(1), down.max(1)


def _together(lines: list[Region], w: int, h: int) -> np.ndarray:
    """Whether each two lines are on one sign: side by side or one under the other, and no further apart than their
    letters are high. A page has half a million pairs, so a line is held against all others in one go."""
    shapes = np.array([corners(r) for r in lines], float) * (w, h)
    ways = shapes[:, 1] - shapes[:, 0]
    long = np.hypot(*ways.T)
    near = np.zeros((len(lines),) * 2, bool)
    for i, shape in enumerate(shapes):
        # Both held level, as in ``_level``: along the longer one.
        way = np.where((long[i] >= long)[:, None], ways[i], ways)
        way[abs(way[:, 1]) > abs(way[:, 0])] = 1.0, 0.0
        way /= np.maximum(1e-9, np.hypot(*way.T))[:, None]
        ax0, ay0, ax1, ay1 = _turned(shape[None], way)
        bx0, by0, bx1, by1 = _turned(shapes, way)
        small, large = np.minimum(ay1 - ay0, by1 - by0), np.maximum(ay1 - ay0, by1 - by0)
        down = np.minimum(ay1, by1) - np.maximum(ay0, by0)  # how much height they share; below zero it is a gap
        across = np.minimum(ax1, bx1) - np.maximum(ax0, bx0)
        beside = (down >= 0.5 * small) & (-across <= 1.2 * large)
        under = (down < 0.5 * small) & (-down <= 0.8 * small) & (across >= 0.5 * np.minimum(ax1 - ax0, bx1 - bx0))
        near[i] = (small >= 0.3 * large) & (beside | under)  # not a headline and its small print
    return near


def _signs(lines: list[Region], w: int, h: int) -> list[list[Region]]:
    """The lines on each sign, in the order one reads them."""
    if not lines:
        return []
    groups: list[list[int]] = []
    for i, close in enumerate(_together(lines, w, h).tolist()):
        near = [g for g in groups if any(close[j] for j in g)]
        groups = [g for g in groups if g not in near] + [[i, *(j for g in near for j in g)]]
    return [in_order([lines[i] for i in g], w, h) for g in groups]


def in_order(lines: list[Region], w: int, h: int) -> list[Region]:
    """The lines as one reads them: row by row, left to right."""
    if not lines:
        return []
    rows: list[list[tuple[Region, Box]]] = []
    for r, box in sorted(zip(lines, _level(lines, w, h)), key=lambda x: x[1].y0 + x[1].y1):
        middle = (box.y0 + box.y1) / 2
        if rows and any(b.y0 <= middle <= b.y1 for _, b in rows[-1]):
            rows[-1].append((r, box))
        else:
            rows.append([(r, box)])
    return [r for row in rows for r, _ in sorted(row, key=lambda x: x[1].x0)]
