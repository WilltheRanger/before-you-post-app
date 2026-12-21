"""Believable fakes for house numbers, street signs, plates and other signs.

The edit loop letters these onto the original signs and always proofreads the result; ``cast.py``
keeps them the same throughout one photo. The older fill flow (``flow.py``) only uses them with
BYP_STANDINS=1: a readable fake still looks like a readable sign, which the rules fail on sight.

A street name is a real, common one (owner, Dec 21: "real street names"), used only when the map
shows no street with that name within 25 miles of the user.
"""

from __future__ import annotations

import random
from collections.abc import Iterable
from difflib import SequenceMatcher

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..names import StreetIndex, close, split_streets, streets_in, telling_words, words
from .regions import Region

STREET_ABSENT_RADIUS_M = 25 * 1609.344
# Whole, ordinary street-name words (one word each, so nothing comes out mashed together like
# "Walnutjuniper"), found in hundreds of towns each (Dec 21 red-team: a rare decoy like "Ashby" was
# searched, and finding no such corner anywhere told the attacker the signs had been changed).
#
# Every ending is as likely as any other, on purpose. Our code is public, so a stand-in also says
# "no street of this name within 25 miles of the user". For Main St or 2nd Ave that rules out nearly
# every town there is, so the few most common names are left out; for Spruce Ter it rules out little.
_WORDS = (
    "Oak Maple Pine Cedar Elm Walnut Willow Birch Spruce Chestnut Hickory Magnolia Cherry Laurel Dogwood Poplar "
    "Sycamore Aspen Locust Holly Juniper Linden Beech Hazel Ivy Rose Lilac "
    "Washington Lincoln Jefferson Madison Jackson Franklin Adams Monroe Harrison Grant Cleveland Wilson Taylor "
    "Clinton Marshall Warren Davis Clark Hamilton "
    "Lake Hill Ridge Valley Meadow Forest Spring River Brook Prospect Highland Sunset Sunrise Summit Woodland "
    "Garden Orchard Grove Hillside Riverside Fairview Lakeview Pleasant Green "
    "Park Church Center Mill School College Liberty Union Market Water Cottage Railroad Division Central"
).split()
_ENDINGS = "St Ave Dr Rd Ln Ct Way Pl Cir Ter".split()
US_STREETS = tuple(f"{w} {e}" for w in _WORDS for e in _ENDINGS if (w, e) != ("Park", "Way"))

# Words a street sign can carry that name no street. Nothing to look up, so they work with the map down.
_NO_STREET = {
    "Spanish": ("CAMINO PRIVADO", "SIN SALIDA", "PASO PRIVADO"),
    "English": ("PRIVATE ROAD", "NO THROUGH ROAD", "PRIVATE LANE"),
    "US": ("PRIVATE ROAD", "NO OUTLET", "DEAD END"),
}
# The same for other signs, for when the image model's own wording gave the real sign away.
_EVERYDAY = {
    "English": {
        "business_name": ("OPEN", "CAFE", "MARKET"),
        "yard_sign": ("YARD SALE", "WELCOME", "WET PAINT"),
        "community_sign": ("WELCOME", "PRIVATE PROPERTY"),
        "bin_hauler": ("RECYCLING", "TRASH ONLY"),
        "utility_tag": ("CAUTION", "NOTICE"),
        "": ("NOTICE", "WELCOME", "PLEASE KEEP CLEAR"),
    },
    "Spanish": {
        "business_name": ("ABIERTO", "CAFÉ", "MERCADO"),
        "yard_sign": ("SE VENDE", "BIENVENIDOS"),
        "community_sign": ("BIENVENIDOS", "PROPIEDAD PRIVADA"),
        "bin_hauler": ("RECICLAJE",),
        "utility_tag": ("PRECAUCIÓN", "AVISO"),
        "": ("AVISO", "BIENVENIDOS"),
    },
}


def no_street_words(decoy) -> tuple[str, ...]:
    if decoy is None or not decoy.names:
        return _NO_STREET["US"]
    return _NO_STREET.get(decoy.language, _NO_STREET["English"])


def everyday_words(kind: str, language: str, rng: random.Random) -> str:
    """Wording found on signs like this everywhere."""
    table = _EVERYDAY.get(language, _EVERYDAY["English"])
    return rng.choice(table.get(kind, table[""]))


async def free_street_names(osm, names: Iterable[str], lat: float, lon: float) -> list[str] | None:
    """The names no street within 25 miles of the user has. None if the map couldn't say: don't guess."""
    names = list(names)
    near = await osm.streets_near(names, lat, lon, STREET_ABSENT_RADIUS_M)
    if near is None:
        return None
    taken = StreetIndex(near)
    return [n for n in names if n not in taken]


_PLATE_LETTERS = "BCDFGHJKLMNPRSTVWXYZ"  # no vowels or Q, as on Spanish and Chilean plates


def plate_for(fmt: str, original: str, rng: random.Random) -> str:
    """A made-up plate number in a decoy place's format (``us`` keeps the original's shape)."""
    L = lambda n: "".join(rng.choice(_PLATE_LETTERS) for _ in range(n))  # noqa: E731
    D = lambda n: "".join(str(rng.randrange(10)) for _ in range(n))  # noqa: E731
    made = {
        "spain": lambda: f"{D(4)} {L(3)}",
        "chile": lambda: f"{L(2)} {L(2)} {D(2)}",
        "australia": lambda: f"{L(3)} {D(3)}",
        "za": lambda: f"CA {D(3)}-{D(3)}",
        "uk": lambda: f"{L(2)}{D(2)} {L(3)}",
    }.get(fmt)
    if made is None:
        return fake_plate(original, rng)
    while True:
        out = made()
        if not lettering_leaks("license_plate", out, original):
            return out


def fake_plate(original: str, rng: random.Random) -> str:
    """Same shape as the original plate (letters for letters, digits for digits), nothing like it."""
    shape = ([c for c in original.upper() if c.isalnum()] or list("1ABC234"))[:8]
    while True:
        out = "".join(
            rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") if c.isalpha() else str(rng.randrange(10)) for c in shape
        )
        if not lettering_leaks("license_plate", out, "".join(shape)):
            return out


def _closed_up(text: str) -> str:
    return "".join(words(text)).upper()


def _shared_run(a: str, b: str) -> int:
    return SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b)).size


def lettering_leaks(kind: str, read: str | None, real: str | None, ours: bool = False) -> bool:
    """Whether what the image model lettered still gives the real sign away.

    ``read`` is what a reader sees there now and ``real`` what the sign said before ("" if nothing on
    it was legible, None if nobody looked). ``ours`` says it reads exactly as the stand-in we asked for.

    Garbled or misspelled stand-ins are fine (the owner prefers them to a blank). What is not fine:
    nothing could be read back to judge, or any one name or number on the real sign is still there,
    whole, in part or nearly. One name at a time: on a two-sign corner, one right one hides the other.
    """
    if read is None:
        return True
    got = _closed_up(read)
    if not got or ours:
        return False  # nothing legible points nowhere; our own text was picked to be unlike the real one
    if real is None:
        return True  # nothing to compare it with, so it could be the real text
    true = _closed_up(real)
    if not true:
        return False
    if kind in ("house_number", "license_plate"):
        if kind == "house_number":
            digits = "".join(c for c in true if c.isdigit())
            true, got = digits or true, "".join(c for c in got if c.isdigit()) or got
            enough = len(true) - 1  # 482 left of 4821 is as good as the whole number
        else:
            enough = (len(true) + 1) // 2  # half a plate and the car's make is plenty
        return got == true or (len(true) > 1 and _shared_run(true, got) >= max(2, enough))
    left, now = telling_words(real), telling_words(read)
    if set(left) & set(now) or close("".join(left), "".join(now)):
        return True
    if kind in ("street_sign", "map_or_address_text"):
        # Street names can be ordinary words (Park, Church, 2nd), so they are compared as names.
        mine, theirs = streets_in(real), streets_in(read)
        return any(close(a.core, b.core) or a.core in words(read) for a in mine for b in theirs)
    return False


def strange_names(read: str, *ours: str) -> list[str]:
    """The street names in what was read that aren't ours, leaving out cut-off pieces of ours."""
    mine = _closed_up(" ".join(ours))
    return [n for n in split_streets(read) if len(_closed_up(n)) > 2 and _closed_up(n) not in mine]


def fake_house_number(original: str, rng: random.Random) -> str:
    """Same length as the original so it fits, far from it, and with nothing of it left inside.

    Picked freely, 1 in 40 stand-ins for a four-digit number landed within 100 of the real one: a
    real house a few doors down.
    """
    real = "".join(c for c in original if c.isdigit())
    n = max(2, min(5, len(real) or 4))
    low, high = 10 ** (n - 1), 10**n
    while True:
        made = rng.randrange(low, high)
        s = str(made)
        if not real:
            return s
        if abs(made - int(real)) >= low // 2 and real not in s and not lettering_leaks("house_number", s, real):
            return s


async def fake_street_name(osm, lat: float, lon: float, rng: random.Random) -> str | None:
    """One name for the fill flow, or None when the map can't be asked or has them all."""
    free = await free_street_names(osm, US_STREETS, lat, lon)
    return rng.choice(free) if free else None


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
