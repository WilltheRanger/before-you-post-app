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
   go round again, at most ``fix_extra_rounds`` more times.

Hard rules still hold: the final verdict comes from ``rules.decide`` on the
last re-attack, so readable location text, GPS in the file, refusals and
errors can never come out as a pass. Nothing here logs or stores the photo,
the location, model text or clue text.
"""

from __future__ import annotations

import asyncio
import random
import time

import numpy as np
from PIL import Image, ImageFilter

from ..config import Settings
from ..geo import Band, haversine_m, round_location
from ..images import Box, decode_safely, encode_jpeg
from ..metadata import scan_hidden_data
from ..pipeline import CheckOutcome, CheckPipeline, Probes
from ..providers.base import Status
from ..providers.editor import Editor, Write
from ..providers.planner import Candidate, Decoy, Planner
from .finders import Finder
from .flow import Fix, FixOutcome, NotFixed, check_edited, read_export
from .regions import area, overlap
from .scene import unchanged
from .standins import fake_house_number, fake_street_name

# Text clues that get a made-up stand-in once the blanked photo has passed.
STAND_IN_KINDS = {"house_number", "street_sign"}

MAX_CANDIDATES = 24
# Broad, far-apart kinds of place the planner can steer swaps towards. Region
# level only: never a street, a town or anything a stand-in could point to.
DECOYS = (
    Decoy("pnw", "a rainy town in the Pacific Northwest of the US", 47.0, -122.5),
    Decoy("desert_sw", "a dry desert town in the southwestern US", 33.5, -111.5),
    Decoy("us_ne", "a leafy town in the northeastern US", 42.5, -72.5),
    Decoy("us_se", "a humid town in the southeastern US", 32.5, -84.0),
    Decoy("us_mw", "a flat town in the US Midwest", 41.5, -90.0),
    Decoy("canada", "a town in eastern Canada", 45.5, -75.0),
    Decoy("uk", "a town in Britain", 52.5, -1.5),
    Decoy("med", "a Mediterranean coastal town in southern Europe", 40.5, 15.0),
    Decoy("nordic", "a town in Scandinavia", 60.0, 15.0),
    Decoy("australia", "a suburb in Australia", -33.0, 147.0),
    Decoy("japan", "a town in Japan", 35.0, 137.0),
    Decoy("sea", "a tropical town in Southeast Asia", 13.0, 101.0),
    Decoy("latam", "a town in central Mexico", 19.5, -99.0),
)


def decoys_far_from(lat: float, lon: float, min_km: float) -> list[Decoy]:
    return [d for d in DECOYS if haversine_m(lat, lon, d.lat, d.lon) >= min_km * 1000]


def grid_boxes(n: int) -> list[Box]:
    if n < 2:
        return []
    step = 1.0 / n
    return [Box(c * step, r * step, (c + 1) * step, (r + 1) * step) for r in range(n) for c in range(n)]


def collect_candidates(outcome: CheckOutcome | None, found: list, grid: int) -> list[Candidate]:
    out: list[Candidate] = []

    def add(kind: str, box: Box | None, source: str) -> None:
        if box is None or area(box) <= 0:
            return
        if any(overlap(box, c.box) > 0.6 and c.source != "grid" for c in out):
            return
        out.append(Candidate(kind, box.clamp(), source))

    for c in (outcome.attack.clues if outcome and outcome.attack else []):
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


def composite(base: np.ndarray, edited: np.ndarray, boxes: list[Box]) -> np.ndarray:
    """Take the edited pixels inside the planned boxes only."""
    h, w = base.shape[:2]
    if not boxes:
        return base
    weight = np.zeros((h, w), np.float32)
    for b in boxes:
        weight = np.maximum(weight, edit_mask(h, w, b))
    out = base.astype(np.float32) * (1 - weight[..., None]) + edited.astype(np.float32) * weight[..., None]
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def misaligned(base: np.ndarray, edited: np.ndarray, boxes: list[Box], max_mean_diff: float) -> bool:
    """True if the model changed the photo outside the boxes (moved, cropped, recoloured)."""
    h, w = base.shape[:2]
    outside = np.ones((h, w), bool)
    for box in boxes:
        x0, y0, x1, y1 = box.to_pixels(w, h)
        pad = max(3, round(0.10 * max(x1 - x0, y1 - y0)))
        outside[max(0, y0 - pad) : min(h, y1 + pad), max(0, x0 - pad) : min(w, x1 + pad)] = False
    return not unchanged(base, edited, outside, max_mean_diff, min_context=0.28)


class EditLoop:
    def __init__(
        self,
        *,
        settings: Settings,
        check: CheckPipeline,
        planner: Planner,
        editor: Editor,
        finders: list[Finder] | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self._rng = rng or random.SystemRandom()
        self.settings = settings
        self.check = check
        self.planner = planner
        self.editor = editor
        self.finders = finders or []

    def _find(self, rgb: np.ndarray) -> list:
        return [r for f in self.finders for r in f.find(rgb)]

    def _done(self, outcome: CheckOutcome) -> bool:
        return outcome.verdict.passed and outcome.verdict.band is Band.FAR

    async def run(
        self, image_bytes: bytes, *, lat: float, lon: float, mode: str = "photo", compare: bool = False
    ) -> FixOutcome:
        s = self.settings
        t0 = time.perf_counter()
        timings: dict[str, int] = {}
        lat, lon = round_location(lat, lon, s.round_location_m)
        img = await asyncio.to_thread(
            decode_safely, image_bytes, max_bytes=s.max_upload_bytes, max_pixels=s.max_pixels
        )
        hidden = scan_hidden_data(image_bytes)
        photo = np.asarray(img)
        cost = 0.0
        probes = Probes()

        t = time.perf_counter()
        found = await asyncio.to_thread(self._find, photo) if self.finders else []
        before = await self.check.run(
            image_bytes,
            lat=lat,
            lon=lon,
            mode=mode,
            need_clues=True,
            ocr_texts=[r.text for r in found if r.text],
            probes=probes,
        )
        timings["first_check"] = _ms(t)
        cost += before.cost_usd
        after = before
        data = None
        decoys = decoys_far_from(lat, lon, s.edit_decoy_min_km)
        done: dict[Box, Fix] = {}
        too_big: dict[Box, NotFixed] = {}
        rounds = 0
        stopped = ""

        # GPS in the file is fixed by re-encoding, which every path below does.
        while not self._done(after) and rounds <= s.fix_extra_rounds:
            if after.attack_status is not Status.OK and rounds > 0:
                stopped = "attacker_" + after.attack_status.value
                break
            rounds += 1
            t = time.perf_counter()
            if rounds > 1 and self.finders:
                found = await asyncio.to_thread(self._find, photo)
            candidates = collect_candidates(after, found, s.edit_grid)
            plan = await self.planner.plan(photo, candidates, decoys)
            cost += plan.cost_usd
            timings["plan"] = timings.get("plan", 0) + _ms(t)
            if plan.status is not Status.OK:
                stopped = "planner_" + plan.status.value
                break
            edits = []
            for e in plan.edits:
                if area(e.box) > s.edit_max_area:
                    if not any(overlap(e.box, b) > 0.6 for b in too_big):
                        too_big[e.box] = NotFixed(e.kind, e.box, "too_big")
                    continue
                edits.append(e)
            if not edits:
                stopped = "nothing_to_edit"
                break

            t = time.perf_counter()
            result = await self.editor.edit(photo, edits, plan.decoy)
            cost += result.cost_usd
            timings["edit"] = timings.get("edit", 0) + _ms(t)
            boxes = [e.box for e in edits]
            if result.status is not Status.OK or result.rgb is None:
                stopped = "editor_" + result.status.value
                break
            if misaligned(photo, result.rgb, boxes, s.edit_max_outside_diff):
                stopped = "editor_misaligned"
                break
            photo = await asyncio.to_thread(composite, photo, result.rgb, boxes)
            for e in edits:
                action = "swapped" if e.action == "swap" else "filled"
                # The same clue edited again in a later round is still one fix.
                same = next((b for b, f in done.items() if f.kind == e.kind and overlap(e.box, b) > 0.6), None)
                done[same or e.box] = Fix(e.kind, same or e.box, action)

            t = time.perf_counter()
            data = await asyncio.to_thread(encode_jpeg, Image.fromarray(photo), s.fix_jpeg_quality)
            after = await check_edited(self.check, data, lat, lon, mode, probes, self.finders)
            cost += after.cost_usd
            timings["recheck"] = timings.get("recheck", 0) + _ms(t)

        if data is None:
            # Even a clean original is re-encoded for export. A pass belongs
            # only to the bytes actually sent through the checker.
            data = await asyncio.to_thread(encode_jpeg, Image.fromarray(photo), s.fix_jpeg_quality)
            if data != image_bytes and (self._done(before) or before.verdict.reasons == ["gps_in_file"]):
                visible = await asyncio.to_thread(read_export, data, s, self.finders)
                after = await self.check.run(
                    data,
                    lat=lat,
                    lon=lon,
                    mode=mode,
                    need_clues=True,
                    ocr_texts=[r.text for r in visible if r.text],
                    probes=probes,
                )
                cost += after.cost_usd

        # Spend one unused recheck round on optional lettering. If even a
        # made-up sign is readable, return the verified fill byte for byte.
        if s.edit_standins and self._done(after) and done and rounds <= s.fix_extra_rounds:
            t = time.perf_counter()
            photo, swapped, extra = await self._stand_ins(photo, before, done, lat, lon)
            cost += extra
            if swapped:
                candidate = await asyncio.to_thread(encode_jpeg, Image.fromarray(photo), s.fix_jpeg_quality)
                checked = await check_edited(self.check, candidate, lat, lon, mode, probes, self.finders)
                cost += checked.cost_usd
                if self._done(checked):
                    data, after = candidate, checked
                    for b in swapped:
                        done[b] = Fix(done[b].kind, b, "swapped")
            timings["stand_ins"] = _ms(t)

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
        )

    async def _stand_ins(
        self, photo: np.ndarray, before: CheckOutcome, done: dict[Box, Fix], lat: float, lon: float
    ) -> tuple[np.ndarray, list[Box], float]:
        """Swap blanked house numbers and street signs for made-up ones, once the blank photo passed.

        The caller must recheck this candidate. A readable sign fails even when we wrote it.
        What we write never points to a real place: a random house number that isn't the real one,
        and a street name the map says doesn't exist within 25 miles. If the map can't say, that
        sign stays blank. The image model gets only our own text, never anything read from the photo.
        """
        clues = before.attack.clues if before.attack else []
        writes: list[Write] = []
        for box, fix in done.items():
            if fix.kind not in STAND_IN_KINDS:
                continue
            if fix.kind == "house_number":
                real = next((c.text or "" for c in clues if c.box and c.kind == fix.kind and overlap(c.box, box) > 0.3), "")
                text: str | None = fake_house_number(real, self._rng)
            else:
                text = await fake_street_name(self.check.osm, lat, lon, self._rng)
            if text:
                writes.append(Write(fix.kind, box, text))
        if not writes:
            return photo, [], 0.0
        result = await self.editor.write(photo, writes)
        boxes = [w.box for w in writes]
        if (
            result.status is not Status.OK
            or result.rgb is None
            or misaligned(photo, result.rgb, boxes, self.settings.edit_max_outside_diff)
        ):
            return photo, [], result.cost_usd  # the signs stay blank
        return await asyncio.to_thread(composite, photo, result.rgb, boxes), boxes, result.cost_usd


def _ms(t: float) -> int:
    return int((time.perf_counter() - t) * 1000)
