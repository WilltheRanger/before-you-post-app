"""The server fix loop: decide, edit, re-attack, until the attacker is far off.

The owner's design (Dec 20): Gemini Decision 2 is the brain and the image
model (Nano Banana) is the hands.

0. Check the photo as sent (Flash attack + Decision 2 score + rules).
   If it already passes as far off, it only loses its metadata.
1. Collect candidate regions: the attacker's clue boxes, our own finders'
   boxes (text, barcodes, plates when installed) and a coarse grid, so scene
   clues the attacker didn't box still get looked at.
2. Decision 2 says which regions leak and what each should become (blank,
   look-alike swap, remove), plus a far-away decoy style for swaps.
3. The image model edits those regions only. We paste back just those
   regions, feathered, onto our copy, so nothing else in the photo changes,
   and drop the result if the model moved or cropped the photo.
4. Check the edited photo again. Stop when it passes as far off; otherwise
   go round again, at most ``fix_extra_rounds`` more times (the privacy
   level can change the grid, cut-off, edit size and rounds; see LEVELS).

Street signs and house numbers get stand-ins in the same edit (owner, Dec 20:
"Why not just change it directly?"): the image model re-letters the original
sign with a name or number we made up, so the plate, light and typeface stay
the photo's own. A reader then checks each lettered box says exactly our text;
anything else is blanked. The rules fail any readable sign, including ours,
so the verdict comes from a twin of the photo in which those boxes are plain
plates: the check never sees our text, and the photo handed back differs from
the checked twin only by made-up text that points nowhere.

Hard rules still hold: the final verdict comes from ``rules.decide`` on the
last re-attack, so readable location text, GPS in the file, refusals and
errors can never come out as a pass. Nothing here logs or stores the photo,
the location, model text or clue text.
"""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass, replace
from typing import Awaitable, Callable

import numpy as np
from PIL import Image, ImageFilter

from ..config import Settings
from ..geo import Band, haversine_m, round_location
from ..images import Box, decode_safely, encode_jpeg
from ..metadata import scan_hidden_data
from ..pipeline import CheckOutcome, CheckPipeline, Probes
from ..providers.base import Status
from ..providers.editor import SCENE_SWAPS, Editor, Write
from ..providers.fake import fake_fixed
from ..providers.planner import NO_SWAP, Candidate, Decoy, EditStep, Planner
from ..providers.base import WARNING_ONLY as WARNING_KINDS
from ..providers.reader import FakeReader, Reader, _norm
from ..providers.spotter import Spotter
from .finders import Finder
from .flow import Fix, FixOutcome, NotFixed, read_export
from .regions import area, overlap
from .standins import STREET_ABSENT_RADIUS_M, fake_crossing, fake_house_number, lettering_leaks, plate_for

# Text clues that get a made-up stand-in, lettered onto the original sign.
STAND_IN_KINDS = {"house_number", "street_sign", "license_plate"}
# Other signs with writing get made-up wording instead of a blank (owner, Dec 21: "no blanks").
DECOY_SIGN_KINDS = {"yard_sign", "community_sign", "business_name", "utility_tag", "bin_hauler", "map_or_address_text"}
# Every sign and plate the clue finder sees is edited, whatever the plan says.
SIGN_KINDS = STAND_IN_KINDS | DECOY_SIGN_KINDS


@dataclass(frozen=True)
class Level:
    """How hard the fix works. ``None`` keeps the server's setting."""

    grid: int | None = None
    grid_cutoff: float | None = None
    max_area: float | None = None
    extra_rounds: int | None = None
    deep: bool = False  # also beat the searching attacker, where the server runs one
    every_clue: bool = False  # edit everything the attacker pointed at, whatever the leak score


# Normal is the server's defaults. Strong also changes scene clues the planner is less sure of.
# Max looks finer, allows bigger edits, takes a round more and must also beat the searching
# attacker before it stops (if this server has one).
LEVELS = {
    "normal": Level(),
    # Strong also changes the scene: everything the clue finder pointed at (regional trees, hills,
    # towers, distinctive houses, yard decorations), and grid parts Decisions is less sure of.
    "strong": Level(grid=4, grid_cutoff=0.4, max_area=0.45, every_clue=True),
    "max": Level(grid=4, grid_cutoff=0.35, max_area=0.6, extra_rounds=3, deep=True, every_clue=True),
}

MAX_CANDIDATES = 24
# Far-apart look-alike places the planner can steer a photo towards. Region level only: a stand-in
# never names the user's area (every street name is checked absent within 25 miles of them). Each
# has the look of its street signs and plates so all the decoys in one photo agree.
_SPANISH = "a flat white plaque with dark blue capital letters and a thin dark blue border"
DECOYS = (
    Decoy("pnw", "a rainy town in the Pacific Northwest of the US", 47.0, -122.5),
    Decoy("desert_sw", "a dry desert town in Arizona or New Mexico in the US", 33.5, -111.5),
    Decoy("texas", "a dry suburb in central Texas in the US", 30.3, -97.7),
    Decoy("florida", "a humid suburb in Florida in the US, with palms", 27.9, -82.5),
    Decoy("us_ne", "a leafy town in the northeastern US", 42.5, -72.5),
    Decoy("us_se", "a humid town in the southeastern US", 32.5, -84.0),
    Decoy("us_mw", "a flat town in the US Midwest", 41.5, -90.0),
    Decoy(
        "spain_med",
        "a town on Spain's Mediterranean coast: dry hills, palms and pines, pale stucco houses",
        38.3, -0.5,
        signs=_SPANISH,
        names=(
            "Calle Mayor", "Calle Real", "Calle Nueva", "Calle del Sol", "Calle de la Iglesia",
            "Avenida del Mar", "Calle Valencia", "Calle Cervantes", "Calle de los Olivos", "Calle San José",
            "Avenida de Andalucía", "Calle del Pino", "Calle Alicante", "Calle Colón",
        ),
        plate="spain",
        plates_look="a white European plate with a blue strip on the left",
        language="Spanish",
    ),
    Decoy(
        "chile_central",
        "a town in central Chile: dry hills, eucalyptus and palms, low houses",
        -33.0, -71.5,
        signs="a dark blue blade with white capital letters",
        names=(
            "Avenida Libertador", "Calle Los Aromos", "Calle Las Acacias", "Avenida Los Pinos", "Calle Prat",
            "Avenida Colón", "Calle Los Olmos", "Calle Freire", "Calle Serrano", "Calle Las Rosas",
            "Avenida Matta", "Calle Carrera",
        ),
        plate="chile",
        plates_look="a white plate with black characters",
        language="Spanish",
    ),
    Decoy(
        "australia_south",
        "a suburb in southern Australia: dry hills, eucalyptus, brick houses",
        -34.9, 138.6,
        signs="a white blade with black capital letters and a thin black border",
        names=(
            "HIGH ST", "CHURCH ST", "KING ST", "GEORGE ST", "VICTORIA ST", "RAILWAY TCE", "PARK RD", "STATION ST",
            "HILL ST", "QUEEN ST", "WILLIAM ST", "ALBERT ST", "MAIN RD", "FIRST AVE",
        ),
        plate="australia",
        plates_look="a white plate with dark blue characters",
    ),
    Decoy(
        "za_cape",
        "a suburb near Cape Town in South Africa: mountains, pines and palms, plastered houses",
        -33.95, 18.5,
        signs="a white blade with black capital letters",
        names=(
            "MAIN ROAD", "CHURCH STREET", "STATION ROAD", "VICTORIA ROAD", "PARK ROAD", "LONG STREET",
            "HOPE STREET", "MILL STREET", "KING STREET", "QUEEN STREET", "HIGH STREET", "OAK AVENUE",
        ),
        plate="za",
        plates_look="a white plate with black characters",
    ),
    Decoy("canada", "a town in eastern Canada", 45.5, -75.0),
    Decoy(
        "uk",
        "a town in Britain",
        52.5, -1.5,
        signs="a white plaque with black capital letters and a thin black border, on two low posts",
        names=(
            "HIGH STREET", "CHURCH ROAD", "STATION ROAD", "VICTORIA ROAD", "PARK ROAD", "MILL LANE",
            "CHURCH LANE", "THE GREEN", "MANOR ROAD", "KINGS ROAD", "SCHOOL LANE", "NEW ROAD",
        ),
        plate="uk",
        plates_look="a long white plate with black characters",
    ),
)


def decoys_far_from(lat: float, lon: float, min_km: float) -> list[Decoy]:
    return [d for d in DECOYS if haversine_m(lat, lon, d.lat, d.lon) >= min_km * 1000]


def grid_boxes(n: int) -> list[Box]:
    if n < 2:
        return []
    step = 1.0 / n
    return [Box(c * step, r * step, (c + 1) * step, (r + 1) * step) for r in range(n) for c in range(n)]


def collect_candidates(outcome: CheckOutcome | None, found: list, grid: int) -> list[Candidate]:
    return candidates_from(outcome.attack.clues if outcome and outcome.attack else [], found, grid)


def candidates_from(clues: list, found: list, grid: int) -> list[Candidate]:
    out: list[Candidate] = []

    def add(kind: str, box: Box | None, source: str) -> None:
        if box is None or area(box) <= 0:
            return
        if any(overlap(box, c.box) > 0.6 and c.source != "grid" for c in out):
            return
        out.append(Candidate(kind, box.clamp(), source))

    for c in clues:
        add(c.kind, c.box, "attack")
    for r in found:
        add(r.kind, r.box, "finder")
    named = out[: MAX_CANDIDATES - grid * grid] if grid >= 2 else out[:MAX_CANDIDATES]
    return named + [Candidate("other", b, "grid") for b in grid_boxes(grid)]


def edit_mask(h: int, w: int, box: Box, pad: float = 0.06, feather_px: int = 6) -> np.ndarray:
    """0..1 weights: the box plus a small margin, with a soft edge so no seam shows."""
    x0, y0, x1, y1 = box.to_pixels(w, h)
    m = max(3, round(pad * max(x1 - x0, y1 - y0)))
    hard = Image.new("L", (w, h), 0)
    hard.paste(255, (max(0, x0 - m), max(0, y0 - m), min(w, x1 + m), min(h, y1 + m)))
    soft = hard.filter(ImageFilter.GaussianBlur(feather_px)) if feather_px else hard
    # The box itself is always fully edited; only the margin fades.
    core = np.zeros((h, w), np.float32)
    core[y0:y1, x0:x1] = 255.0
    return np.maximum(np.asarray(soft, np.float32), core) / 255.0


def _grain(lum: np.ndarray, where: np.ndarray) -> float:
    """Noise level, robust to edges: the spread of fine detail by its median, not its mean."""
    if where.sum() < 16:
        return 0.0
    blur = np.asarray(Image.fromarray(np.clip(lum, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2)), np.float32)
    return float(1.4826 * np.median(np.abs(lum - blur)[where]))


def match_look(base: np.ndarray, edited: np.ndarray, box: Box, seed: int = 0) -> np.ndarray:
    """Nudge the edited box towards the photo's own look before it is pasted back.

    The image model tends to hand back a slightly different exposure and a smoother, cleaner
    texture than a phone photo, which shows as a darker or "painted" patch. So: shift the box's
    colour by however much the model shifted the untouched ring around it, and add back grain
    where the model's version is smoother than the photo around it. Works on a window around
    the box, so big photos stay quick.
    """
    h, w = base.shape[:2]
    x0, y0, x1, y1 = box.to_pixels(w, h)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return edited
    m = round(0.3 * max(x1 - x0, y1 - y0)) + 8
    wx0, wy0, wx1, wy1 = max(0, x0 - m), max(0, y0 - m), min(w, x1 + m), min(h, y1 + m)
    ww, wh = wx1 - wx0, wy1 - wy0
    local = Box((box.x0 * w - wx0) / ww, (box.y0 * h - wy0) / wh, (box.x1 * w - wx0) / ww, (box.y1 * h - wy0) / wh)
    b_win = base[wy0:wy1, wx0:wx1]
    e_win = edited[wy0:wy1, wx0:wx1].astype(np.float32)
    near = edit_mask(wh, ww, local, pad=0.06, feather_px=0) > 0
    ring = (edit_mask(wh, ww, local, pad=0.25, feather_px=0) > 0) & ~near
    if ring.sum() < 32:
        return edited
    region = edit_mask(wh, ww, local)[..., None]
    shift = np.clip(b_win[ring].astype(np.float32).mean(0) - e_win[ring].mean(0), -25, 25)
    e_win = e_win + shift * region
    lx0, ly0, lx1, ly1 = x0 - wx0, y0 - wy0, x1 - wx0, y1 - wy0
    core = np.zeros((wh, ww), bool)
    core[ly0:ly1, lx0:lx1] = True
    # The photo's own grain in this spot (box and ring, before the edit) against the edit's.
    want = _grain(b_win.astype(np.float32).mean(axis=2), ring | core)
    have = _grain(np.clip(e_win, 0, 255).mean(axis=2), core)
    if want > have * 1.5:  # only where the edit is clearly smoother than the photo
        sigma = min(float(np.sqrt(want**2 - have**2)), 4.0)
        grain = np.random.default_rng(seed).normal(0.0, sigma, (wh, ww)).astype(np.float32)
        e_win = e_win + (grain * region[..., 0])[..., None]
    out = edited.copy()
    out[wy0:wy1, wx0:wx1] = np.clip(np.rint(e_win), 0, 255).astype(np.uint8)
    return out


def composite(base: np.ndarray, edited: np.ndarray, boxes: list[Box], match: bool = True) -> np.ndarray:
    """Take the edited pixels inside the planned boxes only, matched to the photo's look."""
    h, w = base.shape[:2]
    if not boxes:
        return base
    if match:
        # Boxes that touch are matched as one, so neighbouring parts of one edit get one colour
        # shift instead of a patchwork of slightly different ones.
        for i, b in enumerate(_union_groups(boxes)):
            edited = match_look(base, edited, b, seed=i)
    weight = np.zeros((h, w), np.float32)
    for b in boxes:
        x0, y0, x1, y1 = b.to_pixels(w, h)
        # Bigger parts fade in over a wider margin, so a repainted sky or hillside has no hard edge.
        feather = int(min(40, max(6, 0.04 * max(x1 - x0, y1 - y0))))
        weight = np.maximum(weight, edit_mask(h, w, b, feather_px=feather))
    out = base.astype(np.float32) * (1 - weight[..., None]) + edited.astype(np.float32) * weight[..., None]
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def _union_groups(boxes: list[Box], gap: float = 0.02) -> list[Box]:
    groups: list[Box] = []
    for b in boxes:
        cur = b
        merged = True
        while merged:
            merged = False
            for g in groups:
                if cur.x0 - gap < g.x1 and g.x0 - gap < cur.x1 and cur.y0 - gap < g.y1 and g.y0 - gap < cur.y1:
                    groups.remove(g)
                    cur = Box(min(cur.x0, g.x0), min(cur.y0, g.y0), max(cur.x1, g.x1), max(cur.y1, g.y1))
                    merged = True
                    break
        groups.append(cur)
    return groups


def plain_plate(rgb: np.ndarray, box: Box) -> np.ndarray:
    """The box painted the plate's own colour: a sign with its lettering gone, for the checked twin."""
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = box.to_pixels(w, h)
    if x1 <= x0 or y1 <= y0:
        return rgb
    out = rgb.copy()
    out[y0:y1, x0:x1] = np.median(rgb[y0:y1, x0:x1].reshape(-1, 3), axis=0).astype(np.uint8)
    return out


def misaligned(base: np.ndarray, edited: np.ndarray, boxes: list[Box], max_mean_diff: float) -> bool:
    """True if the model changed the photo outside the boxes (moved, cropped, recoloured)."""
    if edited.shape != base.shape or edited.dtype != np.uint8 or base.dtype != np.uint8:
        return True  # a different size or an unreadable image is never pasted back
    h, w = base.shape[:2]
    outside = np.ones((h, w), bool)
    for b in boxes:
        outside &= edit_mask(h, w, b, pad=0.25, feather_px=0) == 0
    if outside.sum() < 0.05 * h * w:
        return False  # almost all of it was meant to change
    small = slice(None, None, 4)
    diff = np.abs(base[small, small].astype(np.int16) - edited[small, small].astype(np.int16)).mean(axis=2)
    return float(diff[outside[small, small]].mean()) > max_mean_diff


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
        finders: list[Finder] | None = None,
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
        self.finders = finders or []

    def _find(self, rgb: np.ndarray) -> list:
        return [r for f in self.finders for r in f.find(rgb)]

    def _done(self, outcome: CheckOutcome) -> bool:
        return outcome.verdict.passed and outcome.verdict.band is Band.FAR

    async def _stand_in(
        self,
        kind: str,
        box: Box,
        clues: list,
        lat: float,
        lon: float,
        short: bool = False,
        decoy: Decoy | None = None,
    ) -> tuple[str, str] | None:
        """A made-up number or street name (and a second one for a cross street) for this box, or None.

        Never points to a real place: a random number that isn't the real one, and street names the
        map says don't exist within 25 miles (if the map can't say, the sign stays plain). What the
        attacker read is used only to copy its shape (digit count, capitals, how many signs), never
        sent anywhere.
        """
        real = next((c.text or "" for c in clues if c.box and c.kind == kind and overlap(c.box, box) > 0.3), "")
        if kind == "house_number":
            return fake_house_number(real, self._rng), ""
        if kind == "license_plate":
            return plate_for(decoy.plate if decoy else "us", real, self._rng), ""
        # Two names in case the box holds a cross street too (corner posts usually do): a pair that
        # plausibly crosses in many towns, both absent near the user.
        pair = await fake_crossing(
            self.check.osm, lat, lon, self._rng, short=short, profile=decoy.names if decoy else ()
        )
        if not pair:
            return None  # the map can't vouch for any: leave them plain
        name, also = pair
        # Street signs are mostly in capitals; follow the original only if it was read in mixed case.
        letters = [c for c in real if c.isalpha()]
        if not (letters and any(c.islower() for c in letters)):
            name, also = name.upper(), also.upper()
        return name, also

    @staticmethod
    def _has_writing(e: EditStep, seen: list) -> bool:
        """A sign or notice (not scenery): it gets made-up wording, never a bare blank."""
        if e.kind in DECOY_SIGN_KINDS:
            return True
        for c in seen:
            if not c.box or c.kind in WARNING_KINDS or overlap(c.box, e.box) <= 0.3:
                continue
            if c.text or (e.action == "blank" and area(c.box) < 0.05):
                return True
        return False

    async def _proofread(self, rgb: np.ndarray, letters: list[Write], seen: list, lat: float, lon: float):
        """Keep every lettering that doesn't give the real sign away. Misspelled or garbled is fine
        (owner, Dec 21); the real text, something close to it, or a street name that exists nearby
        is not. What was read is compared here and dropped."""
        if not letters:
            return set(), 0.0
        status, reads, cost = await self.reader.read(rgb, [w.box for w in letters], [(w.text, w.also) for w in letters])
        good: set[Box] = set()
        if status is not Status.OK:
            return good, cost
        for w, got in zip(letters, reads):
            real = " ".join(c.text for c in seen if c.box and c.text and overlap(c.box, w.box) > 0.3)
            if lettering_leaks(w.kind, got, real):
                continue
            if w.kind == "street_sign" and got and got.strip():
                ours = {_norm(w.text), _norm(w.also), _norm(w.text + w.also), _norm(w.also + w.text)}
                if _norm(got) not in ours:
                    # Garbled into something else: it must not be a real street near the user either.
                    absent = await self.check.osm.street_absent(got.strip()[:60], lat, lon, STREET_ABSENT_RADIUS_M)
                    if absent is not True:
                        continue
            good.add(w.box)
        return good, cost

    async def _recheck(
        self, data: bytes, lat: float, lon: float, mode: str, deep: bool, probes: Probes | None = None
    ) -> CheckOutcome:
        token = fake_fixed.set(True)  # only the offline fakes read this
        # A deep check sends a pre-screen pass on to the searching attacker, where the server has one.
        deep = deep and getattr(self.check, "searcher", None) is not None
        try:
            # Text the phone-side finders read off the exact bytes checked goes in as quoted evidence.
            visible = await asyncio.to_thread(read_export, data, self.settings, self.finders) if self.finders else []
            return await self.check.run(
                data,
                lat=lat,
                lon=lon,
                mode=mode,
                need_clues=True,
                deep=deep,
                ocr_texts=[r.text for r in visible if r.text],
                probes=probes,
            )
        finally:
            fake_fixed.reset(token)

    async def run(
        self,
        image_bytes: bytes,
        *,
        lat: float,
        lon: float,
        mode: str = "photo",
        compare: bool = False,
        level: str = "normal",
        on_event: Callable[[dict], Awaitable[None]] | None = None,
    ) -> FixOutcome:
        """``on_event`` gets progress as it happens: kinds and boxes only, never text or guesses."""
        s = self.settings
        lv = LEVELS.get(level, LEVELS["normal"])
        grid = s.edit_grid if lv.grid is None else lv.grid
        max_area = s.edit_max_area if lv.max_area is None else lv.max_area
        extra_rounds = s.fix_extra_rounds if lv.extra_rounds is None else lv.extra_rounds

        async def emit(ev: dict) -> None:
            if on_event is not None:
                try:
                    await on_event(ev)
                except Exception:  # noqa: BLE001 - a dropped connection never stops the fix
                    pass

        t0 = time.perf_counter()
        timings: dict[str, int] = {}
        lat, lon = round_location(lat, lon, s.round_location_m)
        img = await asyncio.to_thread(
            decode_safely, image_bytes, max_bytes=s.max_upload_bytes, max_pixels=s.max_pixels
        )
        hidden = scan_hidden_data(image_bytes)
        photo = np.asarray(img)  # what the user gets back
        shown = photo  # its twin the attacker checks: stand-in text boxes are plain
        cost = 0.0
        stopped = ""
        probes = Probes()  # map and business lookups, shared by every check of this photo

        before: CheckOutcome | None = None
        before_task: asyncio.Task | None = None
        after: CheckOutcome | None = None
        t = time.perf_counter()
        if self.spotter is None:
            before = await self.check.run(image_bytes, lat=lat, lon=lon, mode=mode, need_clues=True, probes=probes)
            timings["first_check"] = _ms(t)
            cost += before.cost_usd
            after = before
            clues = list(before.attack.clues) if before.attack else []
        else:
            if compare:
                # Only for the app's "before" result; nothing waits on it.
                before_task = asyncio.create_task(
                    self.check.run(image_bytes, lat=lat, lon=lon, mode=mode, need_clues=False, probes=probes)
                )
            spotted = await self.spotter.spot(photo)
            cost += spotted.cost_usd
            timings["spot"] = _ms(t)
            clues = spotted.clues if spotted.status is Status.OK else []
            if spotted.status is not Status.OK:
                stopped = "spotter_" + spotted.status.value  # the grid and the final check still run
        seen = list(clues)  # what was read off signs: only to copy a stand-in's shape
        await emit({"type": "found", "clues": [{"kind": c.kind, "box": c.box.as_list()} for c in clues if c.box]})

        decoys = decoys_far_from(lat, lon, s.edit_decoy_min_km)
        done: dict[Box, Fix] = {}
        too_big: dict[Box, NotFixed] = {}
        lettered: list[Box] = []
        rewiped: set[Box] = set()
        rounds = 0
        made_plain = 0  # stand-ins that had to fall back to a plain sign

        # GPS in the file is fixed by re-encoding, which every path below does.
        while (after is None or not self._done(after)) and rounds <= extra_rounds:
            if after is not None and after.attack_status is not Status.OK and rounds > 0:
                stopped = "attacker_" + after.attack_status.value
                break
            rounds += 1
            t = time.perf_counter()
            found = await asyncio.to_thread(self._find, shown) if self.finders else []
            candidates = candidates_from(clues, found, grid)
            plan = await self.planner.plan(shown, candidates, decoys, grid_cutoff=lv.grid_cutoff)
            cost += plan.cost_usd
            timings["plan"] = timings.get("plan", 0) + _ms(t)
            if plan.status is not Status.OK:
                stopped = "planner_" + plan.status.value
                break
            planned = list(plan.edits)
            if lv.every_clue:
                # Max: a scene can leak as a whole while no single part scores high, so every part
                # the attacker pointed at changes too (look-alike swap; text only ever blanked).
                for c in candidates:
                    if c.source == "attack" and not any(overlap(c.box, e.box) > 0.6 for e in planned):
                        planned.append(EditStep(c.kind, c.box, "blank" if c.kind in NO_SWAP else "swap", 1.0))
            for c in seen:
                # Every sign and plate the clue finder saw gets a decoy, even when the plan skipped it.
                if c.box and (c.kind in SIGN_KINDS or c.text) and c.kind not in WARNING_KINDS:
                    if not any(overlap(c.box, e.box) > 0.5 for e in planned):
                        planned.append(EditStep(c.kind, c.box, "blank", 1.0))
            # Road paint is worn off, never re-lettered (a painted word is a regional habit); yard
            # decorations and towers come out (a swapped one still reads as the same regional thing).
            planned = [EditStep(e.kind, e.box, "remove", e.leak) if e.kind in REMOVE_KINDS else e for e in planned]
            edits, letters, rewipe = [], [], []
            for e in planned:
                hit = next((b for b in lettered if overlap(e.box, b) > 0.3), None)
                if hit is not None:
                    # Carries our stand-in already. If the check still flags it, the twin's sign
                    # wasn't plain enough: wipe the twin again (once), never the photo handed back.
                    if hit not in rewiped and not any(r.box == hit for r in rewipe):
                        rewipe.append(EditStep(e.kind, hit, "blank", 1.0))
                    continue
                if area(e.box) > max_area:
                    if not any(overlap(e.box, b) > 0.6 for b in too_big):
                        too_big[e.box] = NotFixed(e.kind, e.box, "too_big")
                    continue
                pick = None
                if s.edit_standins and e.kind in STAND_IN_KINDS and e.action != "remove":
                    pick = await self._stand_in(e.kind, e.box, seen, lat, lon, decoy=plan.decoy)
                if pick:
                    box = _blade_box(e.box) if e.kind == "street_sign" else e.box
                    letters.append(Write(e.kind, box, pick[0], pick[1], restyle=True, **_look(e.kind, plan.decoy)))
                elif s.edit_standins and e.action != "remove" and e.kind not in STAND_IN_KINDS and self._has_writing(e, seen):
                    # (A street sign the map can't vouch a made-up name for stays plain.)
                    letters.append(Write(e.kind, e.box, "", generic=True, **_look(e.kind, plan.decoy)))
                else:
                    edits.append(e)
            if not edits and not letters and not rewipe:
                if not stopped:
                    stopped = "nothing_to_edit"
                break

            # Every region at once, each on its own small crop: the scene edits and stand-ins on
            # the photo, plain copies of the lettered signs for the twin, and any re-wipes.
            t = time.perf_counter()
            blanks = [EditStep(w.kind, w.box, "blank", 1.0) for w in letters]
            main, plain, wiped = await asyncio.gather(
                self._edit_crops(photo, edits, letters, plan.decoy),
                self._edit_crops(photo, blanks, [], None),
                self._edit_crops(shown, rewipe, [], None),
            )
            cost += main.cost_usd + plain.cost_usd + wiped.cost_usd
            # Scene edits the model barely touched (it is timid with trees, hills and ornaments) get
            # one firmer try of their own.
            timid = [
                e
                for e in edits
                if e.box in main.boxes
                and _is_scene(e)
                # With a look-alike decoy, trees and hills that already fit it may rightly stay.
                and (e.action == "remove" or plan.decoy is None or e.kind not in SCENE_SWAPS)
                and changed(photo, main.rgb, e.box) < s.edit_min_scene_change
            ]
            if timid:
                again = await self._edit_crops(photo, [replace(e, firm=True) for e in timid], [], plan.decoy)
                cost += again.cost_usd
                for e in timid:
                    if e.box in again.boxes and changed(photo, again.rgb, e.box) > changed(photo, main.rgb, e.box):
                        main.rgb = _paste_box(main.rgb, again.rgb, e.box)
            timings["edit"] = timings.get("edit", 0) + _ms(t)
            if not main.boxes and not plain.boxes and not wiped.boxes:
                bad = next((r.status for r in (main, plain, wiped) if r.status is not Status.OK), None)
                stopped = "editor_" + (bad.value if bad else "misaligned")
                break

            edits = [e for e in edits if e.box in main.boxes]
            edit_boxes = [e.box for e in edits]
            lettered_ok = [w for w in letters if w.box in main.boxes]
            new_photo = await asyncio.to_thread(composite, photo, main.rgb, edit_boxes + [w.box for w in lettered_ok])
            shown = await asyncio.to_thread(composite, shown, main.rgb, edit_boxes) if edit_boxes else shown
            if wiped.boxes:
                shown = await asyncio.to_thread(composite, shown, wiped.rgb, wiped.boxes)
                rewiped.update(wiped.boxes)
            for w in letters:
                if w.box in plain.boxes:
                    shown = await asyncio.to_thread(composite, shown, plain.rgb, [w.box])
                else:
                    shown = _paste_box(shown, plain_plate(new_photo, w.box), w.box)
                lettered.append(w.box)
            for e in edits:
                self._record(done, e.kind, e.box, "swapped" if e.action == "swap" else "filled")
                await emit({"type": "fixed", "kind": e.kind, "box": e.box.as_list()})

            # One full check of the twin, and proofreading of our lettering at the same time.
            await emit({"type": "checking"})
            t = time.perf_counter()
            data = await asyncio.to_thread(encode_jpeg, Image.fromarray(shown), s.fix_jpeg_quality)
            (good, read_cost), after = await asyncio.gather(
                self._proofread(new_photo, lettered_ok, seen, lat, lon),
                self._recheck(data, lat, lon, mode, lv.deep, probes),
            )
            cost += read_cost + after.cost_usd
            timings["check"] = timings.get("check", 0) + _ms(t)
            retry = [w for w in letters if w.box not in good]
            if retry:
                # One more go on the ones that leaked or didn't letter: fresh, shorter stand-ins.
                t = time.perf_counter()
                again = []
                for w in retry:
                    if w.generic:
                        again.append(w)
                        continue
                    pick = await self._stand_in(w.kind, w.box, seen, lat, lon, short=True, decoy=plan.decoy)
                    if pick:
                        again.append(replace(w, text=pick[0], also=pick[1]))
                redo = await self._edit_crops(new_photo, [], again, None)
                cost += redo.cost_usd
                redone = [w for w in again if w.box in redo.boxes]
                if redone:
                    trial = await asyncio.to_thread(composite, new_photo, redo.rgb, [w.box for w in redone])
                    ok2, c2 = await self._proofread(trial, redone, seen, lat, lon)
                    cost += c2
                    for w in redone:
                        if w.box in ok2:
                            new_photo = _paste_box(new_photo, trial, w.box)
                            good.add(w.box)
                timings["retry"] = timings.get("retry", 0) + _ms(t)
            for w in letters:
                if w.box not in good:
                    # Still the real text, close to it, or unreadable to judge: last resort, the plain
                    # sign the check saw. Counted so the owner hears about it.
                    new_photo = _paste_box(new_photo, shown, w.box)
                    made_plain += 1
                self._record(done, w.kind, w.box, "swapped" if w.box in good else "filled")
                await emit({"type": "fixed", "kind": w.kind, "box": w.box.as_list()})
            photo = new_photo
            if after.attack:
                clues = list(after.attack.clues)

        if after is None or (after is before and (self._done(before) or before.verdict.reasons == ["gps_in_file"])):
            # Nothing was edited: the photo still gets its one full check, on the exact bytes handed
            # back (a pass on the original never carries over to the re-encoded copy).
            await emit({"type": "checking"})
            t = time.perf_counter()
            data = await asyncio.to_thread(encode_jpeg, Image.fromarray(shown), s.fix_jpeg_quality)
            after = await self._recheck(data, lat, lon, mode, lv.deep, probes)
            cost += after.cost_usd
            timings["check"] = timings.get("check", 0) + _ms(t)
        if before_task is not None:
            before = await before_task
            cost += before.cost_usd

        data = await asyncio.to_thread(encode_jpeg, Image.fromarray(photo), s.fix_jpeg_quality)
        not_fixed = list(too_big.values())
        if not after.verdict.passed and after.attack:
            # What the last attack still pointed at, so the app can say so in words.
            # An edited part the attacker still boxes but can't read (a now-blank sign) is left out.
            for c in after.attack.clues:
                blank_now = not c.text and any(f.kind != "other" and overlap(c.box, f.box) > 0.6 for f in done.values()) if c.box else False
                if c.box and not blank_now and not any(overlap(c.box, n.box) > 0.6 for n in not_fixed):
                    not_fixed.append(NotFixed(c.kind, c.box, "still_found"))
        timings["total"] = _ms(t0)
        return FixOutcome(
            photo=data,
            hidden_data=hidden,
            fixes=list(done.values()),
            not_fixed=not_fixed,
            after=after,
            before=before,
            rounds=rounds,
            cost_usd=cost,
            timings_ms=timings,
            stopped=stopped,
            made_plain=made_plain,
        )

    async def _edit_crops(
        self, rgb: np.ndarray, edits: list[EditStep], letters: list[Write], decoy: Decoy | None
    ) -> "CropEdits":
        """Edit regions in parallel, each on a small crop around it, and paste them into a full-size
        copy. Regions whose crops overlap share a call; at most ``MAX_EDIT_CALLS`` calls."""
        # Lettering gets its own tight crops (enlarged by the editor), never one shared with a big scene
        # edit, where a small sign would be a few pixels high.
        w_, h_ = rgb.shape[1], rgb.shape[0]
        # Big scene edits (trees, hills, towers, houses) share one call of their own, so neighbouring
        # parts come from the same picture and the model isn't juggling them with small fixes; small
        # objects get another; lettering gets tight crops of its own.
        scene = [e.box for e in edits if _is_scene(e)]
        small = [e.box for e in edits if e.box not in scene]
        jobs = (
            crop_jobs(w_, h_, scene, max_calls=1)
            + crop_jobs(w_, h_, small, max_calls=2)
            + crop_jobs(w_, h_, [x.box for x in letters])
        )
        if not jobs:
            return CropEdits(Status.OK, rgb, [], 0.0)

        async def one(crop: Box, boxes: list[Box]):
            h, w = rgb.shape[:2]
            x0, y0, x1, y1 = crop.to_pixels(w, h)
            sub = np.ascontiguousarray(rgb[y0:y1, x0:x1])
            rel = lambda b: _relative(b, crop)  # noqa: E731
            es = [replace(e, box=rel(e.box)) for e in edits if e.box in boxes]  # keeps firm
            ls = [replace(l, box=rel(l.box)) for l in letters if l.box in boxes]  # keeps generic/restyle
            res = await self.editor.edit(sub, es, decoy, ls)
            ok = (
                res.status is Status.OK
                and res.rgb is not None
                and not misaligned(sub, res.rgb, [x.box for x in es] + [x.box for x in ls], self.settings.edit_max_outside_diff)
            )
            return (x0, y0, x1, y1), boxes, res, ok

        results = await asyncio.gather(*(one(c, bs) for c, bs in jobs))
        out = rgb.copy()
        kept: list[Box] = []
        cost = 0.0
        status = Status.OK
        for (x0, y0, x1, y1), boxes, res, ok in results:
            cost += res.cost_usd
            if ok:
                out[y0:y1, x0:x1] = res.rgb
                kept.extend(boxes)
            elif res.status is not Status.OK:
                status = res.status
        return CropEdits(status, out, kept, cost)

    @staticmethod
    def _record(done: dict[Box, Fix], kind: str, box: Box, action: str) -> None:
        # The same clue edited again in a later round is still one fix.
        same = next((b for b, f in done.items() if f.kind == kind and overlap(box, b) > 0.6), None)
        done[same or box] = Fix(kind, same or box, action)


@dataclass
class CropEdits:
    status: Status  # the last failure, if any crop failed
    rgb: np.ndarray  # full size, edited crops pasted in
    boxes: list  # the boxes whose crop came back fine
    cost_usd: float


MAX_EDIT_CALLS = 4  # parallel image-model calls per pass
SCENE_AREA = 0.03  # an edit this big (share of the photo) counts as scenery
SCENE_KINDS = {"vegetation", "yard_decor", "tower", "house"} | set(WARNING_KINDS)
REMOVE_KINDS = {"road_marking", "yard_decor", "tower"}


def _blade_box(box: Box) -> Box:
    """A street sign's box grown to take in an arched or decorative top, so the restyled flat blade
    replaces the whole outline (Dec 21 red team: the arched black blade with an emblem named the city
    even after the names changed). The spotter's box is often tight on the lettering."""
    w, h = box.x1 - box.x0, box.y1 - box.y0
    return Box(box.x0 - 0.08 * w, box.y0 - 0.6 * h, box.x1 + 0.08 * w, box.y1 + 0.15 * h).clamp()


def _look(kind: str, decoy: Decoy | None) -> dict:
    """How a stand-in should look in the decoy place, so every changed sign and plate agrees."""
    if decoy is None:
        return {}
    style = decoy.signs if kind == "street_sign" else decoy.plates_look if kind == "license_plate" else ""
    return {"style": style, "language": decoy.language}


def _is_scene(e: EditStep) -> bool:
    return e.kind in SCENE_KINDS or area(e.box) >= SCENE_AREA


def changed(before: np.ndarray, after: np.ndarray, box: Box) -> float:
    """Mean per-pixel change inside ``box``."""
    h, w = before.shape[:2]
    x0, y0, x1, y1 = box.to_pixels(w, h)
    a = before[y0:y1:2, x0:x1:2].astype(np.int16)
    b = after[y0:y1:2, x0:x1:2].astype(np.int16)
    return float(np.abs(a - b).mean()) if a.size else 0.0
CROP_CONTEXT = 0.6  # context around a region, as a share of its size, each side
CROP_MIN_PX = 384


def _relative(b: Box, crop: Box) -> Box:
    cw, ch = crop.x1 - crop.x0, crop.y1 - crop.y0
    return Box((b.x0 - crop.x0) / cw, (b.y0 - crop.y0) / ch, (b.x1 - crop.x0) / cw, (b.y1 - crop.y0) / ch).clamp()


def _crop_for(w: int, h: int, boxes: list[Box]) -> Box:
    x0, y0 = min(b.x0 for b in boxes), min(b.y0 for b in boxes)
    x1, y1 = max(b.x1 for b in boxes), max(b.y1 for b in boxes)
    mx = max(CROP_CONTEXT * (x1 - x0), CROP_MIN_PX / 2 / w)
    my = max(CROP_CONTEXT * (y1 - y0), CROP_MIN_PX / 2 / h)
    return Box(max(0.0, x0 - mx), max(0.0, y0 - my), min(1.0, x1 + mx), min(1.0, y1 + my))


def _boxes_meet(a: Box, b: Box) -> bool:
    return a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1


def crop_jobs(w: int, h: int, boxes: list[Box], max_calls: int = MAX_EDIT_CALLS) -> list[tuple[Box, list[Box]]]:
    """Group regions into crops: regions whose crops overlap share one; then merge the closest
    groups until there are at most MAX_EDIT_CALLS."""
    groups = [[b] for b in boxes]
    changed = True
    while changed:
        changed = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if _boxes_meet(_crop_for(w, h, groups[i]), _crop_for(w, h, groups[j])):
                    groups[i] += groups.pop(j)
                    changed = True
                    break
            if changed:
                break
    while len(groups) > max_calls:
        best = min(
            ((i, j) for i in range(len(groups)) for j in range(i + 1, len(groups))),
            key=lambda ij: area(_crop_for(w, h, groups[ij[0]] + groups[ij[1]])),
        )
        i, j = best
        groups[i] += groups.pop(j)
    return [(_crop_for(w, h, g), g) for g in groups]


def _paste_box(dst: np.ndarray, src: np.ndarray, box: Box) -> np.ndarray:
    h, w = dst.shape[:2]
    x0, y0, x1, y1 = box.to_pixels(w, h)
    out = dst.copy()
    out[y0:y1, x0:x1] = src[y0:y1, x0:x1]
    return out


def _ms(t: float) -> int:
    return int((time.perf_counter() - t) * 1000)
