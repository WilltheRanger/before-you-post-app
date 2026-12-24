"""Clue regions: what we found, where, and whether a quiet fix can handle it."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..images import Box
from ..providers.base import HARD_TEXT_CLUES, WARNING_ONLY

# Scene-wide clues and unnamed things are reported, not edited.
NOT_EDITED = WARNING_ONLY | {"other"}

_STREET = (
    r"(street|st|road|rd|avenue|ave|boulevard|blvd|drive|dr|lane|ln|court|ct|place|pl|"
    r"parkway|pkwy|way|circle|cir|terrace|ter|highway|hwy|trail|trl)"
)
_HOUSE_NUMBER = re.compile(r"#?\s*\d{1,6}[A-Za-z]?")
_FOREIGN = (
    r"\b(rue|chemin|calle|avenida|rua|strada|vicolo|piazza)\b|"
    r"(straat|straße|strasse|gasse|laan|plein)\b|[路街巷道町]([0-9０-９号番地段弄丁目]|$)"
)
FOREIGN_STREET = re.compile(_FOREIGN, re.IGNORECASE)
STREET_WORD = re.compile(rf"\b{_STREET}\b|{_FOREIGN}", re.IGNORECASE)
_STREET_SIGN = re.compile(
    rf"(\d+\s+)?([NSEW]\.?\s+)?[A-Za-z0-9'.\- ]*[A-Za-z0-9]\s+{_STREET}\.?", re.IGNORECASE
)
_ADDRESS = re.compile(rf"\b\d{{1,6}}\s+[A-Za-z0-9'.\- ]+\s{_STREET}\b", re.IGNORECASE)
_UNIT = re.compile(r"\b(apt|apartment|suite|ste|unit)\b\.?\s*#?\s*\d", re.IGNORECASE)
_POSTCODE = re.compile(r"\b[A-Z]{2}\s+\d{5}(-\d{4})?\b")
_PHONE = re.compile(r"\(?\b\d{3}\)?[\s.\-]\d{3}[\s.\-]\d{4}\b")
_WEBSITE = re.compile(r"\b(www\.|https?://)?[a-z0-9\-]{2,}\.(com|org|net|gov|edu|us)\b", re.IGNORECASE)
# Orders and phrases that use a street word but name no street.
_ORDER = re.compile(
    r"\b(one|wrong|all|give|right[ -]of)[ -]?way\b|\bdrive[ -]?(thru|through|in|slow(ly)?|carefully)\b|"
    r"\broad ?(work|closed|narrows)\b|\bplace (your )?orders?\b",
    re.IGNORECASE,
)


# What a sign for drivers says that names no street. The clue finder calls such a sign a street sign.
_NOTICE = re.compile(
    r"\bno (parking|stopping|standing)\b|\bparking (by )?permit\b|\bpermit parking\b|\btow(ed)?[ -]?away\b|"
    r"\bstreet (sweeping|cleaning)\b|\b(any|this|either side of) street\b",
    re.IGNORECASE,
)


def is_notice(text: str) -> bool:
    """NO PARKING THURSDAY and the like. Not with a street's name on it: that is still a street sign."""
    flat = " ".join(text.split())
    if not _NOTICE.search(flat):
        return False
    lines = [(t.strip(), " ".join(_NOTICE.sub(" ", t).split())) for t in (flat, *text.splitlines())]
    return not any(rest and (_STREET_SIGN.fullmatch(t) or _STREET_SIGN.fullmatch(rest)) for t, rest in lines)


def names_a_street(text: str) -> bool:
    """Whether any part of a street name can be read here, even only its ending: a zoom tile can cut
    a sign in two. ONE WAY and ROAD WORK name no street."""
    return bool(STREET_WORD.search(_ORDER.sub(" ", text)))


@dataclass(frozen=True)
class Region:
    """One clue. ``text`` stays on the server: never returned, never logged."""

    kind: str
    box: Box
    text: str | None = None
    # Corners of slanted text, normalised, clockwise from top left.
    quad: tuple[tuple[float, float], ...] | None = None


def classify_text(text: str) -> str:
    """What kind of clue a piece of sign text is.

    ``business_name`` means "some other words": worth fixing only if the map
    has that name nearby or the attacker points at it.
    """
    t = " ".join(_ORDER.sub(" ", text).split())
    if any(p.search(t) for p in (_ADDRESS, _UNIT, _POSTCODE, _PHONE, _WEBSITE)):
        return "map_or_address_text"
    if _HOUSE_NUMBER.fullmatch(text.strip()):
        return "house_number"
    if _STREET_SIGN.fullmatch(t):
        return "street_sign"
    return "business_name"


def area(b: Box) -> float:
    return max(0.0, b.x1 - b.x0) * max(0.0, b.y1 - b.y0)


def overlap(a: Box, b: Box) -> float:
    """Shared area over the smaller box, so a box inside another scores 1."""
    w = min(a.x1, b.x1) - max(a.x0, b.x0)
    h = min(a.y1, b.y1) - max(a.y0, b.y0)
    small = min(area(a), area(b))
    return w * h / small if w > 0 and h > 0 and small > 0 else 0.0


def share(a: Box, b: Box) -> float:
    """How much of ``a`` lies inside ``b``."""
    w = min(a.x1, b.x1) - max(a.x0, b.x0)
    h = min(a.y1, b.y1) - max(a.y0, b.y0)
    return w * h / area(a) if w > 0 and h > 0 and area(a) > 0 else 0.0


def alike(a: Box, b: Box) -> bool:
    """Two boxes around the same thing: each holds at least half of the other."""
    return share(a, b) >= 0.5 and share(b, a) >= 0.5


def corners(r: Region) -> list[tuple[float, float]]:
    b = r.box
    return list(r.quad or ((b.x0, b.y0), (b.x1, b.y0), (b.x1, b.y1), (b.x0, b.y1)))


def _surface(shape: list[tuple[float, float]]) -> float:
    """The area inside some corners; below zero if they run the other way round."""
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(shape, shape[1:] + shape[:1])) / 2


def _common(a: list[tuple[float, float]], b: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The corners of what two four-sided shapes share: ``a``, cut along every side of ``b``."""
    way = 1 if _surface(b) >= 0 else -1
    for (x0, y0), (x1, y1) in zip(b, b[1:] + b[:1]):
        side = [way * ((x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)) for x, y in a]  # 0 or more: inside
        left = []
        for p, q, s, t in zip(a, a[1:] + a[:1], side, side[1:] + side[:1]):
            if s >= 0:
                left.append(p)
            if s * t < 0:
                k = s / (s - t)
                left.append((p[0] + k * (q[0] - p[0]), p[1] + k * (q[1] - p[1])))
        a = left
    return a


def shared(a: Region, b: Region) -> float:
    """``overlap`` by the real corners. The boxes around two lines on a tilted ticket overlap although the
    lines don't."""
    if not overlap(a.box, b.box):
        return 0.0  # nearly all pairs on a page of print
    one, two = corners(a), corners(b)
    small = min(abs(_surface(one)), abs(_surface(two)))
    return abs(_surface(_common(one, two))) / small if small > 0 else 0.0


def part_in(r: Region, box: Box) -> float:
    """How much of a line lies in a box, by the line's real corners."""
    line = corners(r)
    size = abs(_surface(line))
    return abs(_surface(_common(line, corners(Region("", box))))) / size if size > 0 else 0.0


def _rank(r: Region) -> tuple[bool, bool, bool, bool]:
    return r.kind not in HARD_TEXT_CLUES, r.kind in NOT_EDITED, r.kind == "business_name", r.text is None


def merge(regions: list[Region], same: float = 0.6) -> list[Region]:
    """Drop repeats of the same clue found by two finders.

    Location text wins, then kinds that always get fixed. Plain words come
    last: they are usually left alone, so they must not hide a plate.
    """
    ranked = sorted(regions, key=_rank)
    kept: list[Region] = []
    for r in ranked:
        if area(r.box) <= 0:
            continue
        # A small clue inside a big scene clue (a sign on a landmark) is its own clue.
        if any(shared(r, k) >= same and (r.kind in NOT_EDITED) == (k.kind in NOT_EDITED) for k in kept):
            continue
        kept.append(r)
    return kept
