"""Believable fakes for house numbers, street signs, plates and other signs.

The edit loop letters these onto the original signs and always proofreads the result; ``cast.py``
keeps them the same throughout one photo. The older fill flow (``flow.py``) only uses them with
BYP_STANDINS=1: a readable fake still looks like a readable sign, which the rules fail on sight.

A street name is a real, common one (owner, Dec 21: "real street names"), used only when the map
shows no street with that name within 25 miles of the user. For a photo sent without a location there
is no map to ask, so its signs get one of seven names that thousands of towns have.
"""

from __future__ import annotations

import random
import re
from collections.abc import Collection, Iterable
from difflib import SequenceMatcher

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..names import (
    DOOR,
    StreetIndex,
    address_numbers,
    beside_phrases,
    close,
    door_numbers,
    names_on,
    plain_names,
    split_streets,
    street,
    streets_in,
    telling_words,
    without_notices,
    without_times,
    words,
)
from ..wording import loose_words, own_names
from .regions import Region, names_a_street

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

# For a photo sent without a location, where no map can say which streets are near. Each is a street in
# more than 4,000 US cities, so searching for one leads to no town in particular:
# https://stacker.com/stories/lifestyle/most-common-street-names-america-and-what-they-reveal-about-us
# They are picked without looking at anything but the photo's own signs, so they say nothing about where
# it was taken. Only one is numbered, because Second and Third St hardly ever cross.
EVERY_TOWN = tuple(f"{w} St" for w in "Main Second Oak Elm Pine Church Maple".split())

# Words a street sign can carry that name no street. Nothing to look up, so they work with the map down.
_NO_STREET = {
    "Spanish": ("CAMINO PRIVADO", "SIN SALIDA", "PASO PRIVADO"),
    "English": ("PRIVATE ROAD", "NO THROUGH ROAD", "PRIVATE LANE"),
    "US": ("PRIVATE ROAD", "NO OUTLET", "DEAD END"),
}
# The same for other signs, for when the image model's own wording gave the real sign away. A notice to drivers
# gets them at once: left to itself the model keeps NO PARKING, and the street sweeping day with it.
NOTICE = "notice"
_EVERYDAY = {
    "English": {
        "house_number": ("WELCOME",),
        "business_name": ("OPEN", "CAFE", "MARKET"),
        "yard_sign": ("YARD SALE", "WELCOME", "WET PAINT"),
        "community_sign": ("WELCOME", "PRIVATE PROPERTY"),
        "bin_hauler": ("RECYCLING", "TRASH ONLY"),
        "utility_tag": ("CAUTION", "NOTICE"),
        NOTICE: ("NO PARKING ANY TIME", "NO STOPPING ANY TIME"),
        "": ("NOTICE", "WELCOME", "PLEASE KEEP CLEAR"),
    },
    "Spanish": {
        "business_name": ("ABIERTO", "CAFÉ", "MERCADO"),
        "yard_sign": ("SE VENDE", "BIENVENIDOS"),
        "community_sign": ("BIENVENIDOS", "PROPIEDAD PRIVADA"),
        "bin_hauler": ("RECICLAJE",),
        "utility_tag": ("PRECAUCIÓN", "AVISO"),
        NOTICE: ("NO ESTACIONAR",),
        "": ("AVISO", "BIENVENIDOS"),
    },
}


def no_street_words(decoy) -> tuple[str, ...]:
    if decoy is None or not decoy.names:
        return _NO_STREET["US"]
    return _NO_STREET.get(decoy.language, _NO_STREET["English"])


def everyday_words(kind: str, language: str, rng: random.Random, real: str = "") -> str:
    """Wording found on signs like this everywhere, and with no word of the ``real`` one if there is any."""
    table = _EVERYDAY.get(language, _EVERYDAY["English"])
    wordings = table.get(kind, table[""])
    return rng.choice([w for w in wordings if not set(words(w)) & set(words(real))] or wordings)


async def free_street_names(osm, names: Iterable[str], lat: float, lon: float) -> list[str] | None:
    """The names no street within 25 miles of the user has. None if the map couldn't say: don't guess."""
    names = list(names)
    near = await osm.streets_near(names, lat, lon, STREET_ABSENT_RADIUS_M)
    if near is None:
        return None
    taken = StreetIndex(near)
    return [n for n in names if n not in taken]


_PLATE_LETTERS = "BCDFGHJKLMNPRSTVWXYZ"  # no vowels or Q, as on Spanish and Chilean plates


# The real plate's own pattern is never copied: California's, for one, is used by no other state. Three
# letters and four digits are what eleven states use, more than any other pattern
# (https://en.wikipedia.org/wiki/United_States_license_plate_designs_and_serial_formats, Dec 2026).
_PLATE_FORMATS = {
    "us": "LLL DDDD",
    "canada": "LLLL DDD",
    "spain": "DDDD LLL",
    "chile": "LL LL DD",
    "australia": "LLL DDD",
    "za": "CA DDD-DDD",
    "uk": "LLDD LLL",
}
PLATE_TRIES = 100  # before the letters a format has on every plate change too; most plates need one or two


def plate_for(fmt: str, original: str | list[str], rng: random.Random) -> str:
    """A made-up plate number in a decoy place's format, nothing like the real one."""
    pick = {"L": _PLATE_LETTERS, "D": "0123456789"}
    shape, tries = _PLATE_FORMATS[fmt], 0
    while True:
        out = "".join(rng.choice(pick.get(c, c)) for c in shape)
        tries += 1
        if tries > 5 * PLATE_TRIES or not lettering_leaks("license_plate", out, original or ""):
            return out  # on a box around a hundred numbers, every plate has two digits of one of them
        if tries == PLATE_TRIES:
            # A plate read only as far as "CA 12" is like every plate that begins with CA, so those letters go too.
            shape = "".join(c if c in pick or not c.isalpha() else "L" for c in shape)


def _closed_up(text: str) -> str:
    return "".join(words(text)).upper()


def _shared_run(a: str, b: str) -> int:
    return SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b)).size


def _nearly(a: str, b: str) -> bool:
    """Whether two words off signs are one: a letter in four may be lost, added or swapped, or more than half of the
    word is left. A number may only be short of its first or last digit."""
    if a.isdigit() and b.isdigit():
        return a == b or (len(a) > 2 and _shared_run(a, b) >= len(a) - 1)
    short, long = sorted((a, b), key=len)
    if a == b or len(short) < 4:
        return a == b
    same = sum(m.size for m in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())
    return len(long) - same <= len(short) // 4 or (short in long and 2 * len(short) > len(long))


def no_more_than(read: str, text: str) -> bool:
    """Whether a reader saw what ``text`` says or less of it: a word or a letter may be lost or misread, and none added."""
    whole = "".join(words(text))
    return all(w in whole or any(len(w) <= len(t) and _nearly(w, t) for t in words(text)) for w in words(read))


PLATES = ("house_number", "map_or_address_text")
_LETTERED_BY_US = (*PLATES, "street_sign", "license_plate")  # the image model picks the wording of all others


def _doors(numbers: Collection[str], text: str) -> set[str]:
    """These without the 2 of 4821 APT 2 and the 1 and 2 of 4821 1/2. The 7 of 7 HOLLOWAY RD 28801 is a door's."""
    first = re.match(r"\W*(?:no\W+)?(\d)(?![\d/])", text, re.IGNORECASE)
    doors = address_numbers(re.sub(r"\b\d/\d\b", " ", text)) | ({first[1]} if first else set())
    short = {n for n in numbers if len(n) == 1 and n not in doors}
    return set(numbers) - (short if any(len(n) > 2 for n in numbers) else set())


def renamed(real: str | list[str] | None, *now: str | None) -> bool:
    """Whether a sign had a name of its own and has one ``now``, whichever it is. ``real`` and ``now`` are readings, and
    a name in them has four letters or more: fewer may be a misread arrow or logo."""
    for texts in (real if isinstance(real, list) else [real], now):
        text = " ".join(filter(None, texts))
        if not any(len(w) > 3 for w in {*own_names(text)} & {*names_on(text)} & {*telling_words(text)}):
            return False
    return True


def _still_loose(kind: str, read: str, real: list[str]) -> bool:
    """Whether a name made of everyday words is still there, beside a new one: HOLLOWAY BAKERY LAKE CITY. Or any longer
    name, if a reader joined or split its words: LAKECITY, RICH LAND."""
    named = [t for t in real if own_names(t)]
    known = {w for t in named for w in words(t)}
    left = {w for t in named for w in loose_words(t, kind)}
    for t in real:
        if t not in named:  # one who saw only the PARK of KESTREL PARK can't tell what it is
            left |= loose_words(" ".join([*named[:1], t]), kind) - known
    there = [*words(read), *re.findall(r"\d+", read)]  # the 88 of PHO88 as well
    long = {w for t in named for w in own_names(t) if len(w) > 5} | {w for w in left if len(w) > 3}
    return any(_nearly(w, now) for w in left for now in there) or any(w in "".join(there) for w in long)


def lettering_leaks(
    kind: str, read: str | None, real: str | list[str] | None, ours: bool = False, new_name: bool | None = None
) -> bool:
    """Whether what the image model lettered still gives the real sign away.

    ``read`` is what a reader sees there now and ``real`` what the sign said before ("" if nothing on
    it was legible, None or nothing if nobody looked), or a list of readings that may differ a little.
    ``ours`` says it reads exactly as the stand-in we asked for. ``new_name``: see ``renamed``, if another
    reader saw more of the sign.

    Garbled or misspelled stand-ins are fine (the owner prefers them to a blank). What is not fine:
    nothing could be read back to judge, or any one name or number on the real sign is still there,
    whole, in part or nearly. One at a time: on a two-sign corner, one right one hides the other, and the
    more words a sign has, the less a name that is left on it shows in all of them together.
    """
    if read is None:
        return True
    got = _closed_up(read)
    if not got or ours:
        return False  # nothing legible points nowhere; our own text was picked to be unlike the real one
    if not real and real != "":
        return True  # nothing to compare it with, so it could be the real text
    every = real if isinstance(real, list) else [real]
    new_name = (renamed(every, read) if new_name is None else new_name) and kind not in _LETTERED_BY_US
    if new_name and _still_loose(kind, read, every):
        return True
    return any(_leaks(kind, read, one, new_name) for one in every)


def _leaks(kind: str, read: str, real: str, new_name: bool) -> bool:
    """That for one reading of the real sign."""
    got, true = _closed_up(read), _closed_up(real)
    if not true:
        return False
    if kind == "license_plate":
        # Half a plate and the car's make is plenty.
        return got == true or (len(true) > 1 and _shared_run(true, got) >= max(2, (len(true) + 1) // 2))
    # Beside our own street or number, the words of notices say nothing. Nor do BAKERY and FOR SALE beside a new name, and
    # the image model was told to keep them. Without one they may be the name: THE GARAGE, VILLAGE CROSSING.
    plate, ours_goes_there = kind in PLATES, kind in _LETTERED_BY_US

    def called(text: str) -> list[str]:
        return own_names(text) if new_name else names_on(text, plate)

    def may_tell(text: str) -> list[str]:
        told, names = telling_words(text), called(text)
        if ours_goes_there:  # PARK and the like are looked at below
            names = set(names) & set(told)
        elif not new_name:
            return told
        numbers = door_numbers(text, every=True)  # not the 24 of OPEN 24 HOURS
        return [w for w in words(text) if w in names or (w in told and w[0].isdigit() and (ours_goes_there or w in numbers))]

    left, now = may_tell(real), may_tell(read)
    if new_name and set(left) & set(words(read)):
        return True  # the M of SALON M is a name wherever it stands now
    if kind == "house_number":
        old, new = (re.findall(r"\d+", " ".join(words(t))) for t in (real, read))
        # 482 left of 4821 is as good as the whole number. A number read with a gap (48 21) is still one.
        whole, made = "".join(old) or true, "".join(new) or got
        parts = [whole, *(n for n in old if len(n) > 2)]
        if _doors(old, real) & set(new) or whole == made:
            return True
        if any(len(n) > 1 and _shared_run(n, made) >= max(2, len(n) - 1) for n in parts):
            return True
        # A plate may say more than its number.
        left, now = ([w for w in said if not DOOR.fullmatch(w)] for said in (left, now))
    if any(_nearly(a, b) for a in left for b in now) or close("".join(left), "".join(now)):
        return True
    digits = lambda numbers: {re.match(r"\d+", n)[0] for n in numbers}  # noqa: E731 - the 12 of 12A
    there, numbers = words(read), digits(door_numbers(real, every=kind == "map_or_address_text"))
    if (_doors(numbers, real) if plate else numbers) & digits(filter(DOOR.fullmatch, there)):
        return True
    # CHURCH ST PARKING has no telling word, nor have PARK CITY, H-E-B and LI.
    names, run = plain_names(read), "".join(there)
    still = lambda name: name in there or (len(name) > 5 and name in run)  # noqa: E731
    if not new_name and any(still(name) or any(_nearly(name, n) for n in names) for name in plain_names(real)):
        return True
    was, still_there = called(real), called(read)
    if plate and set(was) & set(still_there):
        return True
    if was == still_there and len("".join(was)) > 1:
        # HOUSE FOR RENT may become HOUSE FOR SALE. But a street or a shop can be called PARK, and a place THE GROVE.
        the_place = lambda text: f" the {was[0]} " in f" {' '.join(words(text))} "  # noqa: E731
        everyday = len(was) == 1 and len(was[0]) > 2 and not (the_place(real) and the_place(read))
        if kind in ("street_sign", "business_name") or not everyday:
            return True
    if kind in ("street_sign", "map_or_address_text"):
        # Street names can be ordinary words (Park, Church, 2nd), so they are compared as names.
        mine, theirs = (streets_in(without_notices(t)) for t in (real, read))
        return any(still(a.core) or any(close(a.core, b.core) for b in theirs) for a in mine)
    return False


def repeats(read: str, real: str) -> bool:
    """Whether a sign now has everything on it that another one in the photo could be found by."""
    left = telling_words(real) or words(real)
    whole = _closed_up(real)
    return len(whole) > 1 and (set(left) <= set(words(read)) or _closed_up(read) == whole)


def strange_names(read: str, *ours: str) -> list[str]:
    """The street names in what was read that aren't ours, leaving out cut-off pieces of ours and notices (NO OUTLET)."""
    mine = _closed_up(" ".join(ours))
    names = split_streets(without_notices(read)) if names_on(read) or plain_names(read) else []
    return [n for n in names if len(_closed_up(n)) > 2 and _closed_up(n) not in mine]


def slip_of(name: str, *ours: str) -> bool:
    """Whether a name read off a sign is one of ours with a letter or two wrong, or something added."""
    return any(close(s.core, street(o).core) for s in streets_in(name) for o in ours if o)


def unheard_of(read: str, known: Collection[str] = (), plate: bool = False) -> set[str]:
    """The names and numbers in what was read, if none of ``known`` has them, whole, cut off or misread. (A number is never
    misread: 4827 is another door than 4821.) ``plate``: it is on a letterbox or beside a door."""
    heard, runs = [w for text in known for w in words(text)], ["".join(words(text)) for text in known]

    def new(w: str) -> bool:
        like = lambda h: len(w) > 2 and (w in h or (not w.isdigit() and close(w, h)))  # noqa: E731
        return w not in heard and not any(map(like, heard)) and not (len(w) > 2 and any(w in run for run in runs))

    rest = " ".join(filter(new, beside_phrases(read) if plate else words(read)))
    numbers = door_numbers(read) | {n for n in door_numbers(read, every=True) if len(n) > 1}
    names = plain_names(read) | plain_names(rest) | set(telling_words(" ".join(names_on(rest))))
    if plate:
        names |= set(names_on(read, plate))
    return set(filter(new, names | numbers))


def were_there(found: Iterable[str], original: str) -> bool:
    """Whether the original has any of these words, names and numbers, too, or nearly (HOL OWAY)."""
    said = words(original)
    run, pairs = "".join(said), [a + b for a, b in zip(said, said[1:])]
    return any(x in said or (len(x) > 2 and (x in run or any(close(x, w) for w in (*said, *pairs)))) for x in found)


# 8, 35A, 5550199 and SW9, but not 8AM or 2ND. One digit in a longer word is mostly an O or an I.
_NUMBER = re.compile(r"\d+[a-z]?|[a-z]{1,2}[1-9]\d?[a-z]?|.*\d.*\d.*\d.*")
_ONLINE = re.compile(r"@|\bwww\b|\w\w\.[^\W\d_]{2}", re.IGNORECASE)


def leads_to_somebody(wording: str, asked: str = "", ours: Collection[str] = ()) -> bool:
    """Whether what a sign says may hold an address, a phone number, a website or an e-mail address that the image model
    made up: somebody has it, near or far. ``asked``: the words that it was given. ``ours``: the numbers that we made
    up. One from beside this sign can show at its edge, whole or cut off, but in front of a street of the model's it is
    an address like any other.

    Every country writes these in its own way, so any other number will do, unless the rest are words and hours found on
    signs everywhere (2 HOUR PARKING 8AM TO 6PM)."""
    every, given = words(without_times(wording)), words(asked)
    theirs = [w for w in every if w not in given]
    beside = lambda w: len(w) > 1 and any(n.startswith(w) or n.endswith(w) for n in ours)  # noqa: E731
    rest = " ".join(w for w in theirs if not beside(w))
    number = lambda said: any(_NUMBER.fullmatch(w) for w in said)  # noqa: E731
    address = lambda said: names_a_street(" ".join(said)) or address_numbers(" ".join(said))  # noqa: E731
    if number(rest.split()):
        found = address(every) or telling_words(rest) or re.search(r"(\d ?){7}", rest)
    else:
        found = number(theirs) and address(theirs)
    return bool(found or _ONLINE.search(wording))


def only_slips(read: str, ours: str) -> bool:
    """Whether every word on a sign that could point somewhere is one of ours, misspelled at most."""
    like = lambda a, b: SequenceMatcher(None, a, b, autojunk=False).ratio() > 0.6  # noqa: E731 - OPN is OPEN
    return bool(ours) and all(any(like(w, o) for o in words(ours)) for w in telling_words(read))


def fake_house_number(original: str, rng: random.Random) -> str:
    """Same length as the original so it fits, far from it, and with nothing of it left inside.

    Picked freely, 1 in 40 stand-ins for a four-digit number landed within 100 of the real one: a
    real house a few doors down.
    """
    real = "".join(c for c in _closed_up(original) if c.isdecimal())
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
