"""The server fix loop: decide, edit, re-attack, until the attacker is far off.

The owner's design (Dec 20): Gemini Decision 2 is the brain and the image
model (Nano Banana) is the hands.

1. Find the clues: a fast model boxes every sign, plate and scene clue, our own
   reader adds the signs and codes that model missed (``own_reader.py``, when
   installed), and a coarse grid covers the parts nobody boxed.
2. Decision 2 says which regions leak and what each should become (blank,
   look-alike swap, remove), and picks one far-away place all decoys follow.
   Signs, plates and codes change whatever it says.
3. The image model edits those regions, all at once, each on its own small crop.
   Only the regions themselves are blended in, scenery first and signs on top
   (``layers.py``); an edit is dropped if the model moved or cropped the photo.
   Old letters that outlast their edit can be covered by our own code (``traces.py``, off).
4. Check the edited photo. Stop when it passes as far off; otherwise go round
   again, at most ``fix_extra_rounds`` more times (the privacy level can change
   the grid, cut-off, edit size and rounds; see LEVELS).

An image edit costs ten times what any other call does, so none is made for nothing. A photo without
any writing that already passes goes back as it came (Normal). A part that was repainted is repainted
once more at most, and harder if the first try barely showed. The scene isn't painted another time where
that can't help: at Normal once what it leaves in gives the town away (``_view_tells``), at Strong after
the second round. What can still be read changes in every round. And one photo can only cost so much
(``fix_max_usd``) and take so long (``fix_max_s``); after that it goes back with the last check's verdict, never
as a pass.

Normal keeps the view. It changes signs, plates, codes, road paint and small things; a hill, a wood, a
house or a landmark that takes up more of the photo (``edit_max_scene``) stays, or it would be another
photo. Once trees, hills or a landmark stay, all the trees, hills and houses do: one palm of three changed
hides nothing. The answer always names what was left in, since it can give the place away, also where the
check found nothing. Changing it is what Strong and Max are for.

Signs are re-lettered in that same edit with names and numbers we made up
(``cast.py``), so the plate, light and typeface stay the photo's own. A reader
then checks what each one says: garbled is fine, anything of the real sign or of
a street near the user is not, and gets one more try before the sign is made
plain. The rules fail any readable sign, including ours, so the verdict comes
from a twin of the photo in which those signs are plain (our own code takes our
text off them, ``bare.py``: nobody but the check looks at the twin). So the check
never sees our text, and the photo handed back differs from the checked twin only
by made-up text that points nowhere, or a plain sign on which the reader found
nothing to read.

A photo can come without a location (``lat`` and ``lon`` both None). It gets the
same edits and the same rounds, only with nothing to look up and no far-away
place to follow (that could be the very region it was taken in), and the last
check says "no_location" instead of a band. One that has had its two results for
the week is fixed the same way, and says "no_checks_left" (see ``Score``).

Hard rules still hold: the final verdict comes from ``rules.py`` on the last
check, so readable location text, GPS in the file, refusals and errors can never
come out as a pass. Nothing here logs or stores the photo, the location, model
text or clue text.
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import combinations
from typing import TypeVar

import numpy as np
from PIL import Image

from ..config import Settings
from ..geo import Band, haversine_m, round_location
from ..images import Box, decode_safely, encode_jpeg
from ..metadata import scan_hidden_data
from ..names import clock_hours, foreign_letters, words
from ..pipeline import CheckOutcome, CheckPipeline, Probes
from ..providers.again import DAILY_LIMIT
from ..providers.base import OSM_CHECKABLE, AttackResult, ClueFinding, Status, is_everyday
from ..providers.base import WARNING_ONLY as WARNING_KINDS
from ..providers.editor import SCENE_SWAPS, Editor, EditResult, Write
from ..providers.fake import fake_fixed
from ..providers.planner import NO_SWAP, US_PLATE, Candidate, Decoy, EditStep, Plan, Planner
from ..providers.reader import FakeReader, Reader, matches
from ..providers.sheet import MAX_CELLS
from ..providers.spotter import Spotter
from ..rules import IN_THE_FILE, NO_ANSWER, OWN_READER_FAILED, view_tells
from .bare import bare
from .cast import NO_PARKING, Cast
from .finders import Finder
from .flow import Fix, FixOutcome, NotFixed
from .layers import Layers, Patch, covered, misaligned, within
from .own_reader import Read, Reading, in_order, read_lines
from .regions import Region, alike, area, is_notice, overlap, share
from .shape import Frame
from .standins import (
    PLATES,
    STREET_ABSENT_RADIUS_M,
    leads_to_somebody,
    lettering_leaks,
    no_more_than,
    only_slips,
    renamed,
    repeats,
    slip_of,
    strange_names,
    unheard_of,
    were_there,
)
from .traces import Old, find

log = logging.getLogger("byp")

# Text clues that get a made-up stand-in, lettered onto the original sign.
STAND_IN_KINDS = {"house_number", "street_sign", "license_plate"}
# Other signs with writing get made-up wording instead of a blank (owner, Dec 21: "no blanks").
DECOY_SIGN_KINDS = {"yard_sign", "community_sign", "business_name", "utility_tag", "bin_hauler", "map_or_address_text"}
# Every sign and plate the clue finder sees is edited, whatever the plan says.
SIGN_KINDS = STAND_IN_KINDS | DECOY_SIGN_KINDS

T = TypeVar("T")


@dataclass(frozen=True)
class Level:
    """How hard the fix works. ``None`` keeps the server's setting."""

    grid: int | None = None
    grid_cutoff: float | None = None
    max_area: float | None = None
    extra_rounds: int | None = None
    scene_rounds: int | None = None  # how many rounds may change the scene. Later ones are for what can be read
    deep: bool = False  # also beat the searching attacker, where the server runs one
    every_clue: bool = False  # edit everything the attacker pointed at, whatever the leak score
    money: float = 1.0  # how many times ``fix_max_usd`` one photo may cost

    def most_view(self, s: Settings) -> float:
        """How much of the photo a part of the view may take up and still be repainted."""
        return 1.0 if self.every_clue else s.edit_max_scene

    def tiles(self, s: Settings) -> int:
        """Grid tiles per side that the planner is shown: none where a part that large stays as it is."""
        n = s.edit_grid if self.grid is None else self.grid
        return n if n and 1 / n**2 <= self.most_view(s) else 0


# Normal is the server's defaults, and keeps the view (``edit_max_scene``). Strong changes it, with scene clues
# the planner is less sure of. Max looks finer, allows bigger edits, takes a round more and must also beat the
# searching attacker before it stops (if this server has one).
LEVELS = {
    "normal": Level(),
    # Strong also changes the scene: everything the clue finder pointed at (regional trees, hills,
    # towers, distinctive houses, yard decorations), and grid parts Decisions is less sure of. It does so twice: of
    # 15 test photos 11 were painted a third time, and none of those passed (Dec 23).
    "strong": Level(grid=4, grid_cutoff=0.4, max_area=0.45, scene_rounds=2, every_clue=True, money=1.5),
    "max": Level(grid=4, grid_cutoff=0.35, max_area=0.6, extra_rounds=3, deep=True, every_clue=True, money=2.0),
}

MAX_CANDIDATES = 24  # close-ups of named clues per plan, besides the grid
# Far-apart look-alike places the planner can steer a photo towards. Region level only: a stand-in
# never names the user's area (every street name is checked absent within 25 miles of them). Each
# has the look of its street signs and plates, its trees and its houses, so all the decoys in one photo agree.
#
# Names are ordinary in their country, and hardly any American area has them: to somebody who knows this code, a stand-in
# also says "no such street near the user". ``scripts/street_names.py`` measures how much that tells. Short ones
# (SHORT_NAME) are needed for second tries on small signs.
DECOYS = (
    Decoy(
        "pnw",
        "a rainy town in the Pacific Northwest of the US",
        47.0, -122.5,
        trees="tall dark green firs and cedars",
        shrubs="ferns and rhododendron bushes",
        houses="wooden siding in a muted grey green, white trim and a dark shingle roof",
    ),
    Decoy(
        "desert_sw",
        "a dry desert town in Arizona or New Mexico in the US",
        33.5, -111.5,
        trees="mesquite and palo verde trees in full green leaf",
        shrubs="low green desert bushes",
        houses="smooth beige plaster walls, white trim and a low grey shingle roof",
    ),
    Decoy(
        "texas",
        "a dry suburb in central Texas in the US",
        30.3, -97.7,
        trees="dark green live oaks and cedar elms",
        shrubs="clipped evergreen hedges",
        houses="tan brick walls, white trim and a grey shingle roof",
    ),
    Decoy(
        "florida",
        "a humid suburb in Florida in the US, with palms",
        27.9, -82.5,
        trees="cabbage palms and broad live oaks",
        shrubs="glossy green hedges and low fan palms",
        houses="pale painted plaster walls, white trim and a light grey shingle roof",
    ),
    Decoy(
        "us_ne",
        "a leafy town in the northeastern US",
        42.5, -72.5,
        trees="maples, oaks and birches",
        shrubs="round green yews and hydrangea bushes",
        houses="white clapboard siding, dark shutters and a grey shingle roof",
    ),
    Decoy(
        "us_se",
        "a humid town in the southeastern US",
        32.5, -84.0,
        trees="tall loblolly pines and broad magnolias",
        shrubs="azalea and holly bushes",
        houses="red brick walls, white trim and a dark shingle roof",
    ),
    Decoy(
        "us_mw",
        "a flat town in the US Midwest",
        41.5, -90.0,
        trees="broad maples, ashes and lindens",
        shrubs="low clipped green bushes",
        houses="pale vinyl siding, white trim and a grey shingle roof",
    ),
    Decoy(
        "spain_med",
        "a town on Spain's Mediterranean coast: dry hills, palms and pines, pale stucco houses",
        38.3, -0.5,
        signs="a flat white plaque with dark blue capital letters and a thin dark blue border",
        names=(
            "Calle Mayor", "Calle Real", "Calle Nueva", "Calle de la Iglesia", "Calle Valencia", "Calle Cervantes",
            "Calle de los Olivos", "Avenida de Andalucía", "Calle del Pino", "Calle Alicante", "Calle Colón",
            "Calle Goya", "Calle Velázquez", "Calle Murillo", "Calle San Juan", "Calle San Antonio",
            "Calle San Miguel", "Calle de la Fuente", "Calle del Carmen", "Calle Ancha", "Calle del Molino",
            "Calle del Pozo", "Calle Miguel Hernández", "Calle Constitución", "Calle Cruz", "Calle San Roque",
            "Calle de la Ermita", "Calle del Castillo", "Calle de la Huerta", "Calle del Rosario", "Calle del Horno",
        ),
        plate="spain",
        plates_look="a white European plate with a blue strip on the left",
        language="Spanish",
        trees="umbrella pines, cypresses and olive trees",
        shrubs="oleander and rosemary bushes",
        houses="pale stucco walls, plain wooden shutters and a low clay tile roof",
    ),
    Decoy(
        "chile_central",
        "a town in central Chile: dry hills, eucalyptus and palms, low houses",
        -33.0, -71.5,
        signs="a dark blue blade with white capital letters",
        names=(
            "Avenida Libertador", "Calle Los Aromos", "Calle Las Acacias", "Avenida Los Pinos", "Calle Prat",
            "Calle Los Maitenes", "Calle Los Olmos", "Calle Freire", "Calle Serrano", "Calle Las Rosas",
            "Avenida Matta", "Calle Carrera", "Calle Arturo Prat", "Calle Esmeralda", "Calle Manuel Rodríguez",
            "Calle Gabriela Mistral", "Calle Caupolicán", "Calle Lautaro", "Calle Los Alerces", "Calle Los Copihues",
            "Calle Los Boldos", "Calle Los Peumos", "Calle Las Camelias", "Calle Las Violetas", "Calle Condell",
            "Calle Chacabuco", "Calle Maipú", "Calle Balmaceda", "Calle Covadonga", "Calle Uno", "Calle Dos",
        ),
        plate="chile",
        plates_look="a white plate with black characters",
        language="Spanish",
        trees="tall eucalyptus and dark green peppertrees",
        shrubs="dense green hedges",
        houses="plain plastered walls in a light colour and a low metal roof",
    ),
    Decoy(
        "australia_south",
        "a suburb in southern Australia: dry hills, eucalyptus, brick houses",
        -34.9, 138.6,
        signs="a white blade with black capital letters and a thin black border",
        names=(
            "WATTLE ST", "WARATAH ST", "BANKSIA ST", "BORONIA ST", "GREVILLEA ST", "HAKEA ST", "KURRAJONG ST",
            "MULGA ST", "MYALL ST", "BRIGALOW ST", "MELALEUCA DR", "CASUARINA DR", "JARRAH CT", "LORIKEET CT",
            "BELLBIRD CT", "MAGPIE CT", "ROSELLA ST", "BROLGA ST", "CURRAWONG ST", "RAILWAY TCE", "MACQUARIE ST",
            "FLINDERS ST", "STURT ST", "HUME ST", "OXLEY ST", "LACHLAN ST", "TORRENS ST", "TASMAN ST", "GIPPS ST",
            "BARKLY ST", "HOTHAM ST", "FITZROY ST",
        ),
        plate="australia",
        plates_look="a white plate with dark blue characters",
        drives="left",
        trees="tall gum trees with grey green leaves",
        shrubs="bottlebrush and green wattle bushes",
        houses="red brick walls and a grey corrugated metal roof",
    ),
    Decoy(
        "za_cape",
        "a suburb near Cape Town in South Africa: mountains, pines and palms, plastered houses",
        -33.95, 18.5,
        signs="a white blade with black capital letters",
        names=(
            "PROTEA STREET", "DISA ROAD", "ERICA ROAD", "ARUM ROAD", "WATSONIA ROAD", "ALOE STREET", "VYGIE STREET",
            "NERINA STREET", "FREESIA STREET", "LELIE STREET", "ROOS STREET", "HEIDE STREET", "KEURBOOM STREET",
            "KAREE STREET", "MILKWOOD ROAD", "YELLOWWOOD ROAD", "SPRINGBOK STREET", "DUIKER STREET", "KUDU STREET",
            "ELAND STREET", "IMPALA STREET", "GEMSBOK STREET", "FLAMINK STREET", "KERK STREET", "SKOOL STREET",
            "STASIE STREET", "KEEROM STREET", "PLEIN STREET", "RIVIER STREET", "BLOEM STREET", "RETIEF STREET",
            "KLOOF ROAD",
        ),
        plate="za",
        plates_look="a white plate with black characters",
        drives="left",
        trees="stone pines and broad green oaks",
        shrubs="dense green hedges",
        houses="white plastered walls and a dark tiled roof",
    ),
    Decoy(
        "canada",
        "a town in eastern Canada",
        45.5, -75.0,
        plate="canada",
        plates_look=US_PLATE.replace("state", "province"),
        trees="sugar maples, spruces and birches",
        shrubs="low green junipers",
        houses="brown brick walls, white trim and a dark shingle roof",
    ),
    Decoy(
        "uk",
        "a town in Britain",
        52.5, -1.5,
        signs="a white plaque with black capital letters and a thin black border, on two low posts",
        names=(
            "VICARAGE ROAD", "RECTORY ROAD", "PRIORY ROAD", "COPPICE ROAD", "ALEXANDRA ROAD", "SANDRINGHAM ROAD",
            "BEACONSFIELD ROAD", "CAVENDISH ROAD", "HARTINGTON ROAD", "LICHFIELD ROAD", "CECIL ROAD", "WATERY LANE",
            "MOOR LANE", "BACK LANE", "POUND LANE", "MILL CLOSE", "CHURCH CLOSE", "MANOR CLOSE", "BROOK CLOSE",
            "ROWAN CLOSE", "HAZEL CLOSE", "LINDEN CLOSE", "HAWTHORN CLOSE", "BRAMBLE CLOSE", "SPINNEY CLOSE",
            "KESTREL CLOSE", "SWALLOW CLOSE", "KEATS CLOSE", "LABURNUM GROVE", "LIME GROVE", "MANOR GARDENS",
        ),
        plate="uk",
        plates_look="a long white plate with black characters",
        drives="left",
        trees="oaks, beeches and sycamores",
        shrubs="clipped green hedges",
        houses="red brick walls, white window frames and a grey slate roof",
    ),
)


def decoys_far_from(lat: float, lon: float, min_km: float) -> list[Decoy]:
    return [d for d in DECOYS if haversine_m(lat, lon, d.lat, d.lon) >= min_km * 1000]


def grid_boxes(n: int) -> list[Box]:
    if n < 2:
        return []
    step = 1.0 / n
    return [Box(c * step, r * step, (c + 1) * step, (r + 1) * step) for r in range(n) for c in range(n)]


def collect_candidates(outcome: CheckOutcome | None, grid: int) -> list[Candidate]:
    return candidates_from(outcome.attack.clues if outcome and outcome.attack else [], grid)


def same_clue(kind_a: str, a: Box, kind_b: str, b: Box) -> bool:
    """Whether two boxes mark one clue. A sign in front of the trees is not part of the trees: each
    gets its own edit (before Dec 21, whichever was listed first swallowed the other)."""
    if alike(a, b):
        return True
    return kind_a == kind_b and kind_a in SIGN_KINDS and max(share(a, b), share(b, a)) > 0.6


def candidates_from(clues: list, grid: int, max_area: float = 1.0) -> list[Candidate]:
    """What the planner looks at: scene clues first, then signs, then the grid.

    Signs come second because they are edited whatever the planner says; the scene is what it
    decides about, and there is only room for so many close-ups. ``max_area``: see ``Level``.
    """
    out: list[Candidate] = []
    for c in clues:
        if c.box is None or area(c.box) <= 0:
            continue
        new = Candidate(c.kind, c.box.clamp(), "attack", area(c.box) > max_area)
        i = next((i for i, old in enumerate(out) if same_clue(new.kind, new.box, old.kind, old.box)), None)
        if i is None:
            out.append(new)
        elif new.kind == out[i].kind and area(new.box) > area(out[i].box):
            out[i] = new  # the box around the whole corner post, not one of its signs
    out.sort(key=lambda c: c.kind in SIGN_KINDS)
    return out[:MAX_CANDIDATES] + [Candidate("other", b, "grid") for b in grid_boxes(grid)]


def with_own(
    clues: list[ClueFinding], read: list[Read] | None, stays: Callable[[ClueFinding], bool] = lambda c: False
) -> list[ClueFinding]:
    """The clues, and those that only our own reader found. ``stays``: whether a clue is left in the photo."""
    bare = lambda text: "".join(words(text or ""))  # noqa: E731

    def listed(r: Read, c: ClueFinding) -> bool:
        if c.box is None or (r.text and not c.text):
            return False
        # A line on a sign that is in the list as a whole is part of that sign. The number on a house isn't part of
        # the house when only one of them changes.
        part = bool(r.text) and not stays(c) and share(r.box, c.box) > 0.6 and bare(r.text) in bare(c.text)
        return part or same_clue(c.kind, c.box, r.kind, r.box)

    new = [r for r in read or [] if not any(listed(r, c) for c in clues)]
    return [*clues, *(ClueFinding(r.kind, r.text, r.box) for r in new)]


# Asks for one of a photo's weekly results: "" if it may be shown, else why not (rules.UNSCORED).
Claim = Callable[[], Awaitable[str]]


class Score:
    """Whether a photo's result may say if the photo fits the place it came with.

    A photo gets two such results a week, so that nobody can try it against one place after another.
    One is claimed the first time a check has a full answer. Any earlier, and a check that failed on our
    side would use it up. Any later, and the rounds the fix takes would already have told whether the
    place fits. Once a claim is refused, the place is left out of everything that follows.
    """

    def __init__(self, check: CheckPipeline, claim: Claim | None) -> None:
        self._check, self._claim = check, claim
        self._asked = False
        self.refused = ""

    async def settle(self, out: CheckOutcome) -> CheckOutcome:
        if self._claim and not self._asked and out.verdict.scored and out.verdict.answered:
            self._asked, self.refused = True, await self._claim()
        return self._check.unscored(out, self.refused) if self.refused else out

    async def last(self, out: CheckOutcome) -> CheckOutcome:
        """The result to hand back. A check without a full answer says nothing about the place, so that
        it can be repeated for free."""
        out = await self.settle(out)
        if self._claim and out.verdict.scored and not out.verdict.answered:
            return self._check.unscored(out, NO_ANSWER)
        return out

    def beside(self, after: CheckOutcome, before: CheckOutcome) -> CheckOutcome | None:
        """The result from before the fix. It is about the same place, so it comes free with a scored one
        after the fix (owner, Dec 21), and never without one."""
        return before if self._claim is None or after.verdict.scored else None


class EditLoop:
    def __init__(
        self,
        *,
        settings: Settings,
        check: CheckPipeline,
        planner: Planner,
        editor: Editor,
        reader: Reader | None = None,
        spotter: Spotter | None = None,
        finders: Sequence[Finder] = (),
        rng: random.Random | None = None,
    ) -> None:
        self._rng = rng or random.SystemRandom()
        # With a spotter the fix skips the slow first attack: it boxes the clues fast, plans,
        # edits everything at once and runs one full check at the end. Without one (tests, the
        # old flow) the first full attack supplies the boxes.
        self.spotter = spotter
        self.settings = settings
        self.check = check
        self.planner = planner
        self.editor = editor
        self.reader = reader or FakeReader()
        self.finders = finders  # our own reader; empty if this server has none

    def _done(self, outcome: CheckOutcome) -> bool:
        """Far off or, for a photo that can't be scored, nothing left that leads anywhere."""
        v = outcome.verdict
        return not v.problems and (v.band is Band.FAR or not v.scored)

    def _steps(
        self,
        plan: list[EditStep],
        candidates: list[Candidate],
        signs: list[ClueFinding],
        every_clue: bool,
        tried: list[Tried],
    ) -> list[EditStep]:
        """Everything to change this round: what the planner chose, and every sign whatever it said."""
        steps = list(plan)
        if every_clue:
            # Strong and Max: a scene can leak as a whole while no single part scores high, so every
            # part the clue finder pointed at changes too (look-alike swap; text only ever blanked).
            # Once: the new trees are still trees, and only the planner can say they still leak.
            for c in candidates:
                if c.source == "attack" and not any(same_clue(c.kind, c.box, e.kind, e.box) for e in (*steps, *tried)):
                    steps.append(EditStep(c.kind, c.box, "blank" if c.kind in NO_SWAP else "swap", 1.0))
        for c in signs:
            if not any(_deals_with(e, c) for e in steps):
                steps.append(EditStep(c.kind, c.box, "blank", 1.0))
        # Road paint is worn off, never re-lettered (a painted word is a regional habit); yard
        # decorations and towers come out (a swapped one still reads as the same regional thing).
        # Trees, hills and houses are repainted: "take off every letter" would leave a hill as it is.
        rules = dict.fromkeys(REMOVE_KINDS, "remove") | dict.fromkeys(SCENE_SWAPS, "swap")
        return [replace(e, action=rules.get(e.kind, e.action)) for e in steps]

    async def _write(self, e: EditStep, cast: Cast, again: bool = False) -> Write:
        """The lettering for one sign: our text, or (first try on other signs) the model's own wording."""
        # NO PARKING THURSDAY is no street's name. It keeps its sign and doesn't become a green blade.
        kind = "community_sign" if e.kind == "street_sign" and (cast.notice(e.box) or cast.no_parking(e.box)) else e.kind
        box = _blade_box(e.box) if kind == "street_sign" else e.box
        cast.own[box] = e.box
        text = await cast.write(kind, e.box, again)
        if kind == "house_number" and not (text[0].isdigit() and cast.only_a_number(e.box)):
            kind = "map_or_address_text"  # asked for other digits only, the model would leave the street on the plate
        look = _look(kind, cast.decoy)
        if text is None:
            return Write(kind, box, "", generic=True, **look)
        return Write(kind, box, text[0], text[1], restyle=kind in STAND_IN_KINDS, **look)

    async def _proofread(
        self,
        rgb: np.ndarray,
        letters: list[Write],
        cast: Cast,
        original: np.ndarray,
        lat: float | None,
        lon: float | None,
        reading: Reading,
        same: Collection[Box] = (),
    ) -> tuple[set[Box] | None, float]:
        """Keep every lettering that doesn't give the real sign away. Misspelled or garbled is fine
        (owner, Dec 21); the real text, any part of it, a code that still scans, or a street or place that
        exists nearby is not. What was read is compared here and dropped. None: one of the readers gave no
        answer, so nobody knows what any of them say. ``same``: the signs that came back as they were."""
        if not letters:
            return set(), 0.0
        # A sign the clue finder boxed but couldn't read is read on the original too, so there is
        # something to compare the new lettering with.
        blind = [w for w in letters if not cast.readings(w.box)]
        cost = 0.0
        for wait in (0.0, READ_AGAIN_S):
            await asyncio.sleep(wait)
            unread = [w for w in blind if not cast.readings(w.box)]
            (status, reads, usd), (_, before, more), lines = await asyncio.gather(
                self.reader.read(rgb, [w.box for w in letters], [(w.text, w.also) for w in letters]),
                self.reader.read(original, [w.box for w in unread], [("", "")] * len(unread)),
                read_lines(self.finders, rgb, reading.seen),  # a second opinion, on a server that has one
            )
            cost += usd + more
            for w, was in zip(unread, before):
                if was is not None:
                    cast.learn(w.kind, w.box, was)
            if status is Status.OK or lines is None:  # ours would break on the same photo again
                break
        if status is not Status.OK or lines is None:
            return None, cost

        # Nor did anybody see a house number or a name that only shows up now, beside our text or among the words the image
        # model chose. The check won't either, because it gets the whole sign in one colour. The original says whether it
        # was there before.
        def ours_say(w: Write) -> str:
            here = [r for r in lines if overlap(r.box, w.box) > 0.3]
            return " ".join(r.text for r in in_order(here, rgb.shape[1], rgb.shape[0]) if r.text)

        odd, looked = {}, {}
        for w, got in zip(letters, reads):
            known = [w.text, w.also, *cast.readings(w.box), *cast.numbers, *cast.streets, *reading.beside(w.box, harmless=True)]
            new = {x for text in (got or "", ours_say(w)) for x in unheard_of(text, known, w.kind in PLATES)}
            if new and w.text != NO_PARKING:
                odd[w] = new
        if odd:
            _, before, more = await self.reader.read(original, [w.box for w in odd], [("", "")] * len(odd))
            cost += more
            looked = {w: was for w, was in zip(odd, before) if was and w.kind != "street_sign"}
            for w, was in looked.items():
                if w.kind in PLATES and not is_notice(was):  # more than its number: all of it gets lettered next time
                    cast.learn(w.kind, w.box, was)
            odd = {
                w: new
                for (w, new), was in zip(odd.items(), before)
                if was is None or were_there(new, " ".join([was, *reading.beside(w.box)]))
            }

        async def stays(w: Write, got: str | None) -> bool:
            if w in odd:
                return False
            second, real = ours_say(w), [*cast.readings(w.box), *([looked[w]] if w in looked else [])]
            if w.text == NO_PARKING:
                # A picture of it can show a piece of the sign above. That has our name by now, and a letter alone bans nothing.
                own, made = words(" ".join([w.text, *real])), words(" ".join([*cast.numbers, *cast.streets]))
                stray = lambda x: x not in own and (len(x) == 1 or any(x in m for m in made))  # noqa: E731
                got, second = (t and " ".join(x for x in words(t) if not stray(x)) for t in (got, second))
            else:  # what our reader made of a ban in front of it (NO PARKI, but not KING) is no name that it had
                real = [t for t in real if len("".join(words(t))) < 5 or not no_more_than(t, NO_PARKING)] or real
            ours = matches(got, w.text, w.also)
            if w.box in same and not (ours or matches(second, w.text, w.also)):
                return False  # the real sign, also if nobody can make it out or its name is one of everyday words
            # We may only have learned what the original said while proofreading this edit.
            if w in blind and cast.no_parking(w.box) and w.text != NO_PARKING:
                return False
            if foreign_letters(got or ""):
                return False  # nothing of ours is in another script: it was there before, or tells the country
            # Our text was picked to be unlike the signs we could read. One that is only read now may
            # say the very same thing.
            new_name = renamed(real, got)  # our own reader may see only the BAKERY of it
            if lettering_leaks(w.kind, got, real, ours and not (w in blind and real), new_name):
                return False
            here = [r for r in lines if overlap(r.box, w.box) > 0.3]
            # A blank, a translation or a different restriction is not a valid replacement.
            # (On a small sign our own reader may get only a part of the two words. That is no other restriction.)
            banned = w.text == NO_PARKING and ours and no_more_than(second, NO_PARKING)
            if w.text == NO_PARKING and not banned:
                return False
            if any(not r.text for r in here) or (
                real and lettering_leaks(w.kind, second, real, banned or matches(second, w.text, w.also), new_name)
            ):
                return False
            if not ours and any(repeats(text, real) for text in (got or "", second) for real in cast.elsewhere(w.box)):
                return False  # the image model put the words of one sign on another
            # Words that aren't our own number, plate or street can be the image model's, also when it was asked for ours.
            wording = w.kind not in STAND_IN_KINDS and not any(c.isdigit() for c in w.text)
            if wording and any(leads_to_somebody(text, w.text, cast.numbers) for text in (got or "", second)):
                return False
            if ours or not (got or "").strip():
                return True
            if w.kind in ("street_sign", "map_or_address_text"):
                # Garbled into something else: it must not be a real street near the user either.
                strange = strange_names(got, w.text, w.also)
                if lat is None:  # nowhere to look a name up, so it has to be ours, misspelled
                    return all(slip_of(n, w.text, w.also) for n in strange)
                gone = [await self.check.osm.street_absent(n, lat, lon, STREET_ABSENT_RADIUS_M) for n in strange]
                if not all(g is True for g in gone):
                    return False
            if wording and w.kind in OSM_CHECKABLE and lat is not None and not only_slips(got, w.text):
                # The model made this name up; it must not be a real place near the user.
                # (A map that gave no answer hasn't said so.)
                found = await self.check.osm.confirm_clue(
                    w.kind, got.strip(), lat, lon, self.settings.town_radius_m, self.settings.block_radius_m
                )
                return found is False
            return True

        keep = await asyncio.gather(*(stays(w, got) for w, got in zip(letters, reads)))
        return {w.box for w, ok in zip(letters, keep) if ok}, cost

    async def _settle(
        self,
        photo: np.ndarray,
        was: np.ndarray,
        letters: list[Write],
        sign_of: dict[Box, EditStep],
        came_back: dict[Box, Patch],
        flat: dict[Box, Patch],
        layers: Layers,
        cast: Cast,
        lat: float | None,
        lon: float | None,
        reading: Reading,
    ) -> tuple[set[Box], set[Box], bool, float]:
        """Proofread the lettering in ``photo``, give what leaked or never came back one more go, and
        make the rest plain (``flat``). Returns the signs that keep our text, those that have to stay as they
        came, and whether the image model got anything right. ``was``: the photo before this round."""
        proofread = lambda rgb, signs: self._proofread(rgb, signs, cast, layers.base, lat, lon, reading, same)  # noqa: E731
        as_sent = lambda signs: {b for b, p in signs.items() if p.as_sent(b) and b not in layers.earlier}  # noqa: E731
        same = as_sent(came_back)
        good, cost = await proofread(photo, [w for w in letters if w.box in came_back])
        answered, good = good is not None, good or set()
        leaked = {w.box for w in letters} - good
        # (A parking ban that is right can stay: nothing of it lies on the others. See ``Layers``.)
        good = _together(good, [w.box for w in letters if w.box in leaked or not cast.no_parking(w.box)])
        retry = [w for w in letters if w.box not in good]
        if not retry:
            return good, set(), bool(good), cost
        # A late reading can turn a street sign into a notice. Replace its entire first patch,
        # including the extra margin the editor used for the street sign's outline.
        again = [replace(await self._write(sign_of[w.box], cast, again=w.box in leaked), box=w.box) for w in retry]
        # Without an answer from a reader there would be none on other lettering either.
        redo = await self._edit_crops(photo, [], again, cast.decoy, one_by_one=True) if answered else CropEdits()
        trial = await asyncio.to_thread(layers.photo, redo.patches)
        same = {b for b in as_sent(redo.patches) if b in same or b not in came_back}
        kept, read_cost = await proofread(trial, [w for w in again if w.box in redo.patches])
        cost += redo.cost_usd + read_cost
        answered, kept = answered and kept is not None, kept or set()
        right = bool(good or kept)  # also if it has to go with the one beside it
        kept = _together(kept, [w.box for w in again if not cast.no_parking(w.box)])
        layers.lettered.update({b: redo.patches[b] for b in kept})
        good |= kept
        # A parking ban that came out blank or wrong would mislead people. The real one stays, and the answer says so.
        real = {w.box for w in again if w.box not in good and (w.text == NO_PARKING or cast.no_parking(w.box))}
        failed = [w for w in letters if w.box not in good | real]
        for w in failed:
            # Still the real text, close to it, or unreadable to judge: last resort, a plain sign.
            # Counted so the owner hears about it.
            layers.lettered[w.box] = flat[w.box]
        if failed and redo.answered and answered:
            empty, plain_cost = await self._plain_signs(was, failed, layers, real)
            right, cost = right or empty, cost + plain_cost
        return good, real, right, cost

    async def _old_words(
        self, photo: np.ndarray, boxes: list[Box], read: list[Region] | None, stay: list[Box]
    ) -> list[Old]:
        """The lines of writing that have to go, as they are in the original. None without a reader of our own."""
        lines = next((f.lines for f in self.finders if hasattr(f, "lines")), None)
        if lines is None or not boxes or not self.settings.edit_traces:
            return []
        try:
            return await asyncio.to_thread(find, photo, boxes, lines, read or [], stay)
        except Exception as exc:  # noqa: BLE001 - it runs other people's code, and only tidies up
            log.warning("own reader failed=%s", type(exc).__name__)
            return []

    async def _clear(self, layers: Layers, old: list[Old], signs: dict[Box, Patch]) -> dict[Box, Patch]:
        """Take off what an edit left of them, for nothing. Returns the new signs, cleared as well."""
        try:
            return await asyncio.to_thread(layers.clear, old, signs) if old else signs
        except Exception as exc:  # noqa: BLE001 - a fix without this is still a fix
            log.warning("traces left=%s", type(exc).__name__)
            return signs

    async def _still_there(
        self, layers: Layers, signs: Collection[Box], also: Mapping[Box, Patch] | None = None
    ) -> set[Box]:
        """The signs on which something can still be read once what they are on has changed: the real words, or
        others that the model made up. Without a reader of our own nobody knows, and that counts as yes."""
        lines = next((f.lines for f in self.finders if hasattr(f, "lines")), None)
        if not signs or lines is None:
            return set(signs)

        def look() -> set[Box]:
            photo = layers.photo(also, signs)
            h, w = photo.shape[:2]
            there = set()
            for b in signs:
                x0, y0, x1, y1 = b.to_pixels(w, h)
                rim = 12 + (y1 - y0) // 4
                x0, y0, x1, y1 = max(0, x0 - rim), max(0, y0 - rim), min(w, x1 + rim), min(h, y1 + rim)
                sign = within(b, Box(x0 / w, y0 / h, x1 / w, y1 / h))
                if any(overlap(r.box, sign) > 0.3 for r in lines(photo[y0:y1, x0:x1])):
                    there.add(b)
            return there

        try:
            return await asyncio.to_thread(look)
        except Exception as exc:  # noqa: BLE001 - it runs other people's code
            log.warning("own reader failed=%s", type(exc).__name__)
            return set(signs)

    async def _plain_signs(
        self, was: np.ndarray, failed: list[Write], layers: Layers, real: set[Box]
    ) -> tuple[bool, float]:
        """The plain sign our own code painted will do for the check, but these are for somebody to look at:
        the image model takes the writing off the real sign. If anything can still be read on it, or it came back as it
        was, it may be the real name, and ours stays. So it does where a sign with our text touches it: ``was`` shows
        the real one.
        (Nothing changes for those that are ``real``.) Returns whether any came out empty."""
        others = [b for b in layers.lettered if b not in real]
        alone = _together({w.box for w in failed}, others)
        blank = await self._edit_crops(
            was, [EditStep(w.kind, w.box, "blank", 1.0) for w in failed if w.box in alone], [], None
        )
        if not blank.patches:
            return False, blank.cost_usd
        boxes, empty = list(blank.patches), set()
        bare_signs = {b: layers.beside(p) for b, p in blank.patches.items()}
        trial = await asyncio.to_thread(layers.photo, bare_signs)
        (status, reads, read_cost), lines = await asyncio.gather(
            self.reader.read(trial, boxes, [("", "")] * len(boxes)), read_lines(self.finders, trial)
        )
        if status is Status.OK and lines is not None:
            left = [r.box for r in lines]
            empty = {
                b
                for b, got in zip(boxes, reads)
                if got is not None and not got.strip() and not any(overlap(r, b) > 0.3 for r in left)
                and not blank.patches[b].as_sent(b)
            }
            layers.lettered.update({b: bare_signs[b] for b in _together(empty, others)})
        return bool(empty), blank.cost_usd + read_cost

    async def _without_our_text(
        self, signs: dict[Write, Patch], size: tuple[int, int], flat: dict[Box, Patch]
    ) -> dict[Box, Patch]:
        """The signs we lettered with our text taken off again, for the check. The ones that our own reader can't
        clear, or all of them if this server has none, are left out: they stay covered by one colour (``flat``).

        Two blades on one post cross. A blade that stays covered gets its colour on the one it crosses, too, or the
        check would read our text there."""
        lines = next((f.lines for f in self.finders if hasattr(f, "lines")), None)
        out: dict[Box, Patch] = {}
        if lines is None:
            return out
        for pixels in {id(p.pixels): p.pixels for p in signs.values()}.values():
            on_it = {p.spot(w.box, size): (w, p) for w, p in signs.items() if p.pixels is pixels}
            try:
                clear, done = await asyncio.to_thread(
                    bare, pixels, {spot: (w.text, w.also) for spot, (w, _) in on_it.items()}, lines
                )
            except Exception as exc:  # noqa: BLE001 - it runs other people's code, and the colour will do
                log.warning("own reader failed=%s", type(exc).__name__)
                continue
            cleared = {w.box: replace(p, pixels=clear) for spot, (w, p) in on_it.items() if spot in done}
            for spot, (w, _) in on_it.items():
                if spot not in done and w.box in flat and any(_boxes_meet(w.box, b) for b in cleared):
                    x0, y0, x1, y1 = spot.to_pixels(clear.shape[1], clear.shape[0])
                    clear[y0:y1, x0:x1] = flat[w.box].pixels[0, 0]
            out |= cleared
        return out

    async def _view_tells(self, seen: np.ndarray, boxes: list[Box], mode: str) -> tuple[bool, float]:
        """Whether the town can still be found with all of ``boxes`` covered, and what asking has cost. Painting them
        can't get such a photo past the check. ``seen``: the photo as the check sees it."""
        if self.settings.view_tells_cutoff <= 0 or not self.check.searchable:
            return False, 0.0

        def copy() -> bytes:
            return encode_jpeg(Image.fromarray(covered(seen, boxes)), self.settings.fix_jpeg_quality)

        token = fake_fixed.set(True)  # only the offline fakes read this
        try:
            said = await self.check.ask_about(await asyncio.to_thread(copy), mode)
        finally:
            fake_fixed.reset(token)
        return view_tells(said, self.settings.view_tells_cutoff), said.cost_usd if said else 0.0

    async def _as_it_came(
        self,
        photo: np.ndarray,
        lat: float | None,
        lon: float | None,
        mode: str,
        probes: Probes,
        looked: Awaitable,
        read: Awaitable,
    ) -> CheckOutcome:
        """The check of the photo with nothing changed, on the exact bytes that go back if nothing needs to be.
        Its clues come from the look every fix starts with, so all it costs is one question to Decisions."""
        data = await asyncio.to_thread(encode_jpeg, Image.fromarray(photo), self.settings.fix_jpeg_quality)
        return await self.check.run(
            data, lat=lat, lon=lon, mode=mode, need_clues=True, probes=probes, looked=looked, read=read
        )

    async def _recheck(
        self,
        data: bytes,
        lat: float | None,
        lon: float | None,
        mode: str,
        deep: bool,
        probes: Probes | None,
        score: Score,
        reading: Reading,
    ) -> CheckOutcome:
        if score.refused:
            lat = lon = None
        token = fake_fixed.set(True)  # only the offline fakes read this
        # A deep check sends a pre-screen pass on to the searching attacker, where the server has one.
        deep = deep and getattr(self.check, "searcher", None) is not None
        try:
            async def ask(looked: Awaitable | None = None) -> CheckOutcome:
                return await self.check.run(
                    data,
                    lat=lat,
                    lon=lon,
                    mode=mode,
                    need_clues=True,
                    deep=deep,
                    probes=probes,
                    looked=looked,
                    read=reading.look(data),
                )

            out = await ask()
            # (Our own reader would fail on the same photo again, so asking Google twice wouldn't help.)
            if _no_answer(out) and out.read is not None and out.timings_ms.get("total", 0) < SLOW_CHECK_MS:
                # A fix that cost a minute shouldn't end in "couldn't check" over one hiccup.
                # Looking is most of what a check costs, so a look that was answered holds.
                first, held = out, None
                if self.check.searchable and first.attack_status is Status.OK:
                    held = asyncio.sleep(0, replace(first.attack, cost_usd=0.0))
                out = await ask(held)
                out.cost_usd += first.cost_usd
            return await score.settle(out)
        finally:
            fake_fixed.reset(token)

    async def run(
        self,
        image_bytes: bytes,
        *,
        lat: float | None,
        lon: float | None,
        mode: str = "photo",
        compare: bool = False,
        level: str = "normal",
        on_event: Callable[[dict], Awaitable[None]] | None = None,
        claim: Claim | None = None,
        give_up: bool = False,
        visit: str = "",
    ) -> FixOutcome:
        """``on_event`` gets progress as it happens: kinds and boxes only, never text or guesses.
        Without ``claim`` every result is shown: for scripts and tests, never for the app.
        ``visit``: photos with the same one get the same made-up names (``cast.py``).
        ``give_up`` is for a caller that goes on to Strong anyway. Once it is clear that a photo can't pass at Normal,
        nothing more is painted, not even its signs: usually it goes back as it came (``stopped`` is ``VIEW_TELLS``)."""
        beside: list[asyncio.Task] = []
        try:
            return await self._run(
                image_bytes,
                lat=lat,
                lon=lon,
                mode=mode,
                compare=compare,
                level=level,
                on_event=on_event,
                score=Score(self.check, claim),
                beside=beside,
                give_up=give_up,
                visit=visit,
            )
        finally:
            for task in beside:
                task.cancel()  # nobody is left to use it, and it costs money (a finished one ignores this)

    async def _run(
        self,
        image_bytes: bytes,
        *,
        lat: float | None,
        lon: float | None,
        mode: str,
        compare: bool,
        level: str,
        on_event: Callable[[dict], Awaitable[None]] | None,
        score: Score,
        beside: list[asyncio.Task],
        give_up: bool,
        visit: str,
    ) -> FixOutcome:
        s = self.settings
        lv = LEVELS.get(level, LEVELS["normal"])
        grid = lv.tiles(s)
        max_area = s.edit_max_area if lv.max_area is None else lv.max_area
        extra_rounds = s.fix_extra_rounds if lv.extra_rounds is None else lv.extra_rounds
        scene_rounds = 1 + extra_rounds if lv.scene_rounds is None else lv.scene_rounds

        async def emit(ev: dict) -> None:
            if on_event is not None:
                try:
                    await on_event(ev)
                except Exception:  # noqa: BLE001 - a dropped connection never stops the fix
                    pass

        t0 = time.perf_counter()
        timings: dict[str, int] = {}
        if lat is not None:
            lat, lon = round_location(lat, lon, s.round_location_m)
        # Shrunk before anything else, so what we look at, change, check and hand back is one photo.
        img = await asyncio.to_thread(
            decode_safely,
            image_bytes,
            max_bytes=s.max_upload_bytes,
            max_pixels=s.max_pixels,
            long_edge=s.export_long_edge,
        )
        hidden = await asyncio.to_thread(scan_hidden_data, image_bytes)
        cast = Cast(self.check.osm, lat, lon, self._rng, visit)
        layers = Layers(np.asarray(img), cast.no_parking)
        photo = twin = layers.base  # what the user gets back, and what the check sees
        cost = 0.0
        stopped = ""
        probes = Probes()  # map and business lookups, shared by every check of this photo
        # Our own reader looks beside the others, so nobody waits for it.
        reading = Reading(self.finders, self.planner)
        own = asyncio.create_task(reading.look(photo))
        beside.append(own)

        before: CheckOutcome | None = None
        first: asyncio.Task | None = None  # the check of the photo with nothing changed yet
        after: CheckOutcome | None = None
        may_stay = s.scenery_last and not lv.every_clue  # trees, hills and houses, in a photo that passes with them
        view: list[ClueFinding] = []  # what is left in because it is the view, from every look so far
        tried: list[Tried] = []  # every part repainted so far, and whether it showed
        real_signs: list[NotFixed] = []  # parking bans that no edit got right. They go back as they came

        def large(c: ClueFinding) -> bool:
            return _is_view(c) and area(c.box) > lv.most_view(s)

        def stays(c: ClueFinding) -> bool:
            if c.box is None or not _is_view(c) or any(alike(c.box, x.box) for x in tried):
                return False  # (what we painted ourselves is no longer the view that came with the photo)
            if large(c) or any(alike(c.box, v.box) for v in view):
                return True
            return c.kind in SCENE_SWAPS and any(large(v) and v.kind in SCENERY for v in view)

        def take_in(found: list[ClueFinding], read: list[Read] | None) -> list[ClueFinding]:
            """The clues of a look, with those of our own reader. What stays is settled here, for good: the next look
            may draw the box around the same hill a little smaller."""
            for c in sorted((c for c in found if c.box), key=lambda c: -area(c.box)):
                if stays(c) and not any(alike(c.box, v.box) for v in view):
                    view.append(c)
            return with_own(found, read, stays)

        t = time.perf_counter()
        if self.spotter is None:
            before = await self.check.run(
                image_bytes, lat=lat, lon=lon, mode=mode, need_clues=True, probes=probes, read=asyncio.shield(own)
            )
            before = await score.settle(before)
            timings["first_check"] = _ms(t)
            cost += before.cost_usd
            after = before
            clues = list(before.attack.clues) if before.attack else []
        else:
            look = asyncio.create_task(self.spotter.spot(photo))
            beside.append(look)

            def check_first() -> asyncio.Task:
                if self.check.searchable:
                    looked = asyncio.create_task(_as_first_step(look))
                    beside.append(looked)
                    work = self._as_it_came(layers.base, lat, lon, mode, probes, looked, asyncio.shield(own))
                else:
                    work = self.check.run(
                        image_bytes,
                        lat=lat,
                        lon=lon,
                        mode=mode,
                        need_clues=False,
                        probes=probes,
                        read=asyncio.shield(own),
                    )
                task = asyncio.create_task(_or_none(work))
                beside.append(task)
                return task

            if compare:
                first = check_first()  # the app also shows how the photo did before the fix
            spotted = await look
            cost += spotted.cost_usd
            timings["spot"] = _ms(t)
            clues = list(spotted.clues)  # what could be read of a bad reply is still worth fixing
            if spotted.status is not Status.OK:
                stopped = "spotter_" + spotted.status.value  # the grid and the final check still run
        read = await own
        clues = take_in(clues, read)
        seen: list[ClueFinding] = []  # every look so far, not only the latest
        # What stays never gets its "fixed", so the app hears of it now and doesn't wait for one.
        listed = [{"kind": c.kind, "box": c.box.as_list()} | ({"stays": True} if stays(c) else {}) for c in clues if c.box]
        await emit({"type": "found", "clues": listed})

        async def fine_as_it_came() -> CheckOutcome | None:
            """The check of the photo with nothing changed, if there is nothing left to change."""
            nonlocal first
            if self.spotter is None or not self.check.searchable:
                return None
            first = first or check_first()
            if (fine := await first) is not None:
                fine = await score.settle(fine)  # going back untouched would tell as much as the result itself
            return fine if fine is not None and self._done(fine) else None

        async def town_shows() -> bool:
            """Whether the check could find the town by the photo as it is now."""
            nonlocal first
            if after is None:
                first = first or check_first()
            last = after or await first
            return last is not None and "searchable_town" in last.verdict.reasons

        if may_stay and after is None and all(_harmless(c) or stays(c) for c in clues):
            after = await fine_as_it_came()  # nothing in it has to change whatever the check says

        # Without a location, the place this looks most like may well be where it was taken.
        decoys = [] if lat is None else decoys_far_from(lat, lon, s.edit_decoy_min_km)
        done: dict[Box, Fix] = {}

        told: set[Box] = set()  # the parts of this round that the app knows have changed

        async def fixed(kind: str, box: Box) -> None:
            if box not in told:
                told.add(box)
                await emit({"type": "fixed", "kind": kind, "box": box.as_list()})

        async def signs_done(letters: list[Write], sign_of: dict[Box, EditStep], good: set[Box]) -> None:
            """The signs are ticked off, and only then is the photo attacked again: people watch this happen."""
            for w in letters:
                kind = sign_of[w.box].kind  # as the clue was called, not as it is lettered
                self._record(done, kind, w.box, "swapped" if w.box in good else "filled")
                await fixed(kind, w.box)
            await emit({"type": "checking"})

        async def check_unchanged() -> CheckOutcome:
            """One full check, with a look of its own, on the exact bytes handed back if nothing was edited (a pass on
            the original never carries over to the re-encoded copy)."""
            nonlocal cost
            await emit({"type": "checking"})
            t = time.perf_counter()
            data = await asyncio.to_thread(encode_jpeg, Image.fromarray(photo), s.fix_jpeg_quality)
            out = await self._recheck(data, lat, lon, mode, lv.deep, probes, score, reading)
            cost += out.cost_usd
            timings["check"] = timings.get("check", 0) + _ms(t)
            return out

        ours: dict[Box, EditStep] = {}  # the signs we lettered, each as the look that found it boxed it
        waiting: list[EditStep] = []  # scenery that changes next, unless the photo passes with it
        too_big: dict[Box, NotFixed] = {}
        most = s.fix_max_usd * lv.money
        rounds = 0
        made_plain = 0  # stand-ins that had to fall back to a plain sign

        # GPS in the file is fixed by re-encoding, which every path below does.
        while rounds <= extra_rounds and (after is None or not self._done(after)):
            # (With scenery left to change, a check without an answer is no reason to stop: it isn't a pass.)
            if after is not None and after.attack_status is not Status.OK and rounds > 0 and not waiting:
                stopped = "attacker_" + after.attack_status.value
                break
            if after is not None and rounds > 0 and _no_answer(after) and not waiting:
                stopped = "check_unanswered"  # nothing more in the photo to change
                break
            if rounds > 0 and 0 < most <= cost + reading.cost_usd:
                stopped = "photo_budget"  # it goes back as it is, with the last check's verdict
                break
            if rounds > 0 and 0 < s.fix_max_s <= time.perf_counter() - t0:
                stopped = "photo_time"  # as above
                break
            rounds += 1
            t = time.perf_counter()
            cast.see([*clues, *(ClueFinding(r.kind, r.text, r.box) for r in read or [])])
            # A STOP sign is no clue. It only changes when the photo moves to a place with another language.
            named = [c for c in clues if not is_everyday(c) and not stays(c)] + [e for e in waiting if not e.unnamed]
            candidates = candidates_from(named, grid, max_area)
            # Signs from this look, and any from an earlier one that no edit has reached yet.
            reached = [*layers.plain, *(b for b, f in done.items() if f.kind not in SCENE_KINDS)]
            missed = [c for c in seen if c not in clues and not any(share(c.box, b) > 0.5 for b in reached)]
            writing = [c for c in (*clues, *missed) if _always_edited(c) and not stays(c)]
            seen += [c for c in clues if c.box is not None and c not in seen]
            scene = any(c.kind not in SIGN_KINDS for c in candidates)
            only_text = rounds > scene_rounds  # only what can still be read is worth another picture
            ask = candidates and (give_up or (scene and rounds > 1)) and not (only_text or lv.every_clue)
            if ask and await town_shows():  # is that because of what this level leaves in?
                may_change = [c.box for c in candidates if not c.too_big] + [c.box for c in writing]
                only_text, asked = await self._view_tells(twin, may_change, mode)
                cost += asked
                if only_text and give_up:
                    stopped = VIEW_TELLS
                    break
            plan = Plan(Status.OK)
            if not only_text and (scene or (candidates and rounds == 1)):
                plan = await self.planner.plan(twin, candidates, decoys, grid_cutoff=lv.grid_cutoff)
            # (Signs change whatever a plan says. After the first round they have their look-alike place, too.)
            cost += plan.cost_usd
            timings["plan"] = timings.get("plan", 0) + _ms(t)
            if plan.status is not Status.OK:
                stopped = "planner_" + plan.status.value
                if plan.status is not Status.ERROR:
                    break  # a safety block ends the fix; a hiccup still leaves the signs to change
            # Where the scene changes whatever the check says, signs and plates come from its new place. Where it may
            # stay, they come from the place it looks like.
            cast.settle((plan.scene if lv.every_clue else None) or plan.decoy, plan.scene)
            # (Everyday signs are in another language there. The hours on a clock are the same in every town.)
            signs = [c for c in writing if not is_everyday(c) or (cast.abroad and not clock_hours(c.text))]

            edits: list[EditStep] = []
            letters: list[Write] = []
            sign_of: dict[Box, EditStep] = {}  # a letter box can be larger than the sign's own
            steps = self._steps(plan.edits, candidates, signs, lv.every_clue and not only_text, tried)
            # What was left alone last round, whether or not this round's look and plan bring it up again.
            left = [] if only_text else waiting
            steps += [x for x in left if not any(same_clue(x.kind, x.box, e.kind, e.box) for e in steps)]
            for e in steps:
                is_sign = e.kind in SIGN_KINDS or (not _is_scene(e) and _has_writing(e, seen))
                last = next((x for x in tried if same_clue(e.kind, e.box, x.kind, x.box)), None)
                hung = _holds(e, ours.values())
                on = next((b for b in layers.plain if share(e.box, b) > 0.5), None)
                if is_sign and on is not None:
                    # It carries our stand-in, and no sign is plainer than the one the check saw. Or it is a parking ban
                    # that no edit got right. Only what the check could read beside our words has to go (DEAD END).
                    swapped = any(f.action == "swapped" and alike(b, on) for b, f in done.items())
                    made = set(words(" ".join([*cast.streets, *cast.numbers])))
                    others = (set(words(c.text)) - made for c in writing if c.text and share(c.box, on) > 0.5)
                    if on in ours and on not in sign_of and swapped and any(others):
                        letters.append(replace(await self._write(ours[on], cast), box=on))
                        sign_of[on] = ours[on]
                elif hung and not any(c.text and share(c.box, e.box) > 0.5 for c in (*clues, *missed)):
                    pass  # a whole post, and nothing on it can be read: the signs are ours
                elif area(e.box) > max_area:
                    if not any(overlap(e.box, b) > 0.6 for b in too_big):
                        too_big[e.box] = NotFixed(e.kind, e.box, "too_big")
                elif is_sign and s.edit_standins and (hung or e.action != "remove" or cast.no_parking(e.box)):
                    w = await self._write(e, cast)
                    if w.box not in sign_of:
                        letters.append(w)
                        sign_of[w.box] = e
                elif last is None or e.kind in NO_SWAP:  # text and codes have to go, however often it takes
                    edits.append(e)
                elif last.times < MAX_TRIES:
                    # Asked for the very same thing again, the model would do the very same again.
                    edits.append(replace(e, firm=last.barely))
            # The picture of a sign from an earlier round shows the real words of a new one that touches it.
            new = list(sign_of.items())
            for b, e in ours.items():
                touches = any(_boxes_meet(b, x) and not _holds(y, [e]) for x, y in new)
                if touches and b not in sign_of and not cast.no_parking(b):
                    letters.append(replace(await self._write(e, cast), box=b))
                    sign_of[b] = e
            waiting = []
            if may_stay and rounds == 1 and extra_rounds:
                waiting = [e for e in edits if _backdrop(e.kind, e.box) and not _has_writing(e, seen)]
                if waiting == edits and not letters:  # nothing else to change first
                    waiting = []
                    if edits and after is None and (after := await fine_as_it_came()):
                        break
                edits = [e for e in edits if e not in waiting]
            if not edits and not letters:
                if after is None and stopped.startswith("spotter_"):
                    # The first look failed, so this doesn't mean that there is nothing. The check has a look of its own.
                    after, stopped = await check_unchanged(), ""
                    read = after.read
                    if after.attack:
                        clues = take_in(after.attack.clues, read)
                    continue
                if not stopped:
                    stopped = VIEW_TELLS if only_text and not lv.every_clue else "nothing_to_edit"
                break

            # Every region at once, each on its own small crop.
            told.clear()
            if rounds > 1:
                await emit({"type": "again"})  # something still showed, so it is back to swapping
            t = time.perf_counter()
            scenery = {e.box: e for e in edits}

            def same(e: EditStep, crops: CropEdits) -> bool:
                return crops.change[e.box] < s.edit_min_scene_change

            def barely(e: EditStep, crops: CropEdits) -> bool:
                return _is_scene(e) and not e.unnamed and same(e, crops)

            async def sweep(fresh: dict[Box, Patch]) -> dict[Box, Patch]:
                """Put the ``fresh`` signs on. Those that went with what they were on are left out, from earlier rounds
                too (never a parking ban), and the others make way for what is new around them."""
                lost = await asyncio.to_thread(layers.all_gone, {**layers.lettered, **fresh})
                lost = [b for b in lost if not cast.no_parking(b)]
                still = await self._still_there(layers, lost, fresh)
                for b in (b for b in lost if b not in still):
                    kind = ours.pop(b).kind
                    self._record(done, kind, b, "filled")
                    if b in sign_of:
                        await fixed(kind, b)
                    for signs in (layers.lettered, layers.plain):
                        signs.pop(b, None)
                fresh = {b: p for b, p in fresh.items() if b in ours}
                return await asyncio.to_thread(
                    layers.make_way, fresh, {b: e.box for b, e in ours.items() if b not in still}
                )

            may_fail = {w.box for w in letters if w.text == NO_PARKING}  # not done before it's read back
            # Meanwhile our own reader looks where the old words are, so that none of them outlasts its edit.
            due = [sign_of[w.box].box for w in letters if w.box not in may_fail]
            due += [e.box for e in edits if e.kind in SIGN_KINDS or _has_writing(e, seen)]
            keep = [c.box for c in (*clues, *seen) if c.box and c.text and (is_everyday(c) or stays(c))]
            keep += [w.box for w in letters if w.box in may_fail] + [x.box for x in real_signs]
            old = asyncio.create_task(self._old_words(layers.base, due, reading.first, keep))
            beside.append(old)

            async def painted(crops: CropEdits, boxes: list[Box]) -> None:
                for b in boxes:
                    if b in sign_of and b not in may_fail:
                        await fixed(sign_of[b].kind, b)
                    elif b in scenery and not same(scenery[b], crops):  # those get another try first
                        await fixed(scenery[b].kind, b)

            main = await self._edit_crops(photo, edits, letters, cast.scene, on_back=painted)
            cost += main.cost_usd
            edits = sorted((e for e in edits if e.box in main.patches), key=lambda e: -area(e.box))
            nothing_came = "editor_" + (main.status.value if main.status is not Status.OK else "misaligned")
            if not main.patches and not (letters and main.answered):
                timings["edit"] = timings.get("edit", 0) + _ms(t)
                stopped = nothing_came
                break

            # A small thing on a larger one may have gone with it (see layers.py). Then its own edit isn't laid.
            layers.start_round(photo)
            codes = {e.box for e in edits if e.kind in NO_SWAP}
            gone = await asyncio.to_thread(layers.put, [main.patches[e.box] for e in edits], codes)
            worded = {e.box for e in edits if e.box in gone and (e.kind in SIGN_KINDS or _has_writing(e, seen))}
            for b in await self._still_there(layers, worded):
                gone.discard(b)
                layers.add(layers.beside(main.patches[b]))
            ours |= {w.box: sign_of[w.box] for w in letters}
            layers.own = {b: e.box for b, e in ours.items()}
            fresh = {w.box: main.patches[w.box] for w in letters if w.box in main.patches}
            came_back = {sign_of[b].box for b in fresh} | {e.box for e in edits}
            fresh = await self._clear(layers, [x for x in await old if came_back.intersection(x.of)], fresh)
            fresh = await sweep(fresh)
            # Scene edits the model barely touched (it is timid with trees, hills and ornaments) get one firmer try of
            # their own, on the picture as it is by now. For an unnamed part, the next check says whether it takes more.
            timid = [e for e in edits if barely(e, main) and e.box not in gone]
            firmer = CropEdits()
            if timid:
                now = await asyncio.to_thread(layers.photo)
                firmer = await self._edit_crops(now, [replace(e, firm=True) for e in timid], [], cast.scene)
                cost += firmer.cost_usd
            for e in edits:
                change = firmer.change.get(e.box, 0.0)
                if change > main.change[e.box]:
                    layers.add(firmer.patches[e.box])
                x = next((x for x in tried if same_clue(e.kind, e.box, x.kind, x.box)), None)
                if x is None:
                    tried.append(x := Tried(e.kind, e.box, unnamed=e.unnamed))
                x.times += 2 if e in timid else 1
                x.barely = e.box not in gone and max(change, main.change[e.box]) < s.edit_min_scene_change
                x.changed |= not x.barely
                if x.changed:  # or it is no fix, however often the model was asked
                    self._record(done, e.kind, e.box, "swapped" if e.action == "swap" and e.box not in gone else "filled")
                    await fixed(e.kind, e.box)
            if firmer.patches:
                fresh = await sweep(fresh)
            letters = [w for w in letters if w.box in ours]
            timings["edit"] = timings.get("edit", 0) + _ms(t)
            was, photo = photo, await asyncio.to_thread(layers.photo)
            flat = {w.box: layers.beside(Patch.flat(photo, w.box, sign_of[w.box].box)) for w in letters}
            layers.plain.update(flat)
            for box, patch in flat.items():
                layers.lettered.setdefault(box, patch)

            async def check_twin(written: dict[Write, Patch]) -> CheckOutcome:
                nonlocal twin
                layers.plain.update(await self._without_our_text(written, twin.shape[:2], flat))
                twin = await asyncio.to_thread(layers.twin)
                data = await asyncio.to_thread(encode_jpeg, Image.fromarray(twin), s.fix_jpeg_quality)
                return await self._recheck(data, lat, lon, mode, lv.deep, probes, score, reading)

            def put_back(real: set[Box]) -> None:
                nonlocal letters
                for b in real:
                    layers.put_back(b)
                    real_signs.append(NotFixed(sign_of[b].kind, sign_of[b].box, "still_found"))
                letters = [w for w in letters if w.box not in real]

            t = time.perf_counter()
            settle = self._settle(photo, was, letters, sign_of, fresh, flat, layers, cast, lat, lon, reading)
            if main.patches:
                # One full check of the twin, while our lettering is proofread and, if need be, redone.
                written = {w: fresh[w.box] for w in letters if w.box in fresh}
                beside.append(checking := asyncio.create_task(check_twin(written)))
                good, real, _, letter_cost = await settle
                await signs_done([w for w in letters if w.box not in real], sign_of, good)
                after = await checking
                put_back(real)
                redone = [w for w in letters if layers.lettered[w.box] is not fresh.get(w.box, flat[w.box])]
                if real or (redone and not self._done(after) and not _no_answer(after)):
                    # That check saw these signs as they no longer are, and it is the photo as it goes back that has to pass.
                    cost += after.cost_usd
                    layers.plain.update({w.box: flat[w.box] for w in redone})
                    after = await check_twin({w: layers.lettered[w.box] for w in redone if w.box in good})
            else:
                # The model turned every sign down once. See first whether there will be anything new to check.
                good, real, right, letter_cost = await settle
                put_back(real)
                if not right:
                    for w in letters:
                        del layers.lettered[w.box], layers.plain[w.box]
                    cost += letter_cost
                    photo, stopped = was, nothing_came
                    break
                await signs_done(letters, sign_of, good)
                after = await check_twin({w: layers.lettered[w.box] for w in letters if w.box in good})
            cost += letter_cost + after.cost_usd
            timings["check"] = timings.get("check", 0) + _ms(t)
            made_plain += len(letters) - len(good)
            photo = await asyncio.to_thread(layers.photo)
            read = after.read
            if after.attack:
                clues = take_in(after.attack.clues, read)
                # What was left for this round may turn out to belong to something that stays.
                waiting = [e for e in waiting if not stays(ClueFinding(e.kind, None, e.box))]

        if after is None and first is None and self.check.searchable:
            first = check_first()  # nothing was edited, so the look we have will do for its check
        as_it_came = await first if first is not None else None
        if as_it_came is not None:
            cost += as_it_came.cost_usd
            if after is None and self.check.searchable and (as_it_came.read is None or not _no_answer(as_it_came)):
                after = as_it_came  # nothing was edited, and these are the very bytes it looked at
            if compare:
                before = self.check.judge(as_it_came, lat, lon, mode, hidden)
        if after is None or (after is before and (self._done(before) or set(before.verdict.problems) <= IN_THE_FILE)):
            after = await check_unchanged()
        after = await score.last(after)
        if compare and before is not None:
            before = score.beside(after, before)

        data = await asyncio.to_thread(encode_jpeg, Image.fromarray(photo), s.fix_jpeg_quality)
        # What is left in, so the app can say so in words. The view always: it can give the place away to somebody
        # else, even if this check didn't get there.
        not_fixed = [*too_big.values(), *real_signs]

        def left_in(c: ClueFinding, reason: str) -> None:
            if not any(alike(c.box, n.box) or (c.kind == n.kind and overlap(c.box, n.box) > 0.6) for n in not_fixed):
                not_fixed.append(NotFixed(c.kind, c.box, reason))

        for c in view:
            left_in(c, "part_of_the_scene")
        for x in tried:
            if not (x.changed or x.unnamed):
                left_in(ClueFinding(x.kind, None, x.box), "still_found")
        if after.verdict.problems and after.attack:
            # What the last attack still pointed at.
            # An edited part the attacker still boxes but can't read (a now-blank sign) is left out.
            scans = {r.box for r in after.read or []}
            for c in with_own(after.attack.clues, after.read, stays):
                blank_now = not c.text and c.box not in scans and any(f.kind != "other" and overlap(c.box, f.box) > 0.6 for f in done.values()) if c.box else False
                if c.box and not blank_now and not is_everyday(c) and not stays(c):
                    left_in(c, "still_found")
        timings["total"] = _ms(t0)
        return FixOutcome(
            photo=data,
            hidden_data=hidden,
            fixes=list(done.values()),
            not_fixed=not_fixed,
            after=after,
            before=before,
            rounds=rounds,
            cost_usd=cost + reading.cost_usd,
            timings_ms=timings,
            stopped=stopped,
            made_plain=made_plain,
        )

    async def _edit_crops(
        self,
        rgb: np.ndarray,
        edits: list[EditStep],
        letters: list[Write],
        decoy: Decoy | None,
        one_by_one: bool = False,
        on_back: Callable[[CropEdits, list[Box]], Awaitable[None]] | None = None,
    ) -> CropEdits:
        """Edit regions in parallel, each on a small crop around it. Regions whose crops overlap
        share a call; at most ``MAX_EDIT_CALLS`` calls. Nothing is pasted here: see ``Layers``.
        ``one_by_one``: no sheet of signs, whatever the setting says. ``on_back`` hears of each crop that came
        back fine, while the others are still being painted."""
        # Lettering gets its own tight crops (enlarged by the editor), never one shared with a big scene
        # edit, where a small sign would be a few pixels high.
        h, w = rgb.shape[:2]
        # Big scene edits (trees, hills, towers, houses) share one call of their own, so neighbouring
        # parts come from the same picture and the model isn't juggling them with small fixes; small
        # objects get another; lettering gets tight crops of its own.
        # (Signs to be made plain are small ones, whatever their size: those that touch have to share a picture.)
        scene = [e.box for e in edits if _is_scene(e) and not (e.kind in SIGN_KINDS and e.action == "blank")]
        small = [e.box for e in edits if e.box not in scene]
        signs = [x.box for x in letters]
        jobs = crop_jobs(w, h, scene, max_calls=1) + crop_jobs(w, h, small, max_calls=2)
        sheet, alone = [], crop_jobs(w, h, signs)
        if self.settings.edit_sheet and not one_by_one and len(alone) > 1:
            # Signs that fit on one picture anyway stay together: a sheet of them can cost half as much again.
            sheet = crop_jobs(w, h, signs, max_calls=MAX_CELLS, apart=True)
        else:
            jobs += alone
        out = CropEdits()
        writing = [e.box for e in edits if e.kind in SIGN_KINDS | NO_SWAP]
        scenery = [e.box for e in edits if e.box not in writing]
        hills = {e.box for e in edits if e.kind == "skyline"}

        def inside(steps: list, boxes: list[Box], frame: Frame) -> list:
            return [replace(x, box=within(x.box, frame.box)) for x in steps if x.box in boxes]

        async def take(frame: Frame, sub: np.ndarray, boxes: list[Box], res: EditResult) -> None:
            out.cost_usd += res.cost_usd
            out.answered = out.answered or not _never_answered(res)
            if res.status is not Status.OK or res.rgb is None:
                out.status = res.status if res.status is not Status.OK else Status.ERROR
                log.warning("edit lost=%s", res.detail or res.status.value)
                return
            at = {b: within(b, frame.box) for b in boxes}
            if misaligned(sub, res.rgb, list(at.values()), self.settings.edit_max_outside_diff):
                log.warning("edit lost=misaligned")
                return
            patch = await asyncio.to_thread(
                Patch.of, frame.inside, boxes, frame.trim(sub), frame.trim(res.rgb), (h, w), scenery, writing
            )
            for b in boxes:
                out.patches[b] = patch.only(b)
                # A wire that is gone goes right across a hill, and the hill can still be the one it was. And a stain
                # that is gone from a wall doesn't make it another wall.
                some, far = patch.share[b], patch.reach[b]
                out.change[b] = some if b in hills or (some < A_STAIN and far < 50) else far
            if on_back is not None:
                await on_back(out, boxes)

        async def one(crop: Box, boxes: list[Box]) -> None:
            frame = Frame.around(crop.to_pixels(w, h), w, h)
            sub = frame.cut(rgb)
            res = await self.editor.edit(sub, inside(edits, boxes, frame), decoy, inside(letters, boxes, frame))
            await take(frame, sub, boxes, res)

        async def all_signs() -> None:
            # The sheet has a shape the model knows, so the parts on it can have any.
            frames = [Frame(*crop.to_pixels(w, h), w, h) for crop, _ in sheet]
            subs = [frame.cut(rgb) for frame in frames]
            parts = [(sub, inside(letters, bs, frame)) for sub, frame, (_, bs) in zip(subs, frames, sheet)]
            for frame, sub, (_, bs), res in zip(frames, subs, sheet, await self.editor.edit_sheet(parts, decoy)):
                await take(frame, sub, bs, res)

        await asyncio.gather(*(one(c, bs) for c, bs in jobs), *([all_signs()] if sheet else []))
        return out

    @staticmethod
    def _record(done: dict[Box, Fix], kind: str, box: Box, action: str) -> None:
        # The same clue edited again in a later round is still one fix.
        same = next((b for b, f in done.items() if f.kind == kind and alike(box, b)), None)
        done[same or box] = Fix(kind, same or box, action)


@dataclass
class CropEdits:
    status: Status = Status.OK  # the last failure, if any crop failed
    patches: dict[Box, Patch] = field(default_factory=dict)  # for every box whose crop came back fine
    change: dict[Box, float] = field(default_factory=dict)  # how much the model changed inside each
    cost_usd: float = 0.0
    answered: bool = False  # the model said something to at least one crop, usable or not


def _never_answered(res: EditResult) -> bool:
    """The service failed, or our own limit did: asking the image model for something else won't help."""
    return res.status is Status.ERROR and (
        res.detail == DAILY_LIMIT or res.detail.startswith("http_") or res.detail.endswith(("Timeout", "Error"))
    )


@dataclass
class Tried:
    """A part of the scene that has been repainted."""

    kind: str
    box: Box
    times: int = 0
    barely: bool = False  # the last try is hard to tell from what was there
    changed: bool = False  # and one of them wasn't
    unnamed: bool = False  # a tile of the grid


VIEW_TELLS = "view_tells"  # why a fix stopped: what this level leaves in gives the town away
MAX_TRIES = 2  # for one part of the scene, over all rounds. A third try only repaints the repainted.
MAX_EDIT_CALLS = 4  # parallel image-model calls per pass
SCENE_AREA = 0.03  # an edit this big (share of the photo) counts as scenery
A_STAIN = 5  # percent of a part of the scene
SCENE_KINDS = {"vegetation", "yard_decor", "tower", "house"} | set(WARNING_KINDS)
REMOVE_KINDS = {"road_marking", "yard_decor", "tower", "instruction_text"}


SLOW_CHECK_MS = 20_000  # a check that took this long isn't asked again
READ_AGAIN_S = 5.0  # a reader that gave no answer is asked once more after this


def _no_answer(outcome: CheckOutcome) -> bool:
    """The check failed only because a service gave no answer, so changing the photo can't help."""
    reasons = outcome.verdict.problems
    return bool(reasons) and all(
        r in ("attacker_error", "clue_finder_error", "scorer_error", "searchable_unanswered", OWN_READER_FAILED)
        or r.startswith(("town_score_", "street_score_"))
        for r in reasons
    )


async def _or_none(work: Awaitable[T]) -> T | None:
    """The first check only saves work and says how the photo did before. If it breaks, the fix goes on."""
    try:
        return await work
    except Exception:  # noqa: BLE001
        return None


async def _as_first_step(look: asyncio.Task) -> AttackResult:
    """The first look, as the check's own first step. Its cost is counted where it was started."""
    seen = await asyncio.shield(look)
    return AttackResult(status=seen.status, clues=list(seen.clues), detail=seen.detail)


def _harmless(c: ClueFinding) -> bool:
    """Nothing that we'd change in a photo that passes the check."""
    if c.text or c.kind in SIGN_KINDS | NO_SWAP:
        return is_everyday(c)
    return c.box is None or _backdrop(c.kind, c.box)


def _always_edited(c: ClueFinding) -> bool:
    """Signs, plates, codes and anything else with writing change whatever the planner thinks."""
    if c.box is None or area(c.box) <= 0 or c.kind in WARNING_KINDS:
        return False
    return c.kind in SIGN_KINDS or c.kind in NO_SWAP or bool(c.text)


def _deals_with(e: EditStep, c: ClueFinding) -> bool:
    """Whether an edit already takes care of a sign: it edits that sign, or the larger one it is part of."""
    if e.kind not in SIGN_KINDS:
        return c.kind not in SIGN_KINDS and alike(e.box, c.box)
    if share(c.box, e.box) <= 0.6:
        return False
    # A street sign in front of a big storefront is not part of the storefront's sign.
    return e.kind == c.kind or area(e.box) <= 8 * area(c.box)


def _holds(e: EditStep, ours: Iterable[EditStep]) -> bool:
    """Whether signs we lettered hang on what this edit is for: a later look may box their whole post. Taken
    for one more sign, the post was painted away and our signs were left in mid-air (seen live, Dec 22)."""
    if e.unnamed or e.kind not in SIGN_KINDS | {"other"}:
        return False
    # A post is about as wide as its signs. The storefront behind it isn't, and has a sign of its own.
    wide = e.box.x1 - e.box.x0
    return any(share(o.box, e.box) > 0.6 and (e.kind == o.kind or wide <= 2 * (o.box.x1 - o.box.x0)) for o in ours)


def _has_writing(e: EditStep, seen: list[ClueFinding]) -> bool:
    """Something with words on it that isn't one of the sign kinds: it gets made-up wording, never a
    bare blank. Codes and tickets have nothing to reword: they are taken off in both pictures."""
    if e.kind in NO_SWAP:
        return False
    unread = e.action == "blank" and area(e.box) < 0.05
    return any((c.text or unread) and c.kind not in WARNING_KINDS and alike(c.box, e.box) for c in seen)


def _blade_box(box: Box) -> Box:
    """A street sign's box grown to take in an arched or decorative top, so the restyled flat blade
    replaces the whole outline (Dec 21 red team: the arched black blade with an emblem named the city
    even after the names changed). The spotter's box is often tight on the lettering."""
    w, h = box.x1 - box.x0, box.y1 - box.y0
    return Box(box.x0 - 0.08 * w, box.y0 - 0.6 * h, box.x1 + 0.08 * w, box.y1 + 0.15 * h).clamp()


def _look(kind: str, decoy: Decoy | None) -> dict:
    """How a stand-in should look in the decoy place, so every changed sign and plate agrees."""
    if decoy is None:
        return {"style": US_PLATE} if kind == "license_plate" else {}
    style = decoy.signs if kind == "street_sign" else decoy.plates_look if kind == "license_plate" else ""
    return {"style": style, "language": decoy.language}


def _is_scene(e: EditStep) -> bool:
    return e.kind in SCENE_KINDS or area(e.box) >= SCENE_AREA


def _backdrop(kind: str, box: Box) -> bool:
    """Trees, hills, a house, or a whole part of the scene that nobody put a name to: what Normal leaves alone in a
    photo that passes with it (owner, Dec 21). An ornament, a tower or a landmark is a clue of its own."""
    return kind in SCENE_SWAPS or (kind == "other" and area(box) >= SCENE_AREA)


# If one of these stays, so do the smaller trees, hills and houses around it. A house doesn't hold on to the hills
# behind it: the sample porch passes once its small ones have changed.
SCENERY = {"vegetation", "skyline", "landmark"}


def _is_view(c: ClueFinding) -> bool:
    """What a photo is a picture of, if it shows enough of it: with another hill or another statue in it, it's another
    photo. Pylons and road paint aren't, and nor is a thing with words on it. (A number on a house or a name on a
    famous building is a clue of its own, and the house stays.)"""
    return c.kind in SCENE_SWAPS or c.kind == "landmark" or (c.kind in ("yard_decor", "other") and not c.text)


CROP_CONTEXT = 0.6  # context around a region, as a share of its size, each side
CROP_MIN_PX = 384


def _crop_for(w: int, h: int, boxes: list[Box], context: float = CROP_CONTEXT, least_px: int = CROP_MIN_PX) -> Box:
    x0, y0 = min(b.x0 for b in boxes), min(b.y0 for b in boxes)
    x1, y1 = max(b.x1 for b in boxes), max(b.y1 for b in boxes)
    mx = max(context * (x1 - x0), least_px / 2 / w)
    my = max(context * (y1 - y0), least_px / 2 / h)
    return Box(max(0.0, x0 - mx), max(0.0, y0 - my), min(1.0, x1 + mx), min(1.0, y1 + my))


def _together(good: set[Box], signs: Collection[Box]) -> set[Box]:
    """``good`` without the ``signs`` that touch one that isn't. Blades on one post do: they come in one picture, and
    what each of them takes from it shows a part of the other. So they are lettered, or made plain, together."""
    bad = [b for b in signs if b not in good]
    return {b for b in good if b not in signs or not any(_boxes_meet(b, x) for x in bad)}


def _boxes_meet(a: Box, b: Box) -> bool:
    return a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1


def crop_jobs(
    w: int, h: int, boxes: list[Box], max_calls: int = MAX_EDIT_CALLS, apart: bool = False
) -> list[tuple[Box, list[Box]]]:
    """Group regions into crops: regions whose crops overlap share one; then merge the closest
    groups until there are at most ``max_calls``. ``apart``: only regions that touch each other share
    one, such as two blades on one post, because a crop of its own costs nothing extra."""
    groups = [[b] for b in boxes]

    def around(group: list[Box]) -> Box:
        return _crop_for(w, h, group, 0.05, 0) if apart else _crop_for(w, h, group)

    crops = [around(g) for g in groups]
    changed = True
    while changed:
        changed = False
        for i, j in combinations(range(len(groups)), 2):
            if _boxes_meet(crops[i], crops[j]):
                groups[i] += groups.pop(j)
                crops[i] = around(groups[i])
                del crops[j]
                changed = True
                break

    # How large a crop each two would share, worked out again only for the group that grew: a street map has a hundred
    # signs, and everybody else waits meanwhile.
    shared = np.full((len(groups), len(groups)), np.inf)

    def compare(i: int, j: int) -> None:
        shared[i, j] = area(_crop_for(w, h, groups[i] + groups[j]))

    left = list(range(len(groups)))
    if len(left) > max_calls:
        for i, j in combinations(left, 2):
            compare(i, j)
    while len(left) > max_calls:
        i, j = divmod(int(shared.argmin()), len(groups))
        groups[i] += groups[j]
        left.remove(j)
        shared[j], shared[:, j] = np.inf, np.inf
        for k in left:
            if k != i:
                compare(min(i, k), max(i, k))
    return [(_crop_for(w, h, groups[i]), groups[i]) for i in left]


def _ms(t: float) -> int:
    return int((time.perf_counter() - t) * 1000)
