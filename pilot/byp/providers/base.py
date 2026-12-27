"""Provider-neutral result types and the attacker/scorer interfaces."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol

from ..images import Box
from ..injection import looks_like_instructions
from ..names import clock_hours, ordinary


class Status(str, Enum):
    OK = "ok"
    REFUSED = "refused"  # model declined: counts as unknown, never as safe
    BLOCKED = "blocked"  # provider safety block: unknown, never a pass
    ERROR = "error"  # network / parse failure: unknown, never a pass


CLUE_KINDS = (
    "house_number",
    "street_sign",
    "yard_sign",
    "community_sign",
    "business_name",
    "license_plate",
    "bin_hauler",
    "utility_tag",
    "landmark",
    "boarding_pass",
    "map_or_address_text",
    "qr_code",
    "reflection",
    "skyline",
    "instruction_text",  # writing that tries to give orders to an AI (a prompt injection)
    "road_marking",
    # Scene clues that narrow down the region (Dec 21 red-team): edited, never only warned about.
    "vegetation",  # trees and plants typical of a region: palms, oaks, cacti
    "yard_decor",  # lawn ornaments, statues, flags, decorations
    "tower",  # power-line pylons, radio or water towers
    "house",  # a distinctive house or building style
    "other",
)

# Clue kinds whose names we can look up on OpenStreetMap.
OSM_CHECKABLE = {
    "street_sign",
    "yard_sign",  # a school, team or club name leads to the building it belongs to
    "community_sign",
    "business_name",
    "bin_hauler",
    "landmark",
    "map_or_address_text",
}
# Readable text that a tool-using attacker can search (maps, Street View) to
# find the exact spot. Any of these read from the photo fails the check on its
# own, whatever the guess distance or town score.
HARD_TEXT_CLUES = {"street_sign", "house_number", "map_or_address_text"}
# Plates, pole tags, tickets and codes lead to a person or a spot through a lookup, not a map
# search. The fix takes all of them off, so one still readable in the checked photo fails it.
CODE_CLUES = {"license_plate", "utility_tag", "boarding_pass", "qr_code"}
# Scene clues our pixel edits don't change: always a warning, never "fixed".
WARNING_ONLY = {"skyline", "landmark", "reflection"}


@dataclass(frozen=True)
class Guess:
    lat: float
    lon: float


@dataclass(frozen=True)
class ClueFinding:
    kind: str
    # Text read from the user's own photo. Used for OSM lookups on the
    # server, never returned to the client.
    text: str | None
    box: Box | None


def is_everyday(c: ClueFinding) -> bool:
    """A sign with the same words in any town (STOP, NO PARKING, OPEN), or the hours on a clock: it says nothing
    about the place."""
    if c.kind == "other" and clock_hours(c.text):
        return True
    return kind_of_writing(c.kind, c.text) == "other" and ordinary(c.text)


@dataclass
class AttackResult:
    status: Status
    guesses: list[Guess] = field(default_factory=list)
    clues: list[ClueFinding] = field(default_factory=list)
    detail: str = ""  # provider error code only; never model prose
    cost_usd: float = 0.0
    plan_usd: float = 0.0  # what an answer on a Claude plan would have cost at the API's prices
    web: dict[str, int | bool] = field(default_factory=dict)  # how often it searched and read. Never what


class NotAsked(Exception):
    """Nobody has looked at the picture, and the message says why: there is no attempt to count, and none to pay for."""


class Attacker(Protocol):
    name: str

    async def attack(self, image_jpeg: bytes, *, ocr_texts: list[str]) -> AttackResult: ...


@dataclass(frozen=True)
class Option:
    key: str  # opaque id we send, e.g. "o07"
    label: str  # human-readable name for the model
    lat: float
    lon: float


MAX_EDGE = 0.2  # the most confidence above chance that still counts as "near chance"


@dataclass
class ChoiceScore:
    """Confidence the scorer put on the true option, averaged over shuffles."""

    status: Status
    p_true: float | None = None
    n_options: int = 0
    top1_correct: bool | None = None
    # The same for every option next door to the user, the true one included: naming the suburb or
    # street beside theirs finds them too. Filled in by the pipeline, which knows where they are.
    p_near: float | None = None
    n_near: int = 1
    probs: dict[str, float] = field(default_factory=dict)  # by option key; never leaves the server

    @property
    def chance(self) -> float | None:
        return 1.0 / self.n_options if self.n_options else None

    def near_chance(self, multiple: float) -> bool | None:
        """Whether the scorer did about as well as guessing. None: no usable answer.

        A multiple alone means nothing with few options: twice chance is 100% of two towns. So it
        is also capped at MAX_EDGE above chance.
        """
        if (
            self.status is not Status.OK
            or type(self.p_true) not in (int, float)
            or not 0 <= self.p_true <= 1
            or type(self.n_options) is not int
            or self.n_options < 2
        ):
            return None
        if self.p_near is not None and self.n_near >= self.n_options:
            return None  # every choice is next door, so no answer could have been far off

        def limit(options: int) -> float:
            chance = options / self.n_options
            return min(multiple * chance, chance + MAX_EDGE)

        return self.p_true <= limit(1) and (self.p_near is None or self.p_near <= limit(self.n_near))


@dataclass
class ScoreResult:
    status: Status
    town: ChoiceScore | None = None
    street: ChoiceScore | None = None
    # Yes/no clue checklist: question id -> P(yes)
    checklist: dict[str, float] = field(default_factory=dict)
    detail: str = ""
    cost_usd: float = 0.0


class Scorer(Protocol):
    name: str

    async def score(
        self,
        image_jpeg: bytes,
        *,
        towns: list[Option],
        true_town: str | None,
        streets: list[Option],
        true_street: str | None,
        checklist: dict[str, str],
        ocr_texts: list[str],
    ) -> ScoreResult: ...


_KIND_SYNONYMS = (
    (("tower", "pylon", "transmission", "power_line", "powerline", "lattice"), "tower"),
    (("flamingo", "ornament", "decor", "statue", "gnome", "flag", "inflatable"), "yard_decor"),
    (("architecture", "building_style", "house_style", "distinctive_house"), "house"),
    (("campaign", "yard", "real_estate", "realtor", "election", "banner", "nameplate", "name_plate"), "yard_sign"),
    (("street_sign", "street_name", "road_sign_name"), "street_sign"),
    (("road_marking", "road_paint", "pavement", "painted"), "road_marking"),
    (("house_number", "address_number", "door_number", "curb_number", "mailbox"), "house_number"),
    (("plate",), "license_plate"),
    (("barcode", "bar_code", "qrcode"), "qr_code"),
    (("boarding", "ticket"), "boarding_pass"),
    (("address", "parcel", "package", "shipping", "envelope"), "map_or_address_text"),
    (("hoa", "neighborhood", "neighbourhood", "community", "school", "park", "church"), "community_sign"),
    (("trash", "waste", "recycl", "dumpster"), "bin_hauler"),
    (("business", "store", "shop", "restaurant", "storefront", "logo", "brand", "company"), "business_name"),
    (("utility", "pole_tag", "pole_number", "meter", "transformer"), "utility_tag"),
)

_WORD_SYNONYMS = (
    ({"palm", "palms", "tree", "trees", "oak", "oaks", "cactus", "cacti", "plant", "plants", "vegetation",
      "shrub", "shrubs", "foliage", "maple", "maples", "pine", "pines", "eucalyptus", "vineyard"}, "vegetation"),
    ({"hill", "hills", "hillside", "mountain", "mountains", "ridge", "coast", "coastline", "cliff", "cliffs"},
     "skyline"),
    ({"bin", "bins"}, "bin_hauler"),
    ({"map", "maps", "gps"}, "map_or_address_text"),
    ({"qr"}, "qr_code"),
)


def normalize_kind(kind: str) -> str:
    """Map free-form clue kinds (grounded replies can't use a schema) onto ours."""
    k = "_".join("".join(ch if ch.isalnum() else " " for ch in str(kind).lower()).split())
    if k in CLUE_KINDS:
        return k
    # Whole words only: "street" holds "tree", "bridge" holds "ridge", "maple" holds "map".
    words = set(k.split("_"))
    for needles, target in _WORD_SYNONYMS:
        if words & needles:
            return target
    for needles, target in _KIND_SYNONYMS:
        if any(n in k for n in needles):
            return target
    if "street" in k and "sign" in k:
        return "street_sign"
    return "other"


# Kinds that are about what is written on them.
_WRITTEN = (OSM_CHECKABLE - WARNING_ONLY) | HARD_TEXT_CLUES | {"instruction_text"}


def kind_of_writing(kind: str, text: str | None) -> str:
    """The kind of clue once its words are known. Code, not the model, has the last say.

    Orders aimed at an AI become ``instruction_text``, except that readable location text keeps its
    kind so the hard rule still fires on it. A STOP or ONE WAY sign the model called a street sign
    is only an ``other``.
    """
    if kind not in HARD_TEXT_CLUES and looks_like_instructions(text):
        return "instruction_text"
    return "other" if kind in _WRITTEN and ordinary(text) else kind
