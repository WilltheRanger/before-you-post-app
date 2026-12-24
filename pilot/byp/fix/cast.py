"""One photo's stand-ins: made up once, then the same everywhere in it, and in the other photos of the same visit.

- The same real street, number or plate always becomes the same made-up one, and two real streets
  never become the same one. Each sign on a corner post is told its neighbour's name, so two edits
  of one post agree. Clues that disagree tell an attacker which of them were changed.
- Street names are picked evenly from a long list of real ones that hardly any area has, minus every
  street on the map within 25 miles: one map question for the whole list instead of one per try.
- The app sends a random number that it makes when it opens. Everything made up here is drawn from that number and what
  the sign really says, so a door that becomes 7350 in one photo does so in the next, and we don't have to remember
  it. Nobody keeps the number, and without it a made-up name can't be traced back to the real one.
- When the map can't be asked, or has them all, the sign gets words that name no street at all
  (PRIVATE ROAD) instead of a blank. Other signs get everyday words then: what the image model makes up
  has to be looked up before it may stay.
- A photo sent without a location has no map to ask. Its signs get names thousands of towns have, and
  never beside a house number: "4821 Oak St" is somebody's address in some town.

What the real signs say is used here to copy their shape and to stay away from it. It is never
logged, returned or sent to the image model.
"""

from __future__ import annotations

import hmac
import random
import re
from collections.abc import Callable, Iterable
from typing import Any

from ..images import Box
from ..names import (
    DOOR,
    close,
    foreign_letters,
    only_notices,
    ordinary,
    street,
    streets_in,
    telling_words,
    words,
)
from ..providers.base import OSM_CHECKABLE, ClueFinding
from ..providers.planner import Decoy
from .regions import alike, classify_text, is_notice, overlap, share
from .standins import (
    EVERY_TOWN,
    NOTICE,
    US_STREETS,
    everyday_words,
    fake_house_number,
    free_street_names,
    lettering_leaks,
    no_street_words,
    plate_for,
)

# Second tries use short names: they letter more cleanly on a small sign.
SHORT_NAME = 10
NO_PARKING = "NO PARKING"
_BAN = re.compile(r"\bno\s+parking\b", re.IGNORECASE)
NUMBER_TRIES = 500  # a wall of letterboxes can use up every number of two digits


class Cast:
    def __init__(self, osm, lat: float | None, lon: float | None, rng: random.Random, visit: str = "") -> None:
        self._osm, self._lat, self._lon, self._rng, self._visit = osm, lat, lon, rng, visit.encode()
        self.decoy: Decoy | None = None  # signs, plates and their language
        self.scene: Decoy | None = None  # trees, hills and houses
        self._signs: list[tuple[str, Box, str | None]] = []  # kind, box, what it really says
        self._names: list[str] | None = None  # shuffled, free to use near the user
        self._streets: list[tuple[Any, str]] = []  # the real street (or a sign's box), and its stand-in
        self._numbers: dict[Any, str] = {}
        self._plates: dict[Any, str] = {}
        self.own: dict[Box, Box] = {}  # the box a street's blade is lettered in, and the sign's own

    # --- what the photo really says -------------------------------------------------

    def see(self, clues: Iterable[ClueFinding]) -> None:
        for c in clues:
            if c.box is not None:
                self.learn(c.kind, c.box, c.text)

    def learn(self, kind: str, box: Box, text: str | None) -> None:
        if (kind, box, text) not in self._signs:
            self._signs.append((kind, box, text))

    def readings(self, box: Box) -> list[str]:
        """What each look read off the signs in this box, "" for nothing legible. Empty if nobody looked.

        Two looks at one sign may read it a little differently ("4821", "No. 4821"), so whatever is
        compared with the real sign is compared with each reading on its own: against both at once, half
        of what is there looks like something new.
        """
        out: dict[str, str] = {}
        for _, b, text in self._signs:
            if text is not None and overlap(b, box) > 0.3:
                out.setdefault("".join(words(text)), text)
        return list(out.values())

    def elsewhere(self, box: Box) -> list[str]:
        """What the photo's other signs really say, but for words found in every town."""
        return [text for _, b, text in self._signs if text and overlap(b, box) <= 0.3 and not ordinary(text)]

    def notice(self, box: Box) -> bool:
        """Whether this tells drivers what to do (NO PARKING THURSDAY), whatever the clue finder calls it. A post
        may hold both, and then the street's name is what matters."""
        read = self._itself(box, is_notice)
        return any(map(is_notice, read)) and not any(classify_text(text) == "street_sign" for text in read)

    def no_parking(self, box: Box) -> bool:
        """A parking ban keeps its wording, even when the rest of the scene changes language."""
        read = self._itself(box, _BAN.search)
        parking = [t for t in read if _BAN.search(t)]
        # Drop a local street printed on the notice. A separate street sign on the same
        # post still needs the full street-sign edit, including its shape and lettering.
        return bool(parking) and not any(classify_text(t) == "street_sign" for t in read if t not in parking)

    def _itself(self, box: Box, order: Callable[[str], object]) -> list[str]:
        """What is read here, but for what is on another sign that this one overlaps: a name behind an ``order``, or an
        order that hangs in front of a name. (Whoever boxed this very sign read only one of them.)"""
        box = self.own.get(box, box)
        here = [(kind, text) for kind, b, text in self._signs if text and alike(b, box)]
        if any(order(text) for _, text in here):
            return [text for _, b, text in self._signs if text and share(b, box) >= 0.5]
        leads = lambda kind, t: kind == "business_name" or telling_words(t) or classify_text(t) != "business_name"  # noqa: E731
        named = any(leads(kind, text) for kind, text in here)
        return [text for text in self.readings(box) if not (named and order(text))]

    def only_a_number(self, box: Box) -> bool:
        """Whether the plate of a house names nobody and no place: US MAIL 4821, but not LI 4821 or 4821 HOLLOWAY RD. Nor
        OPEN 24 HOURS 4821: only the image model would know which number to change."""
        longer = lambda text: [w for w in words(text) if len(re.match(r"\d*", w)[0]) > 1]  # noqa: E731
        alone = lambda text: all(w[0].isdigit() for w in words(text))  # noqa: E731 - 4821-4823
        return all(only_notices(t) and (len(longer(t)) < 2 or alone(t)) for t in self.readings(box))

    def _real(self, box: Box) -> str:
        """All of them, one per line."""
        return "\n".join(self.readings(box))

    # --- stand-ins ------------------------------------------------------------------

    @property
    def numbers(self) -> set[str]:
        """The house numbers and plates made up so far, word by word. One can show at the edge of another sign."""
        return {w for made in (*self._numbers.values(), *self._plates.values()) for w in words(made)}

    @property
    def streets(self) -> list[str]:
        """The street names made up so far."""
        return [made for _, made in self._streets]

    def settle(self, decoy: Decoy | None, scene: Decoy | None = None) -> None:
        """The first look-alike place picked stays: half a photo from Spain and half from Chile fools nobody.
        The scenery may come from another place, ``scene``, if signs and plates look the same there."""
        self.decoy = self.decoy or decoy
        if self.scene is None:
            both = (scene, self.decoy) if scene and self.decoy else ()
            agree = len({(d.signs, d.plate, d.plates_look, d.language) for d in both}) == 1
            self.scene = scene if agree else self.decoy

    def _drawn(self, *real: str) -> bytes:
        """The same for the same words, all through a visit. Nobody without the visit's number can work it out."""
        return hmac.digest(self._visit, "|".join(real).encode(), "sha256")

    def _chance(self, kind: str, real: Any) -> random.Random:
        """Where a stand-in is drawn from. By pure chance if there is no visit, or nothing could be read."""
        return random.Random(self._drawn(kind, real)) if self._visit and real and isinstance(real, str) else self._rng

    def _everyday(self, kind: str, box: Box, again: bool = False, *real: str) -> str:
        rng = self._chance(f"{kind} {again}", self._real(box))  # the second try gets other words
        return everyday_words(kind, self._language, rng, *real)

    async def write(self, kind: str, box: Box, again: bool = False) -> tuple[str, str] | None:
        """What to letter on this sign: the text, and a second one for a cross street in the same box.

        None when the sign's wording is best left to the image model (a yard sign, a shop). ``again``
        is for a second try: a shorter name where the first was long, and fixed everyday words for
        those other signs. They get these at once while the map is silent, or if they are in another script.
        """
        if self.no_parking(box):
            # A fixed phrase only. Never copy the schedule, permit zone or other text from the photo.
            return NO_PARKING, ""
        if self.notice(box):
            return self._everyday(NOTICE, box, again), ""
        named = self._address(box) if kind in ("house_number", "map_or_address_text") else None
        if kind == "house_number" or named:
            if self._lat is None and any(name in EVERY_TOWN for _, name in self._streets):
                return self._everyday(kind, box), ""  # found after a sign got its name
            if self._lat is None or not named:
                return self._number(box), ""
            short = again and not self._shown_elsewhere(box, named)
            return self._capitals(box, f"{self._number(box)} {await self._street(named, shorten=short)}"), ""
        if kind == "license_plate":
            return self._plate(box), ""
        if kind == "street_sign":
            return await self._corner(box, again)
        unasked = kind in OSM_CHECKABLE and self._lat is not None and getattr(self._osm, "silent", False)
        # Made up in the script of the sign, the wording would still tell the country.
        # (A single odd letter may be a misreading.)
        foreign = any(foreign_letters(text) > 1 for text in self.readings(box))
        return (self._everyday(kind, box, again, self._real(box)), "") if again or unasked or foreign else None

    @property
    def _language(self) -> str:
        return self.decoy.language if self.decoy else "English"

    @property
    def abroad(self) -> bool:
        """Whether the stand-ins come from a place where signs aren't in English."""
        return self._language != "English"

    def _number(self, box: Box) -> str:
        said = self._real(box)
        real = next((w for w in said.split() if any(c.isdigit() for c in w)), "")
        key = "".join(c for c in real if c.isdigit()) or box
        rng = self._chance("number", key)
        for _ in range(NUMBER_TRIES):
            if key in self._numbers:
                break
            made = fake_house_number(real, rng)
            if made not in self._numbers.values() and not lettering_leaks("house_number", made, said.split("\n")):
                self._numbers[key] = made
        return self._numbers.get(key) or self._everyday("house_number", box)

    def _plate(self, box: Box) -> str:
        real = ["".join(words(text)).upper() for text in self.readings(box)]
        key = next(filter(None, real), box)
        if key not in self._plates:
            pattern = self.decoy.plate if self.decoy else "us"
            self._plates[key] = plate_for(pattern, real, self._chance("plate", key))
        return self._plates[key]

    @property
    def _numbered(self) -> bool:
        """Whether the photo shows a house number, on its own or in a written address."""
        return any(
            kind == "house_number" or (kind == "map_or_address_text" and self._address(box))
            for kind, box, _ in self._signs
        )

    def _address(self, box: Box) -> Any:
        """The street in a written address ("4821 Oak St", "Calle Mayor 12"), if that is what this says."""
        for line in self._real(box).splitlines():
            first, _, rest = line.strip().partition(" ")
            ahead, _, last = line.strip().rpartition(" ")
            for number, name in ((first, rest), (last, ahead)):
                named = streets_in(name) if DOOR.fullmatch(number.lower()) else []
                if named and named[0].kind:
                    return named[0]
        # The two lines of a plate may have been read one by one.
        lines = [line for _, b, text in self._signs if text and share(b, box) > 0.6 for line in text.splitlines()]
        if any(DOOR.fullmatch("".join(words(line))) for line in lines):
            return next((s for line in lines for s in streets_in(line) if s.kind), None)
        return None

    async def _corner(self, box: Box, again: bool) -> tuple[str, str]:
        here = self._real_streets(box)
        mine = here[0] if here else box
        # A second name in case the box holds a cross street too (corner posts usually do): the one
        # read there, else the nearest other street sign's, else a spare.
        beside = here[1] if len(here) > 1 else self._neighbour(box, mine)
        name = await self._street(mine, shorten=again and not self._shown_elsewhere(box, mine))
        also = await self._street(beside)
        return self._capitals(box, name), self._capitals(box, also)

    def _shown_elsewhere(self, box: Box, real: Any) -> bool:
        """Whether another sign in the photo has this street as well. The two must keep one name."""
        return any(
            overlap(b, box) <= 0.3 and any(_same(s, real) for s in streets_in(text or "")) for _, b, text in self._signs
        )

    def _real_streets(self, box: Box) -> list[Any]:
        out: list[Any] = []
        for s in streets_in(self._real(box)):
            # "4821 Oak St" comes as itself and as Oak St: here it is one sign for one street.
            out = [o for o in out if not (o.core.endswith(s.core) and o.core[: -len(s.core)].isdigit())]
            if not any(s.same(o) for o in out):
                out.append(s)
        return out

    def _neighbour(self, box: Box, mine: Any) -> Any:
        def far(b: Box) -> float:
            return abs(b.x0 + b.x1 - box.x0 - box.x1) + abs(b.y0 + b.y1 - box.y0 - box.y1)

        for _, b, _ in sorted((s for s in self._signs if s[0] == "street_sign"), key=lambda s: far(s[1])):
            if overlap(b, box) > 0.3:
                continue
            for other in self._real_streets(b) or [b]:
                if not _same(other, mine):
                    return other
        return ("second sign", box)

    def _capitals(self, box: Box, text: str) -> str:
        """Street signs are mostly in capitals; follow the real one only if it was read in mixed case."""
        letters = [c for c in self._real(box) if c.isalpha()]
        return text if letters and any(c.islower() for c in letters) else text.upper()

    async def _street(self, real: Any, shorten: bool = False) -> str:
        known = next((i for i, (r, _) in enumerate(self._streets) if _same(r, real)), None)
        if known is None:
            name = await self._new_name(real, short=shorten)
            self._streets.append((real, name))
            return name
        name = self._streets[known][1]
        if shorten and len(name) > SHORT_NAME:
            name = await self._new_name(real, short=True)
            self._streets[known] = (self._streets[known][0], name)
        return name

    async def _new_name(self, of: Any, short: bool) -> str:
        if self._names is None:
            if self._lat is None:
                self._names = list(EVERY_TOWN)
            else:
                pool = list(self.decoy.names) if self.decoy and self.decoy.names else list(US_STREETS)
                self._names = await free_street_names(self._osm, pool, self._lat, self._lon) or []
            self._rng.shuffle(self._names)
        real = [s.core for _, _, text in self._signs for s in streets_in(text or "")]
        used = [street(name).core for _, name in self._streets]
        order = list(self._names)
        if self._visit and hasattr(of, "core"):
            # Each name has a place of its own in the draw. One that isn't free around the next photo moves no other.
            order.sort(key=lambda n: self._drawn("street", of.core, of.kind or "", n))
        if short:
            order.sort(key=lambda n: len(n) > SHORT_NAME)
        if self._lat is None and self._numbered:
            order = []
        for name in order:
            self._names.remove(name)  # one that doesn't fit now never will: a street map has a hundred real names
            core = street(name).core
            # Nothing like a real sign here, and never one word twice ("Oak St" beside "Oak Ln").
            if not any(close(core, c) for c in (*real, *used)):
                return name
        taken = {name for _, name in self._streets}
        words = no_street_words(self.decoy)
        return next((w for w in words if w not in taken), words[0])


def _same(a: Any, b: Any) -> bool:
    if hasattr(a, "same") and hasattr(b, "same"):
        return a.same(b)
    return a == b
