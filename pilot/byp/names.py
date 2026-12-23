"""Names read off signs against names on the map.

The map server matches text with an old, small pattern language and eats backslashes, so our old
pattern for "Oak Street" (with ``\\s`` for the gap) could never match a space: every name of two
or more words came back as "not on the map" (found Dec 21). The map server now only gets a coarse
filter made of plain letters, and the comparing happens here, where tests can reach it: capitals,
accents, "St" and "Street", "2nd" and "Second", and "East Oak St" all agree.

Pure functions. Nothing here is logged, stored or sent anywhere.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher

# Street types and their short forms, all compared as the first spelling.
_TYPES = {
    "street": "st str", "avenue": "ave av aven avenida avda avd", "boulevard": "blvd bvd boul", "drive": "dr drv",
    "road": "rd", "lane": "ln", "court": "ct crt", "place": "pl", "parkway": "pkwy pky pkway", "highway": "hwy",
    "way": "wy", "circle": "cir circ", "terrace": "ter terr tce", "trail": "trl", "square": "sq",
    "crescent": "cres", "close": "", "alley": "aly", "loop": "lp", "row": "", "path": "", "walk": "", "run": "",
    "pass": "", "point": "pt", "plaza": "plz", "mews": "", "grove": "grv", "gardens": "gdns",
}
# These come before the name instead: Calle Mayor, Rue de la Paix.
_LEADING = {"calle", "camino", "paseo", "rue", "chemin", "allee", "via", "viale", "corso", "piazza", "rua", "travessa"}
_EITHER_END = {"avenue", "boulevard", "place", "plaza"}
TYPES = {s: full for full, short in _TYPES.items() for s in (full, *short.split())} | {t: t for t in _LEADING}
_DIRECTIONS = set("n s e w ne nw se sw north south east west northeast northwest southeast southwest".split())
_LITTLE = set("the of de del la las los el du des le les di da do dos das y".split())
_WRITTEN_OUT = {"st": "saint", "ste": "sainte", "mt": "mount", "ft": "fort"}
_ORDINALS = {
    word: f"{n}{'th' if n > 3 else ('st', 'nd', 'rd')[n - 1]}"
    for n, word in enumerate(
        "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth "
        "fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split(),
        1,
    )
}
_ORDINAL_WORDS = {number: word for word, number in _ORDINALS.items()}

# Words on signs and maps everywhere: sharing one says nothing about the place.
GENERIC = (
    set(TYPES)
    | _DIRECTIONS
    | _LITTLE
    | set(
        "and at to for in on by an a no not or with from this that your our you all any please keep off out only "
        "welcome home homes house houses private property parking park tow away zone vehicle vehicles car cars sweeping "
        "monday tuesday wednesday thursday friday saturday sunday mon tue tues wed thu thur thurs fri sat sun except "
        "anytime time hours hour minutes minute min stop slow school schools elementary primary middle high preschool "
        "sale sold rent lease open closed notice warning caution danger permit required limit side speed mph kph yield "
        "dead end exit entrance entry visitor visitors guest guests resident residents customer customers fire hydrant "
        "loading bus taxi trespassing smoking dog dogs pet pets beware camera cameras video surveillance security alarm "
        "watch neighborhood neighbourhood community association center centre church club estate estates village town "
        "city county state public library hospital station store shop market cafe restaurant bar office building "
        "company services service inc llc ltd co am pm one two vote elect hoa".split()
    )
)
_LETTERS = str.maketrans({"ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "đ": "d", "ð": "d", "ł": "l", "þ": "th", "ı": "i"})
_NO_SPACES = re.compile(r"[\u2e80-\u9fff\uac00-\ud7af\u1100-\u11ff\uf900-\ufaff]")  # Chinese, Japanese, Korean


def fold(text: str) -> str:
    """Lower case, accents off, apostrophes closed up: 'CALLE SAN JOSE' agrees with 'Calle San José'."""
    t = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", text).casefold())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"['’‘`´]", "", t).translate(_LETTERS)


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", fold(text))


def foreign_letters(text: str) -> int:
    """How many letters and digits are in a script that isn't ours: Greek, Cyrillic, Chinese..."""
    return sum(not (c.isascii() or unicodedata.name(c, "").startswith("LATIN ")) for c in "".join(words(text)))


# --- streets ----------------------------------------------------------------


@dataclass(frozen=True)
class Street:
    """A street name taken apart."""

    core: str  # the name itself, closed up: "oak", "meadowbrook", "2nd"
    kind: str | None  # "street", "avenue"...; None when the sign leaves it out

    def same(self, other: Street) -> bool:
        """The same street, also when one side leaves out St or Ave."""
        return self.core == other.core and (self.kind == other.kind or None in (self.kind, other.kind))


def _street_words(text: str) -> list[str]:
    toks = words(re.sub(r"\bc\s*/", "calle ", text, flags=re.IGNORECASE))
    # "2 ND ST", read with a gap, is "2nd St".
    for i in range(len(toks) - 3, -1, -1):
        if toks[i].isdigit() and toks[i + 1] in {"st", "nd", "rd", "th"} and toks[i + 2] in TYPES:
            toks[i : i + 2] = [toks[i] + toks[i + 1]]
    # German names carry the type inside the word: Hauptstr. is Hauptstrasse.
    return [t + "asse" if len(t) > 5 and t.endswith("str") else t for t in toks]


def _without_directions(toks: list[str]) -> list[str]:
    """'E Oak St NW' without its compass points; 'North Ave' and 'E St' keep theirs."""
    named = lambda rest: any(t not in TYPES and t not in _DIRECTIONS for t in rest)  # noqa: E731
    while len(toks) > 1 and toks[0] in _DIRECTIONS and named(toks[1:]):
        toks = toks[1:]
    while len(toks) > 1 and toks[-1] in _DIRECTIONS and named(toks[:-1]):
        toks = toks[:-1]
    return toks


def street(text: str) -> Street:
    toks = _without_directions(_street_words(text))
    first, last = (TYPES.get(toks[0]), TYPES.get(toks[-1])) if toks else (None, None)
    kind = None
    if len(toks) > 1 and first in _LEADING:
        kind, toks = first, toks[1:]
    elif len(toks) > 1 and last:
        kind, toks = last, toks[:-1]
    elif len(toks) > 1 and first in _EITHER_END:
        kind, toks = first, toks[1:]
    toks = [t for t in toks if t not in _LITTLE] or toks
    return Street("".join(_WRITTEN_OUT.get(t, _ORDINALS.get(t, t)) for t in toks), kind)


def split_streets(text: str) -> list[str]:
    """The separate names on one sign or corner post: 'OAK ST ELM AVE' is two."""
    out: list[str] = []
    for part in re.split(r"(?<!\bc)/|[&|;,\n•·+@]|\band\b|\bat\b", text, flags=re.IGNORECASE):
        run: list[str] = []
        for tok in _street_words(part):
            leads = bool(run) and TYPES.get(run[0]) in _LEADING
            if leads:
                new = len(run) > 1 and TYPES.get(tok) in _LEADING | _EITHER_END - {"place", "plaza"}
            else:
                body = _without_directions(run)
                new = len(body) > 1 and body[-1] in TYPES and tok not in TYPES and tok not in _DIRECTIONS
            if new:
                out.append(" ".join(run))
                run = []
            run.append(tok)
        if run:
            out.append(" ".join(run))
    return out


def streets_in(text: str) -> list[Street]:
    out: list[Street] = []
    for name in split_streets(text):
        toks = name.split()
        out.append(street(name))
        if len(toks) > 2 and toks[0].isdigit():
            out.append(street(" ".join(toks[1:])))  # an address: 4821 Oak St is on Oak St
    return [s for s in out if s.core]


class StreetIndex:
    """Streets on the map, ready for many questions."""

    def __init__(self, map_names: Iterable[str]) -> None:
        self._kinds: dict[str, set[str | None]] = {}
        for name in map_names:
            s = street(name)
            self._kinds.setdefault(s.core, set()).add(s.kind)

    def __contains__(self, name: str) -> bool:
        """Whether any street written in ``name`` is here."""
        for s in streets_in(name):
            kinds = self._kinds.get(s.core)
            if kinds and (s.kind in kinds or s.kind is None or None in kinds):
                return True
        return False


def street_on_map(name: str, map_names: Iterable[str]) -> bool:
    """Whether any street written in ``name`` is one of the streets on the map."""
    return name in StreetIndex(map_names)


def close(a: str, b: str) -> bool:
    """Whether two closed-up names could be the same one, a letter or two lost or swapped."""
    if a == b:
        return bool(a)
    return min(len(a), len(b)) >= 4 and SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.6


# --- other names --------------------------------------------------------------


def _holds(long: list[str], short: list[str]) -> bool:
    n = len(short)
    return any(long[i : i + n] == short for i in range(len(long) - n + 1))


def same_place(sign: str, map_name: str) -> bool:
    """Whether a sign names this place on the map.

    One has to hold all the other's words in order ("Welcome to Riverbend Estates" and "Riverbend
    Estates"), or both start with the same two, and at least one shared word has to be more than
    the kind found on signs everywhere. Short names have to match whole.
    """
    a, b = ([TYPES.get(w, w) for w in words(t)] for t in (sign, map_name))
    if not a or not b:
        return False
    if _NO_SPACES.search(sign) or _NO_SPACES.search(map_name):
        short, long = sorted(("".join(a), "".join(b)), key=len)
        return len(short) > 1 and short in long
    if a == b:
        return len("".join(a)) > 2
    short, long = sorted((a, b), key=len)
    if len("".join(short)) < 5 or not any(_telling(w) for w in short):
        return False
    return _holds(long, short) or (len(short) > 1 and a[:2] == b[:2] and any(_telling(w) for w in a[:2]))


# 8AM, 25MPH, 2HR: numbers found on parking and speed signs everywhere.
_EVERYDAY_NUMBER = re.compile(r"\d{1,2}(am|pm|a|p|min|mins|h|hr|hrs|mph|kph|kmh|km|ft|st|nd|rd|th)?")


def _telling(word: str) -> bool:
    return word not in GENERIC and len(word) > 2 and not _EVERYDAY_NUMBER.fullmatch(word)


def telling_words(text: str) -> list[str]:
    """The words in a sign's text that could point somewhere (not NO, PARKING, 8AM, STREET...)."""
    return [w for w in words(text) if _telling(w)]


# These stand on signs everywhere, and streets and stations are named after them all the same: CHURCH ST, COURT ST.
_NAMES_TOO = frozenset(
    "church market park school station high middle center centre state city county town village library hospital club "
    "community estate estates house home court grove circle terrace square plaza point place row gardens loop trail "
    "highway parkway avenue boulevard crescent alley".split()
)
_BEHIND_NORTH = _NAMES_TOO | {"end", "side"}
_NO_NAMES = (GENERIC - _DIRECTIONS - _NAMES_TOO - {"public", "office", "shop"}) | set(
    "my us is it up go so be we if as hi ok wrong right left turn through thru traffic before icy hidden bike bicycle "
    "truck foot".split()
)
_NUMBERED = {"street", "avenue", "road", "drive", "lane", "court", "place", "terrace", "circle", "boulevard"}


def _names_street(word: str, kind: str) -> bool:
    """Whether a street can be called this, by the word in front of ST or LN: CHURCH, OX or 2ND, but not ONE (WAY), FIRE
    (LANE) or PRIVATE (DRIVE)."""
    if word[0].isdigit():
        return TYPES[kind] in _NUMBERED and bool(re.fullmatch(r"\d{1,3}(st|nd|rd|th)?", word))
    return word not in _NO_NAMES


def plain_names(text: str, pairs: bool = True) -> set[str]:
    """The names on a sign that may have no telling word: the CHURCH of CHURCH ST, the 2ND of 2ND AVE, and SOUTH STATION,
    PARK CITY (these are the ``pairs``) and AVENUE A, closed up."""
    out, toks = set(), _street_words(text)
    everyday = not any(map(_telling, toks))  # HILLCREST HIGH SCHOOL has a name of its own
    for a, b, then in zip(toks, toks[1:], [*toks[2:], ""]):
        if (b in ("drive", "walk") and then in _NO_ADDRESS) or (b == "court" and then == "house"):
            continue
        if b in TYPES and b not in _LEADING:
            if _names_street(a, b):
                out.add(a)
        elif pairs and ((a in _DIRECTIONS and b in _BEHIND_NORTH) or (everyday and a in _NAMES_TOO and b in _NAMES_TOO)):
            out.add(a + b)
        elif a == "avenue" and len(b) == 1 and b.isalpha():
            out.add(a + b)
    return out


DOOR = re.compile(r"\d+[a-z]?")  # 7, 12A, 4821
# What a number counts, and what it is the end of: 2 HOUR PARKING, 4 WAY, 3 TONS, SPEED LIMIT 25, 8 TO 6.
_COUNTED = frozenset(
    "hour hours hr hrs minute minutes min mins day days week weeks month months year years am pm mph kph km mile miles "
    "ft feet ton tons lb lbs kg cent cents item items bed beds bedroom bedrooms bath baths car cars acre acres block "
    "blocks way off for to thru through sale rent".split()
)
_UP_TO = frozenset("limit speed to thru through till until zone exit route".split())
_NO_ADDRESS = {"in", "ins", "up", "thru", "through"}  # WALK IN, DRIVE THRU
_ROADS = _LEADING | set("route rte rt highway hwy us i sr cr fm".split())  # HWY 12, CR 26, CALLE 8
_COMPOUND = re.compile(r".{3,}(strasse|str|gasse|straat|laan|plein|platz|allee|weg)")


def _at_a_street(said: list[str], i: int) -> bool:
    """Whether the number at ``i`` is in front of a street (12 CHURCH CLOSE, 12 RUE DE LA GARE) or behind one (CALLE MAYOR
    12, HAUPTSTRASSE 12)."""
    for j in range(i + 1, min(i + 5, len(said))):
        before, w, then = said[j - 1], said[j], "".join(said[j + 1 : j + 2])
        if w not in TYPES:
            continue
        if j == i + 1:
            if then and (w in _LEADING or TYPES[w] in _EITHER_END):
                return True
        elif (_names_street(before, w) or (before == "the" and j == i + 2)) and then not in _NO_ADDRESS:
            return True
    behind = said[max(0, i - 4) : i]
    if not behind:
        return False
    named = len(behind) > 1 and behind[-1] in TYPES and _names_street(behind[-2], behind[-1])
    return named or bool(_COMPOUND.fullmatch(behind[-1])) or any(w in _LEADING for w in behind[:-1])


def address_numbers(text: str) -> set[str]:
    """The numbers in a text that stand where an address has one. However short, they are on somebody's door, and words
    from signs everywhere name a street beside them. (24 HOURS WALK IN has none.)"""
    said = words(text)
    return {said[i] for i in _doors(said) if _at_a_street(said, i)}


_CLOCK = re.compile(r"\b\d{1,2}(:\d\d|[:.]\d\d\s*[ap]\.?m)\b|\bclass of \d{4}\b", re.IGNORECASE)  # 11:30, 11.30 AM


def door_numbers(text: str, every: bool = False) -> set[str]:
    """Those, a road's (CR 26), and one that a sign begins with (12 KESTREL BAKERY). ``every``: all that aren't the hours
    or the like."""
    text = _CLOCK.sub(" ", text)
    said = words(text)
    first = len(said) > 1 and not said[1][0].isdigit()
    roads = re.findall(r"\b(?:co|county|state) (?:rd|road) (\d+[a-z]?)\b", " ".join(said))
    roads += [n for i, n in enumerate(said) if i and said[i - 1] in _ROADS and _number(said, i)]
    return {*roads} | address_numbers(text) | {said[i] for i in _doors(said) if every or (i == 0 and first)}


def _doors(said: list[str]) -> list[int]:
    return [i for i in range(len(said)) if _number(said, i) and not (i and said[i - 1] in _UP_TO)]


def _number(said: list[str], i: int) -> bool:
    """Whether this is a number that counts nothing: not 2 HOUR PARKING, but 48 BATH AVE and 12 FT GREENE PL."""
    then = [*said[i + 1 :], "", "", ""]
    counts = then[0] in _COUNTED and then[2 if then[0] == "ft" else 1] not in TYPES
    return bool(DOOR.fullmatch(said[i])) and not counts


# --- words found in every town ----------------------------------------------------

# Road orders, doors, warnings and greetings read the same in any English-speaking town. They don't
# narrow a place down, and changing them is what makes a fix look fake (a red octagon that says OPEN).
# Left out on purpose: names, trades, kinds of place, anything a map or a listing could be searched for
# (dead end, for sale), and other languages, which point to a country.
_ORDINARY = """
  stop, yield, give way, slow, slow down, one way, all way, wrong way, do not enter, no entry, keep left, keep right,
  no left turn, no right turn, no u turn, no turn on red, no parking, no stopping, no standing, any time, parking,
  speed limit,
  speed, limit, road work ahead, road closed, road closed ahead, detour, walk, don't walk, police, ambulance, taxi,
  open, closed, come in, come back soon, enter, entrance, exit, exit only, fire exit, emergency exit, push, pull,
  sale, welcome, hello, hi, home, home sweet home, please, please knock, ring bell,
  caution, warning, danger, keep out, private, private property, no trespassing, no smoking, wet floor, beware of dog,
  beware of the dog, no soliciting, fragile, do not touch,
  happy, birthday, happy birthday, merry, christmas, merry christmas, happy holidays, new year, happy new year,
  halloween, happy halloween, easter, happy easter, anniversary, happy anniversary, congrats, congratulations,
  just married, thank you, thanks, love, i love you, love you, good luck, best wishes, get well soon, mom, mum, dad
"""


def _bare(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text).upper() if c.isalnum())


ORDINARY = frozenset(_bare(phrase) for phrase in _ORDINARY.split(","))
ORDINARY_WORDS = frozenset(words(_ORDINARY))
_ROAD_NUMBER = re.compile(r"[234]WAY|(SPEED)?LIMIT\d{1,2}")
# OCR reads ST0P and EX1T. Undone only to compare with the list above.
_LOOKALIKES = str.maketrans("015", "OIS")
_LONGEST = 5  # words in the longest phrase above, and then some


def _ordinary_phrase(bare: str) -> bool:
    if bare in ORDINARY or _ROAD_NUMBER.fullmatch(bare):
        return True
    return bool(re.search(r"[^\W\d_]{2}", bare)) and bare.translate(_LOOKALIKES) in ORDINARY


def ordinary(text: str | None) -> bool:
    """Whether every word on a sign is one found on signs in any town: "STOP", "STOP ALL WAY".

    A bare number never is: 25 can be a house.
    """
    parts = [b for b in (_bare(w) for w in (text or "").split()) if b]
    fits = [True] + [False] * len(parts)  # fits[i]: the first i words are all ordinary phrases
    for end in range(1, len(parts) + 1):
        fits[end] = any(
            fits[start] and _ordinary_phrase("".join(parts[start:end])) for start in range(max(0, end - _LONGEST), end)
        )
    return bool(parts) and fits[-1]


# --- what plates, doors and letterboxes say in any town ---------------------------

# These are names as well: BELL, DEER PARK, PARK CITY. In front of some words and behind others, they aren't: DEER XING,
# OPEN HOUSE.
_ALSO_NAMES = _NAMES_TOO - ORDINARY_WORDS | set(
    "bell love merry good best block cross rock bridge deer duck horse golf snow hidden light van sharp law hunting "
    "spring summer autumn fall winter".split()
)
_BEHIND = frozenset(
    "ring no not dont open happy hello falling fallen red flashing traffic low narrow lane slow bus police fire free for "
    "by state".split()
)
_IN_FRONT_OF = frozenset(
    "xing crossing route emergency removal cart carts driveway entrance ahead accessible traffic ice ices icy may out "
    "closed curve curves turn turns enforced zone bus speed children voltage watch limit limits ends christmas birthday "
    "new luck wishes you day".split()
)
_NO_STREETS = frozenset(
    "fire lane,bus lane,bike lane,one way,thru street,thru road,through street,through road,private road,private drive,"
    "private lane,private street".split(",")
)
_BETWEEN = frozenset("the of a an and or to at in on by for from with".split())
_SMALL = _BETWEEN | _DIRECTIONS | _ROADS | (set(TYPES) - _NAMES_TOO) | {"family"}
# NO OUTLET hangs under a street's name, NO SOLICITING and US MAIL beside a number, anywhere: our lettering may have them
# beside it. (The check is stricter. For it, only the ORDINARY phrases say nothing.)
_ON_NOTICES = (ORDINARY_WORDS | (GENERIC - _LITTLE)) - _ALSO_NAMES - _SMALL | set(
    "outlet thru through traffic must signal merge bump bumps hump humps dip ends begin clear driveway bike bikes "
    "bicycle bicycles truck trucks buses carts route roundabout cul sac crossing xing ped pedestrian pedestrians "
    "child children kids play playing deaf blind handicap handicapped accessible reserved area ducks horses ice icy ices "
    "evacuation narrow narrows pavement loose gravel falling fallen rocks flooded weight tons low clearance height "
    "railroad radar photo enforced checked cleaning crime drug gun smoke tobacco free littering loitering dumping fine "
    "adopt local over under before after when are is does will be may my it us if up both either around turns turnaround "
    "present like live here there stand share twenty plenty steep grade curve curves rough soft shoulder corner "
    "violators unauthorized towed owner owners expense person persons suspicious activity reported neighbor call dig "
    "curb clean leash premises grass posted animals cat cats armed response mail letters newspaper newspapers parcels "
    "packages deliveries delivery leave front rear approved postmaster general flyers junk solicitors doorbell letterbox "
    "mailbox door gate garage reception stairs upstairs downstairs elevator lobby unit apt suite leasing manager tenant "
    "vacancy appointment use other closing recycle recycling garbage trash meter water gas electric voltage sprinkler "
    "dept connection standpipe ft cash atm masks shoes remove wifi protected recording smile bless blessed sundays sign "
    "sides full were tsunami hurricane flashing cart removal limits trespassers prosecuted youre allowed pick step "
    "crosswalk authorized motor motorized overnight prohibited own risk parallel pay reduce reduced carefully safely "
    "slowly progress residence members employees staff restroom turning passing care calming press button now apartments "
    "room help wanted hiring menus advertising advertisements religion politics agents peddlers callers disturb quiet "
    "wipe feet incoming outgoing slot parcel package letter box return sender within vaping wheelchair ramp mind ceiling "
    "hats seasons greetings polling skateboarding we hr hrs mins lb lbs".split()
)

# Beside a number any other word can be somebody's name: MAY 4821, THE WEST FAMILY, RED GATE.
_PLATES = """
  us mail, mail, mail only, mail slot, mailbox, outgoing mail, incoming mail, approved by the postmaster general,
  letters, newspaper, newspapers, parcels, parcel box, packages, delivery, deliveries, no junk mail, no flyers,
  no advertising, no soliciting, no solicitors, no solicitation, no trespassing, no smoking, no pets, no hunting,
  no outlet, dead end, no turnaround, no turn around, beware of dog, beware of dogs, beware of the dog, keep out,
  private, private property, private residence, private drive, private driveway, private lane, private road, driveway,
  do not block, do not enter, no parking, parking, parking only, private parking, visitor parking, guest parking,
  resident parking, tenant parking, customer parking, reserved parking, reserved, tow away zone, fire lane, hour, hr, hrs,
  hours, open 24 hours, please, knock, ring bell, ring doorbell, doorbell, do not disturb, use other door,
  use side door, remove shoes, close gate, gate closed, keep gate closed, welcome, welcome home, home, home sweet home,
  merry christmas, happy holidays, bless this house, bless this home, thank you, open house, house for sale,
  house for rent, for sale, for sale by owner, for rent, for lease, now leasing, leasing office, sold, available, open,
  closed, push, pull, entry, entrance, main entrance, exit, exit only, office, main office, garage, front door,
  side door, back door, rear, upstairs, downstairs, basement, elevator, floor, first floor, second floor, lobby, unit,
  units, apt, apts, apartments, suite, building, bldg, residence, store, address, manager, no vacancy, vacancy, warning,
  caution, danger, security, video surveillance, high voltage, gas meter, water meter, electric meter, meter, fire dept,
  fdc, sprinkler, hydrant, recycling, only, po box, p o box, enter, visitor, visitors, guests, resident, residents,
  hidden driveway, shop, stop, smile, alarm, electric, trash, hello, thanks, dog, dogs, come in, our home, emergency,
  public, happy easter, happy halloween, soliciting, upper, lower, front, no entry, customers only, enter here,
  do not block driveway, blind driveway, pull to open, push to open, welcome to our home, side entrance, rear entrance,
  front entrance, service entrance, parking in rear, parking in back, by appointment, by appointment only, garage sale,
  yard sale, estate sale, room for rent, apartment for rent, members only, staff only, employees only, residents only,
  cash only, pets welcome, dog on premises, dogs on premises, fire alarm, fire dept connection, permit parking,
  employee parking, handicap parking, use back door, use side entrance, on grass, private dr, private rd, private ln,
  north entrance, south entrance, east entrance, west entrance, to rear, open sundays, property manager, meter room,
  packages here, leave packages, leave packages here, package delivery, push button, steep driveway, protected by alarm,
  cats welcome, give thanks, no smoking or vaping
"""
_NO_FAMILY = _BETWEEN - {"an", "to"} | {"family"}


def _one_of(these: Iterable[str]) -> str:
    return "(?:" + "|".join(sorted(these, key=len, reverse=True)) + ")"


_ON_A_STREET = r"(?! (?:st|ave|av|rd|ln|dr|ct|blvd|cir|ter|pl)\b)"  # WELCOME LN
_ON_PLATES = re.compile(rf"\b{_one_of(p.strip() for p in _PLATES.split(','))}\b{_ON_A_STREET}")
_TIMES = re.compile(r"\b(?:24 7|\d{1,2} (?:hours?|hrs?|days?|minutes?|mins?|years?|am|pm))\b" + _ON_A_STREET)
_NOT_ALLOWED = re.compile(r"\bno (?:u |thru )?(\w+)(?: or (\w+)| parking)?\b" + _ON_A_STREET)  # NO TRUCKS, NO SMOKING OR VAPING
_SHORT_TYPES = {s for s, full in TYPES.items() if s != full}


def without_times(text: str) -> str:
    """OPEN of OPEN 24 HOURS, and SUNDAY WORSHIP of SUNDAY WORSHIP 10:30 AM."""
    return _TIMES.sub(" ", " ".join(words(_CLOCK.sub(" ", text))))


def beside_phrases(text: str) -> list[str]:
    """What a plate says apart from NO SOLICITING, U.S. MAIL and the like."""
    said = " ".join(words(re.sub(r"\bu\W{0,2}s\b", "us", text, flags=re.IGNORECASE)))
    said = re.sub(r"\b(\d\w*) to (?=\d)", r"\1 ", said)  # 9 TO 5
    said = _NOT_ALLOWED.sub(lambda m: " " if {m[1], m[2] or m[1]} <= _ON_NOTICES else m[0], _ON_PLATES.sub(" ", said))
    return [w for w in said.split() if w != "no"]


def _of_notices(said: list[str]) -> list[bool]:
    """Which of these words belong to a notice: all of FIRE LANE, SLOW DEER XING and NO OUTLET, none of DEER PARK and
    FRONT ST."""
    out = [w in _ON_NOTICES for w in said]
    for i, (before, w, then) in enumerate(zip(["", *said], said, [*said[1:], ""])):
        if w in _ALSO_NAMES:
            place = then in TYPES or then in _NAMES_TOO
            out[i] = not place and (before in _BEHIND or then in _IN_FRONT_OF)
        elif w in TYPES:
            out[i] = i > 0 and out[i - 1]
        elif out[i] and then in TYPES and then not in _LEADING:
            # FIRE LANE and PRIVATE RD, but not WELCOME LN and DEAD END RD
            out[i] = not _names_street(w, then) and (then not in _SHORT_TYPES or f"{w} {TYPES[then]}" in _NO_STREETS)
    return out


def only_notices(text: str) -> bool:
    """Whether a letterbox or a plate has only numbers and phrases that name nobody: U.S. MAIL 4821."""
    return all(DOOR.fullmatch(w) or w in {"a", "and"} for w in beside_phrases(text))


def without_notices(text: str) -> str:
    """HOLLOWAY RD of HOLLOWAY RD NO PARKING 8AM TO 6PM. A sign that says nothing else keeps its words."""
    said = words(text)
    left = [w for w, notice in zip(said, _of_notices(said)) if not notice]
    if len(left) < len(said):
        hour = lambda w: _EVERYDAY_NUMBER.fullmatch(w) and w[-2:] not in {"st", "nd", "rd", "th"}  # noqa: E731
        left = [w for w in left if not (w in _BETWEEN or hour(w))]
    return " ".join(left or said)


def names_on(text: str, plate: bool = False) -> list[str]:
    """The words on a sign that may name somebody or some place: DEER PARK, but none of DEER XING, NO OUTLET, US MAIL and
    4821. On a house's ``plate``, DEER is a name in front of XING too, and so is a word that has only a number beside it:
    MAY 4821."""
    said = words(text)
    left = beside_phrases(text) if plate else said
    says = [w for w, notice in zip(said, _of_notices(said)) if w in left and not (notice and not (plate and w in _ALSO_NAMES))]
    number = lambda w: DOOR.fullmatch(w) or _EVERYDAY_NUMBER.fullmatch(w)  # noqa: E731
    names = [w for w in says if not (w in _SMALL or number(w) or (plate and len(w) == 1))]
    if names or not plate:
        # COURT is a name on THE COURT FAMILY 4821, and none on 4821 HOLLOWAY COURT, where ours may have one as well.
        after = {b for a, b in zip(said, said[1:]) if b in TYPES and (a in names or re.fullmatch(r"\d+(st|nd|rd|th)", a))}
        return [w for w in names if not (plate and w in after)]
    alone = [w for w in left if len(w) > 1 and not number(w) and w not in _SHORT_TYPES | _NO_FAMILY]
    alone = [w for w in alone if w not in _DIRECTIONS] or alone
    return alone if len(alone) == 1 else []


# What a shop, a school or a campaign says it is, beside its name: HOLLOWAY BAKERY, HOLLOWAY FOR SHERIFF.
_TRADES = frozenset(
    "bakery bagels donuts doughnuts coffee roasters espresso tea deli pizza pizzeria pasta grill grille bbq barbecue "
    "burger burgers tacos taqueria sushi noodles ramen wings steakhouse seafood chicken sandwiches thai chinese mexican "
    "italian indian kitchen diner eatery buffet catering pub tavern brewery brewing lounge cocktails beer wine wines "
    "liquor liquors spirits cream yogurt candy chocolate juice smoothies grocery groceries supermarket food foods "
    "produce meats butcher pharmacy drugs drugstore clinic medical dental dentist dentistry orthodontics doctor doctors "
    "health healthcare wellness urgent vision optical eyecare chiropractic therapy physical veterinary vet grooming "
    "salon hair nail nails spa barber barbers barbershop beauty massage tanning tattoo fitness gym yoga dance studio "
    "studios karate gallery art arts music books bookstore toys gifts florist flowers jewelry jewelers antiques "
    "furniture mattress carpet flooring lighting hardware lumber paint supply supplies tools rental rentals self "
    "storage moving movers auto automotive motors tire tires brake brakes repair repairs collision towing wash oil lube "
    "parts fuel laundry laundromat cleaners dry tailor alterations shoe clothing boutique fashion printing copies "
    "shipping signs bank banking credit union insurance tax taxes accounting loan loans mortgage financial finance law "
    "lawyer lawyers attorney attorneys legal notary realty realtor realtors properties management construction "
    "contractor contractors contracting builders remodeling roofing plumbing plumber heating cooling hvac air "
    "conditioning electrical electrician painting landscaping lawn pest control fencing windows doors pools solar "
    "energy power wireless phones computers electronics sports sporting goods travel hotel motel inn suites chapel "
    "baptist lutheran methodist catholic presbyterian episcopal christian ministries ministry worship bible academy "
    "college university campus district department council mayor sheriff police commissioner board education senate "
    "senator congress representative governor president clerk treasurer trustee candidate reelect republican democrat "
    "class classes seniors graduate graduates graduation congratulations congrats proud student students football "
    "baseball softball soccer basketball volleyball team lessons daycare childcare kindergarten nursery playground pool "
    "golf tennis lake beach marina swimming trailhead cemetery funeral parks townhomes condominiums condos business "
    "shopping farmers historic senior living rules supervised dawn dusk sunrise sunset dark lifeguard duty litter "
    "cleanup sewer utility utilities waste disposal sanitation hauling hot ashes authority agency agent agents animal "
    "band boat boats bowling breakfast lunch dinner carnival change cinema theater theatre cold coming consignment country "
    "dollar eggs est feed seed seeds garden gutters siding homeowners ins judge league lotto museum nature outfitters "
    "parent parents pastor patients pawn photography post pray preserve recreation rev reverend save souvenirs subs surf swim "
    "teacher teachers thrift tree trees united vape yard yards dds dmd dvm esq cpa phd sons mondays tuesdays wednesdays "
    "thursdays fridays saturdays courthouse cityhall townhall villagehall realestate mobilehome mobilehomes".split()
)


# Somebody on a campaign's or a realtor's sign.
_SURNAMES = frozenset(
    "barber beach butcher chapel christian church close coffee dance flowers free kitchen lake law low may music park parks "
    "pool power self wine".split()
)
_MAY_BE_A_SURNAME = _SURNAMES | _ALSO_NAMES | set(
    "bank box cash child class day fine home house lane north person proud south street sweet west".split()
)
_FIRST_NAMES = frozenset(
    "james robert john michael mike david dave william bill richard joseph joe thomas tom charles christopher chris daniel "
    "dan matthew matt anthony tony mark steven steve paul andrew andy joshua josh kenneth ken kevin brian george timothy tim "
    "edward ed ronald ron jason jeffrey jeff ryan jacob gary nicholas nick eric jonathan stephen larry justin scott brandon "
    "benjamin ben samuel sam gregory greg alexander alex patrick frank raymond ray jack dennis jerry aaron jose adam nathan "
    "henry peter kyle bob jim don mary patricia pat jennifer jen linda elizabeth liz barbara susan sue jessica karen sarah "
    "sara lisa nancy sandra ashley emily kimberly kim betty margaret donna michelle carol amanda melissa deborah debra "
    "stephanie rebecca sharon laura cynthia cindy dorothy amy kathleen kathy angela shirley emma brenda nicole pamela pam "
    "samantha anna ann anne katherine kate christine christina rachel olivia carolyn maria janet heather diane diana "
    "catherine julie julia helen joyce lauren kelly joan judith judy ruth hannah andrea megan cheryl jacqueline teresa "
    "janice martha gloria grace denise danielle natalie alice marilyn beverly frances tiffany lori jane jean".split()
)
_TITLES = frozenset("dds dmd md do dvm od dc esq cpa phd realtor realtors realty".split())
_OFFICES = frozenset(
    "sheriff mayor council board school senate senator congress judge commissioner governor president clerk treasurer trustee "
    "house state county city town village assembly supervisor coroner constable assessor auditor representative".split()
)
_NO_SURNAMES = _OFFICES | _BETWEEN | set("sale rent lease vote elect reelect candidate republican democrat your our".split())
_AND_SONS = frozenset("son sons daughters brothers bros company co associates partners family friends".split())


_ONE_WORD = re.compile(r"\b(real(?= estate\b)|court(?= house\b)|mobile(?= homes?\b)|(?:city|town|village)(?= hall\b)) ")


def _said(text: str) -> list[str]:
    """The words of a shop's sign, with PARK & HOLLOWAY written out and REAL ESTATE as one (CAMINO REAL is a street)."""
    return _ONE_WORD.sub(r"\1", without_times(text.replace("&", " and "))).split()


def own_names(text: str, people: bool = False) -> list[str]:
    """What a shop or a place at a gate is called, without the words that say what it is: HOLLOWAY of HOLLOWAY BAKERY OPEN
    SUNDAYS, and nothing of VILLAGE CROSSING or CITY PIZZA. ``people``: FLOWERS FOR SHERIFF is a name as well."""
    said = _said(text)
    names, somebody = names_on(" ".join(said)), _SURNAMES if people else ()
    own = {w for w in said if w in somebody or (w in names and _telling(w) and w not in _TRADES)}
    # Beside a name, or a title, an everyday word is a surname.
    padded = ["", "", *said, "", ""]
    for saint, before, w, then, last in zip(padded, padded[1:], said, padded[3:], padded[4:]):
        runs = then in _TITLES or (then == "for" and last in _OFFICES)
        if (
            (before in _FIRST_NAMES and w in _MAY_BE_A_SURNAME and saint not in ("st", "saint"))  # JANE PARK
            or ((before in own or people) and runs and w not in _NO_SURNAMES)  # KESTREL SWEET FOR SHERIFF
            or before in ("pastor", "rev", "reverend")
            or (then == "and" and last in own and w not in _NO_SURNAMES)  # PARK & HOLLOWAY
        ):
            own.add(w)
    own |= {c for a, b, c in zip(said, said[1:], said[2:]) if a in own and b == "and" and c not in _AND_SONS}  # HOLLOWAY & PARK
    return [w for w in said if w in own]


# Towns, gates and buildings are called by these as well: COLLEGE PARK, SOUTH GATE, UNION.
_PLACES = _NAMES_TOO | {d for d in _DIRECTIONS if len(d) > 2} | set(
    "bank beach bell bridge chapel college corner country crossing gate gates golf hurricane lake marina narrows parks rock "
    "sunrise sunset union university".split()
)

# Where they only say what something is. # is a name of its own.
_PLACE, _NO_MORE = _one_of(_PLACES), rf"\b(?! {_one_of(_PLACES)}\b(?! (?:of|for)\b))"
_HEADS = "center centre church chapel school schools college club community house home hospital library market station".split()
_SMALLER = "high middle community country county state city town village church golf public".split()
_KINDS = _one_of(_TRADES - _PLACES | set("elementary primary private public gas fire police visitor".split()))
_WHAT_IT_IS = re.compile(
    # KESTREL PARK, KESTREL HIGH SCHOOL and KESTREL LAKE ESTATES, but not the PARK CITY of HOLLOWAY PARK CITY COUNCIL
    rf"(?<=# )(?:{_one_of(_SMALLER)} {_one_of([*_HEADS, *'park parks pool bank court square university beach'.split()])}"
    rf"|\w+ estates|{_PLACE}){_NO_MORE}"
    rf"|\b{_PLACE} (?:of|at) (?:the |a )?(?=#)|\b(?:north|south|east|west|lake) (?=#)"  # CITY OF KESTREL, LAKE KESTREL
    rf"|\b{_KINDS} {_one_of(_HEADS)}{_NO_MORE}"  # BAPTIST CHURCH, DENTAL CENTER
    rf"|(?:(?<=# )|\bfor )(?:city|county|state|town|village|school) (?={_one_of(_OFFICES)}\b)"
    rf"|\b(?:(?:high|middle) schools?|school (?:board|district|zone|bus|supplies)|open house|(?:house|home) for (?:sale|rent)"
    rf"|welcome home|home sweet home|home (?:improvement|care|inspections?|loans|health|security|repairs?|cooking)"
    rf"|house (?:painting|cleaning)|estate (?:sales?|planning)|credit union|bank owned|corner lot|farmers market|high voltage"
    rf"|(?:business|mobilehome|dog) park|park (?:hours|rules|closes|closed|here|in (?:rear|back))|golf (?:club|course|carts?)"
    rf"|(?:close|keep) (?:the )?gate|gate (?:closed|code)|(?:city|county|town|state) (?:ordinance|law|limits|inspections?)"
    rf"|church (?:office|parking|services?)|our community|adopt a highway|(?:north|south|east|west) (?:entrance|lot|parking)"
    rf"|shopping (?:plaza|center)|sunrise to sunset|(?:at|after|until) sunset){_NO_MORE}"
)


def loose_places(text: str, people: bool = False) -> set[str]:
    """The words of an everyday name on a sign that has one of its own, too: SOUTH and GATE of SOUTH GATE APARTMENTS KESTREL
    PROPERTIES. The PARK of KESTREL PARK only says what it is."""
    own = set(own_names(text, people))
    said = " ".join("#" if w in own else w for w in _said(text))
    return _PLACES & set(_WHAT_IT_IS.sub(" ", said).split())


_HOURS = frozenset("I II III IIII IV V VI VII VIII IX X XI XII".split())


def clock_hours(text: str | None) -> bool:
    """Whether this is only the hours on the face of a clock. On a house it could still be its number."""
    parts = [b for b in (_bare(w) for w in (text or "").split()) if b]
    return bool(parts) and all(b in _HOURS for b in parts)


# --- the map server's coarse filter ---------------------------------------------

_ACCENTED = {"a": "áàâäãåā", "e": "éèêëē", "i": "íìîïī", "o": "óòôöõøō", "u": "úùûüū", "n": "ñ", "c": "ç", "y": "ýÿ", "s": "š", "z": "ž"}


def _loose(word: str) -> str:
    """The word with or without accents and apostrophes, as plain choices: no backslashes or ranges."""
    out = []
    for i, ch in enumerate(word):
        if len(word) > 3 and ((i == 1 and word[0] in "dlo") or (i == len(word) - 1 and ch == "s")):
            out.append("('|’)?")  # O'Farrell, King's
        if ch in _ACCENTED:
            out.append("(" + "|".join((ch, *_ACCENTED[ch], *_ACCENTED[ch].upper())) + ")")
        elif ch.isascii():
            out.append(ch)
        else:  # other alphabets: the server may not know their capitals
            out.append("(" + "|".join(sorted({ch, ch.upper(), ch.lower()})) + ")")
    return "".join(out).replace("(s|š|Š)(s|š|Š)", "(ss|ß)")


def filter_words(names: Iterable[str], streets: bool = False) -> list[str]:
    """The words worth asking the map about: the ones that aren't on signs everywhere."""
    out: list[str] = []
    for name in names:
        telling = telling_words(name)
        if streets or not telling:
            # A street can be called Park, Church or 2nd: keep the name itself, whatever it is.
            for part in split_streets(name):
                body = [t for t in _without_directions(part.split()) if t not in _LITTLE]
                rest = [t for t in body if t not in TYPES] or body
                telling += rest
                if len(rest) > 1:
                    telling.append("".join(rest))  # Meadow Brook is Meadowbrook on some maps
        for w in telling:
            for form in (w, _ORDINALS.get(w), _ORDINAL_WORDS.get(w)):
                if form and form not in out:
                    out.append(form)
    return out


def coarse_filter(names: Iterable[str], streets: bool = False, accents: bool = True) -> str | None:
    """A pattern every matching map name fits (and some that don't). Letters, digits, brackets, bars."""
    found = filter_words(names, streets)
    if not found:
        return None
    return "(^|[^a-z0-9])(" + "|".join(_loose(w) if accents else w for w in found) + ")([^a-z0-9]|$)"
