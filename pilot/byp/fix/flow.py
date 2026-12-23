"""One photo end to end: find clues, fill them, attack the result, repeat.

1. Read hidden data in the file, then rebuild the photo from raw pixels.
2. Find clues: text, barcodes and plates, whatever finders are installed.
3. Fill the ones that point to a place. The rest of the photo is untouched.
4. Read the result again and run the normal check (``pipeline.py``) on it.
5. If it still fails, fill what the attacker pointed at and check again, at
   most twice more.

This alternate server engine runs only with BYP_FIX_ENGINE=fill on the
original-upload path. Sending an original requires separate consent.

Nothing here logs or stores the photo, the location or any clue text.
"""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass, field, replace

import numpy as np
from PIL import Image

from ..business import Match
from ..config import Settings
from ..geo import round_location
from ..images import Box, decode_safely, encode_jpeg
from ..metadata import HiddenData, scan_hidden_data
from ..pipeline import CheckOutcome, CheckPipeline, Probes
from ..providers.base import Status
from ..providers.fake import fake_fixed
from .fill import Filler, add_grain, box_mask
from .finders import Finder
from .regions import NOT_EDITED, Region, area, merge, overlap
from .standins import draw_text, fake_house_number, fake_street_name, text_colour

# The same box reported again after a fill means something is still readable
# at its edge, so it gets a wider fill.
REFILL_PAD = 0.35
PAD = 0.12
FREE_REFILLS = 2


@dataclass(frozen=True)
class Fix:
    kind: str
    box: Box
    action: str  # "filled" or "swapped"


@dataclass(frozen=True)
class NotFixed:
    kind: str
    box: Box
    reason: str  # "part_of_the_scene" or "too_big"


@dataclass
class FixOutcome:
    photo: bytes  # the fixed JPEG, full size, no metadata
    hidden_data: list[HiddenData]
    fixes: list[Fix]
    not_fixed: list[NotFixed]
    after: CheckOutcome
    before: CheckOutcome | None
    rounds: int
    cost_usd: float
    timings_ms: dict[str, int] = field(default_factory=dict)
    # Why editing stopped early, as an error class ("editor_blocked"); never model text.
    stopped: str = ""
    # Stand-ins that couldn't be lettered safely after a retry and were made plain instead.
    made_plain: int = 0


def read_export(data: bytes, settings: Settings, finders: list[Finder]) -> list[Region]:
    """Re-read the encoded photo, including any lettering or compression artefacts."""
    if not finders:
        return []
    image = decode_safely(data, max_bytes=settings.max_upload_bytes, max_pixels=settings.max_pixels)
    rgb = np.asarray(image)
    return [r for finder in finders for r in finder.find(rgb)]


async def check_edited(
    check: CheckPipeline,
    data: bytes,
    lat: float,
    lon: float,
    mode: str,
    probes: Probes,
    finders: list[Finder],
) -> CheckOutcome:
    """Check the exact proposed JPEG. The offline fixtures simulate a successful fill."""
    token = fake_fixed.set(True)
    try:
        visible = await asyncio.to_thread(read_export, data, check.settings, finders)
        return await check.run(
            data,
            lat=lat,
            lon=lon,
            mode=mode,
            ocr_texts=[r.text for r in visible if r.text],
            need_clues=True,
            probes=probes,
        )
    finally:
        fake_fixed.reset(token)


class FixPipeline:
    def __init__(
        self,
        *,
        settings: Settings,
        check: CheckPipeline,
        finders: list[Finder],
        filler: Filler,
        rng: random.Random | None = None,
    ) -> None:
        self.settings = settings
        self.check = check
        self.finders = finders
        self.filler = filler
        self._rng = rng or random.SystemRandom()

    def _find(self, rgb: np.ndarray) -> list[Region]:
        return merge([r for f in self.finders for r in f.find(rgb)])

    async def _worth_fixing(
        self, found: list[Region], lat: float, lon: float, probes: Probes
    ) -> list[Region]:
        """Keep ordinary words unless map evidence points to a place."""
        s = self.settings
        out = []
        lookups = 0
        names = [(r.kind, r.text) for r in found if r.kind == "business_name" and r.text]
        await self.check.ask_map(names[: s.fix_max_name_lookups], lat, lon, probes)
        for r in found:
            if r.kind == "business_name" and r.text:
                if lookups >= s.fix_max_name_lookups:
                    continue
                lookups += 1
                confirmed, match = await self.check.lookup(r.kind, r.text, lat, lon, probes)
                if not confirmed and match not in (Match.NEAR, Match.SEARCHABLE):
                    continue
            out.append(r)
        return out

    def _fill(self, original: np.ndarray, pads: dict[Box, float]) -> np.ndarray:
        """Always starts from the original, so refills don't pile up."""
        out = original
        h, w = original.shape[:2]
        rng = np.random.default_rng(self._rng.getrandbits(32))
        masks = [box_mask(h, w, box, pad) for box, pad in pads.items()]
        every = np.logical_or.reduce(masks) if masks else np.zeros((h, w), bool)
        for mask in masks:
            out = self.filler.fill(out, mask)
        for mask in masks:
            ys, xs = np.where(mask)
            m = 24
            win = (
                slice(max(0, ys.min() - m), ys.max() + 1 + m),
                slice(max(0, xs.min() - m), xs.max() + 1 + m),
            )
            patch = add_grain(out[win], np.where(every[win][..., None], out[win], original[win]), mask[win], rng)
            out = out.copy()
            out[win] = np.where(mask[win][..., None], patch, out[win])
        return out

    async def run(
        self, image_bytes: bytes, *, lat: float, lon: float, mode: str = "photo", compare: bool = False
    ) -> FixOutcome:
        s = self.settings
        t0 = time.perf_counter()
        timings: dict[str, int] = {}
        lat, lon = round_location(lat, lon, s.round_location_m)
        img = await asyncio.to_thread(
            decode_safely,
            image_bytes,
            max_bytes=s.max_upload_bytes,
            max_pixels=s.max_pixels,
            long_edge=s.export_long_edge,
        )
        hidden = await asyncio.to_thread(scan_hidden_data, image_bytes)
        original = np.asarray(img)
        cost = 0.0
        probes = Probes()

        t = time.perf_counter()
        regions = await asyncio.to_thread(self._find, original)
        timings["find"] = _ms(t)
        before = None
        if compare:
            before = await self.check.run(
                image_bytes,
                lat=lat,
                lon=lon,
                mode=mode,
                need_clues=True,
                ocr_texts=[r.text for r in regions if r.text],
                probes=probes,
            )
            cost += before.cost_usd

        candidates = await self._worth_fixing(regions, lat, lon, probes)
        if before is not None:
            candidates += self._from_attack(before)

        pads: dict[Box, float] = {}
        kinds: dict[Box, Region] = {}
        left: dict[Box, NotFixed] = {}
        photo = original
        self._plan(candidates, pads, kinds, left)

        rounds = 0
        while True:
            rounds += 1
            t = time.perf_counter()
            token = fake_fixed.set(bool(pads))  # only the offline fakes read this
            try:
                # If we can still read a clue ourselves the check is bound to fail, so
                # refill before paying for one.
                for attempt in range(FREE_REFILLS + 1):
                    photo = await asyncio.to_thread(self._fill, original, pads)
                    data = await asyncio.to_thread(encode_jpeg, Image.fromarray(photo), s.fix_jpeg_quality)
                    visible = await asyncio.to_thread(read_export, data, s, self.finders)
                    still = [r for r in visible if r.kind != "business_name"]
                    if attempt == FREE_REFILLS or not self._plan(still, pads, kinds, left):
                        break
                timings["fill"] = timings.get("fill", 0) + _ms(t)
                after = await self.check.run(
                    data,
                    lat=lat,
                    lon=lon,
                    mode=mode,
                    ocr_texts=[r.text for r in visible if r.text],
                    need_clues=True,
                    probes=probes,
                )
            finally:
                fake_fixed.reset(token)
            cost += after.cost_usd
            # A refusal or an outage won't be fixed by editing more.
            stuck = after.attack_status is not Status.OK
            if after.verdict.passed or stuck or rounds > s.fix_extra_rounds:
                break
            if not self._plan(merge(still + self._from_attack(after)), pads, kinds, left):
                break  # nothing new to edit

        actions = {box: "filled" for box in pads}
        if s.standins and after.verdict.passed and pads and rounds <= s.fix_extra_rounds:
            photo, swapped = await self._stand_ins(original, photo, kinds, lat, lon)
            if swapped:
                candidate = await asyncio.to_thread(encode_jpeg, Image.fromarray(photo), s.fix_jpeg_quality)
                checked = await check_edited(self.check, candidate, lat, lon, mode, probes, self.finders)
                cost += checked.cost_usd
                if checked.verdict.passed:
                    data, after = candidate, checked
                    actions.update(dict.fromkeys(swapped, "swapped"))

        timings["total"] = _ms(t0)
        return FixOutcome(
            photo=data,
            hidden_data=hidden,
            fixes=[Fix(kinds[b].kind, b, a) for b, a in actions.items()],
            not_fixed=list(left.values()),
            after=after,
            before=before,
            rounds=rounds,
            cost_usd=cost,
            timings_ms=timings,
        )

    @staticmethod
    def _from_attack(outcome: CheckOutcome) -> list[Region]:
        clues = outcome.attack.clues if outcome.attack else []
        return [Region(c.kind, c.box, c.text) for c in clues if c.box]

    def _plan(
        self,
        regions: list[Region],
        pads: dict[Box, float],
        kinds: dict[Box, Region],
        left: dict[Box, NotFixed],
    ) -> bool:
        """Add regions to the fill list. True if that changes the photo."""
        changed = False
        for r in regions:
            if r.kind in NOT_EDITED or area(r.box) > self.settings.fix_max_area:
                reason = "part_of_the_scene" if r.kind in NOT_EDITED else "too_big"
                if not any(overlap(r.box, b) > 0.6 for b in left):
                    left[r.box] = NotFixed(r.kind, r.box, reason)
                continue
            same = next((b for b in pads if overlap(r.box, b) > 0.6), None)
            if same is None:
                pads[r.box], kinds[r.box] = PAD, r
                changed = True
            elif pads[same] < REFILL_PAD and _readable(r):
                pads[same] = REFILL_PAD  # still readable: go wider
                wider = Box(
                    min(same.x0, r.box.x0), min(same.y0, r.box.y0), max(same.x1, r.box.x1), max(same.y1, r.box.y1)
                )
                if wider != same and area(wider) <= self.settings.fix_max_area:
                    pads[wider] = pads.pop(same)
                    kinds[wider] = replace(kinds.pop(same), box=wider)
                changed = True
        return changed

    async def _stand_ins(
        self, original: np.ndarray, photo: np.ndarray, kinds: dict[Box, Region], lat: float, lon: float
    ) -> tuple[np.ndarray, list[Box]]:
        """Write fakes over filled numbers and street signs, once the filled photo has passed."""
        img = Image.fromarray(photo)
        h, w = original.shape[:2]
        done = []
        for box, r in kinds.items():
            if not r.text:
                continue
            if r.kind == "house_number":
                text: str | None = fake_house_number(r.text, self._rng)
            elif r.kind == "street_sign":
                text = await fake_street_name(self.check.osm, lat, lon, self._rng)
            else:
                continue
            x0, y0, x1, y1 = box.to_pixels(w, h)
            if text is None or x1 - x0 < 8 or y1 - y0 < 6:
                continue
            try:
                img = draw_text(img, r, text, text_colour(original[y0:y1, x0:x1], photo[y0:y1, x0:x1]))
            except np.linalg.LinAlgError:  # corners don't form a shape
                continue
            done.append(box)
        return np.asarray(img), done


def _readable(r: Region) -> bool:
    return bool(r.text) or r.kind in {"qr_code", "boarding_pass", "license_plate"}


def _ms(t: float) -> int:
    return int((time.perf_counter() - t) * 1000)
