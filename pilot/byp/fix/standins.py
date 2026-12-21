"""Believable fakes for house numbers and street signs.

Off unless BYP_STANDINS=1: a readable fake still looks like a readable sign,
which the rules fail on sight, so using these means letting the check skip
text this server wrote itself (see ``flow.py``). With them off, clues are
filled blank.

A street name is used only when the map confirms no street with that name
within 25 miles. If the map can't be reached, the clue is filled instead.
"""

from __future__ import annotations

import random

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .regions import Region

STREET_ABSENT_RADIUS_M = 25 * 1609.344
# Whole, ordinary street-name words (one word each, so nothing comes out mashed together like
# "Walnutjuniper"). A name is still only used once the map says no street with it lies within
# 25 miles of the user.
# Only names that are common all over the country (Dec 21 red-team: a rare decoy like "Ashby" was
# searched, and finding no such corner anywhere told the attacker the signs had been changed).
# A common pair turns up in hundreds of towns, so it narrows nothing down.
_NAMES = (
    "Oak", "Maple", "Pine", "Cedar", "Elm", "Walnut", "Willow", "Birch", "Spruce", "Chestnut",
    "Hickory", "Magnolia", "Park", "Lake", "Hill", "Ridge", "Valley", "Meadow", "Forest", "Spring",
    "Sunset", "Highland", "Lincoln", "Washington", "Jefferson", "Madison", "Jackson", "Franklin",
    "Church", "Center", "Mill", "School", "River", "Prospect", "Cherry", "Laurel",
)
_SUFFIXES = ("St", "Ave", "Ln", "Dr", "Ct", "Rd", "Way", "Pl")
# For a second try on a small sign: short words letter more cleanly.
_SHORT = tuple(n for n in _NAMES if len(n) <= 5)


def fake_plate(original: str, rng: random.Random) -> str:
    """Same shape as the original plate (letters for letters, digits for digits), never the same."""
    shape = [c for c in original.upper() if c.isalnum()] or list("1ABC234")
    shape = shape[:8]
    while True:
        out = "".join(
            rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") if c.isalpha() else str(rng.randrange(10)) for c in shape
        )
        if out != "".join(shape):
            return out


# Words on ordinary signs that point nowhere by themselves.
_GENERIC = {
    "STREET", "AVENUE", "ROAD", "DRIVE", "LANE", "COURT", "PLACE", "PARKING", "ANYTIME", "TIME", "TOW",
    "AWAY", "ZONE", "VEHICLES", "SWEEPING", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY",
    "SATURDAY", "SUNDAY", "EXCEPT", "HOURS", "STOP", "SLOW", "SCHOOL", "PRIVATE", "PROPERTY", "SALE",
    "OPEN", "CLOSED", "WELCOME", "NOTICE", "WARNING", "PERMIT", "ONLY", "LIMIT", "NORTH", "SOUTH",
    "EAST", "WEST", "WITH", "FROM", "THIS", "THAT", "SIDE",
}


def _words(text: str) -> set[str]:
    return {w for w in "".join(c if c.isalnum() else " " for c in text.upper()).split() if len(w) >= 4}


def lettering_leaks(kind: str, read: str | None, real: str) -> bool:
    """Whether what the image model lettered still gives the real sign away.

    Garbled or misspelled stand-ins are fine (the owner prefers them to a blank). What is not fine:
    nothing could be read back to judge, or the read-back is the real text, contains it, or is
    close to it.
    """
    import difflib

    if read is None:
        return True
    got = "".join(c for c in read.upper() if c.isalnum())
    if not got:
        return False  # nothing legible: points nowhere
    true = "".join(c for c in real.upper() if c.isalnum())
    if not true:
        return False
    if kind in ("house_number", "license_plate"):
        digits = "".join(c for c in true if c.isdigit())
        return true in got or (len(digits) >= 2 and digits in "".join(c for c in got if c.isdigit()))
    if true in got or difflib.SequenceMatcher(None, got, true).ratio() >= 0.6:
        return True
    return bool((_words(real) - _GENERIC) & _words(read))


def fake_house_number(original: str, rng: random.Random) -> str:
    """Same length as the original so it fits, and never the same number."""
    real = "".join(c for c in original if c.isdigit())
    n = max(2, min(5, len(real) or 4))
    while True:
        s = str(rng.randrange(10 ** (n - 1), 10**n))
        if s != real:
            return s


async def fake_street_name(
    osm, lat: float, lon: float, rng: random.Random, tries: int = 4, short: bool = False
) -> str | None:
    for _ in range(tries):
        name = f"{rng.choice(_SHORT if short else _NAMES)} {rng.choice(_SUFFIXES)}"
        absent = await osm.street_absent(name, lat, lon, STREET_ABSENT_RADIUS_M)
        if absent is None:
            return None  # map unreachable: don't guess
        if absent:
            return name
    return None


def text_colour(original: np.ndarray, filled: np.ndarray) -> tuple[int, int, int]:
    """The lettering's colour: what the original shows where the fill differs most."""
    before = original.reshape(-1, 3).astype(np.float32)
    change = np.abs(before - filled.reshape(-1, 3)).sum(axis=1)
    letters = change >= 0.7 * np.percentile(change, 98)
    return tuple(int(v) for v in np.median(before[letters], axis=0))


def _perspective(dst: list[tuple[float, float]], w: int, h: int) -> list[float]:
    """Coefficients that let PIL place a w x h patch onto the four dst corners."""
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    a, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        a += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    return np.linalg.solve(np.array(a, float), np.array(b, float)).tolist()


def draw_text(filled: Image.Image, region: Region, text: str, colour: tuple[int, int, int]) -> Image.Image:
    """Write ``text`` where the clue was, following its slant."""
    w, h = filled.size
    b = region.box
    quad = region.quad or ((b.x0, b.y0), (b.x1, b.y0), (b.x1, b.y1), (b.x0, b.y1))
    dst = [(x * w, y * h) for x, y in quad]
    bw = max(8, round(float(np.hypot(dst[1][0] - dst[0][0], dst[1][1] - dst[0][1]))))
    bh = max(8, round(float(np.hypot(dst[3][0] - dst[0][0], dst[3][1] - dst[0][1]))))
    font = ImageFont.load_default(size=100)
    x0, y0, x1, y1 = font.getbbox(text)
    scale = min(bw * 0.94 / (x1 - x0), bh * 0.8 / (y1 - y0))
    font = ImageFont.load_default(size=max(6, 100 * scale))
    patch = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(patch).text((bw / 2, bh / 2), text, font=font, fill=255, anchor="mm")
    alpha = patch.transform((w, h), Image.PERSPECTIVE, _perspective(dst, bw, bh), Image.BICUBIC)
    out = filled.copy()
    out.paste(Image.new("RGB", (w, h), colour), (0, 0), alpha)
    return out
