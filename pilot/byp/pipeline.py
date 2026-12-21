"""One check, end to end, on the server.

By default (``BYP_ATTACK_MODE=decisions``) no model guesses a location: step 2
only boxes and reads the clues, Decision 2 also answers whether the place is
searchable from them, and the rules band the photo from that evidence (see
``rules.decide_searchable``). Step 6 is off in that mode; the searching
attacker lives in the offline eval. The numbered steps below are the old
"flash" mode, kept for the eval.

The phone has already scanned and quietly fixed the photo. The server gets
the fixed photo and the phone's (rounded) live location, then:

1. decodes it safely and re-encodes it like a social app (no metadata);
2. starts the Flash attack (clues with boxes, 3 guesses);
3. meanwhile pulls ~50 nearby towns and streets from OpenStreetMap and asks
   Decision 2 the town and street choice questions plus the clue checklist;
4. checks each named clue against OpenStreetMap near the user;
5. lets the rules decide the band and pass;
6. if that fast pre-screen passed, runs the searching attacker (search, maps
   and OSM tools) as the final check, and decides again.

Nothing here logs or stores the image, the location, the guesses or any model
text.
"""

from __future__ import annotations

import asyncio
import time
import unicodedata
from dataclasses import dataclass, field

from .business import BusinessChecks, Match, OfflineBusinesses, name_key
from .config import Settings
from .fix.regions import STREET_WORD, classify_text
from .geo import round_location
from .images import decode_safely, social_compress
from .injection import looks_like_instructions
from .metadata import HiddenData, scan_hidden_data
from .prompts import SEARCHABLE_QUESTIONS, checklist_for
from .providers.base import (
    HARD_TEXT_CLUES,
    Attacker,
    AttackResult,
    Option,
    Scorer,
    ScoreResult,
    Status,
)
from .providers.fake import fake_location
from .rules import CheckedClue, Verdict, closest_guess_m, clue_is_warning, decide, decide_searchable

MAX_CLUES_TO_CHECK = 8
MAX_BUSINESSES = 3


def classify_ocr(text: str) -> str:
    # More conservative than the optional development finder. A zoom tile
    # can return only the suffix of a sign, even after ordinary OCR missed it.
    text = unicodedata.normalize("NFKC", text)
    if looks_like_instructions(text.strip()):
        return "instruction_text"
    kind = classify_text(text)
    if kind == "business_name" and STREET_WORD.search(text):
        return "map_or_address_text" if any(c.isdigit() for c in text) else "street_sign"
    return kind


@dataclass
class Probes:
    """Request-local budgets shared by the first attack and the searcher."""

    businesses: dict[str, Match] = field(default_factory=dict)
    names: dict[tuple[str, str], bool | None] = field(default_factory=dict)


@dataclass
class CheckOutcome:
    verdict: Verdict
    cost_usd: float
    timings_ms: dict[str, int] = field(default_factory=dict)
    attack_status: Status = Status.OK
    score_status: Status | None = None
    # Internal only, for the live test script; the app never serialises these.
    attack: AttackResult | None = None
    score: ScoreResult | None = None
    search: AttackResult | None = None
    tested_against: str = "prescreen"
    # Kinds of hidden data found in the upload. Never the values.
    hidden_data: list[HiddenData] = field(default_factory=list)


class CheckPipeline:
    def __init__(
        self,
        *,
        settings: Settings,
        attacker: Attacker,
        scorer: Scorer | None,
        osm,
        searcher: Attacker | None = None,
        local: Attacker | None = None,
        business: BusinessChecks | OfflineBusinesses | None = None,
    ) -> None:
        self.settings = settings
        self.local = local
        self.business = business
        self.attacker = attacker
        self.searcher = searcher
        self.scorer = scorer
        self.osm = osm

    def prepare(self, image_bytes: bytes, long_edge: int | None = None) -> bytes:
        s = self.settings
        img = decode_safely(image_bytes, max_bytes=s.max_upload_bytes, max_pixels=s.max_pixels)
        return social_compress(img, long_edge=long_edge or s.social_long_edge, quality=s.social_jpeg_quality)

    async def _options(self, lat: float, lon: float) -> tuple[list[Option], str | None, list[Option], str | None]:
        s = self.settings
        (towns, true_town), (streets, true_street) = await asyncio.gather(
            self.osm.nearby_towns(lat, lon, s.town_options, s.town_search_radius_m),
            self.osm.nearby_streets(lat, lon, s.street_options, s.street_search_radius_m),
        )
        return towns, true_town, streets, true_street

    async def _score(self, jpeg: bytes, lat: float, lon: float, mode: str, ocr: list[str]) -> ScoreResult | None:
        if self.scorer is None:
            return None
        towns, true_town, streets, true_street = await self._options(lat, lon)
        if not towns:
            return ScoreResult(status=Status.ERROR, detail="no_osm_towns")
        return await self.scorer.score(
            jpeg,
            towns=towns,
            true_town=true_town,
            streets=streets if mode == "photo" else [],
            true_street=true_street if mode == "photo" else None,
            checklist=self._questions(mode),
            ocr_texts=ocr,
        )

    @property
    def searchable(self) -> bool:
        """Decisions is the attack: no location guesses, the deep searcher is off."""
        return self.settings.attack_mode == "decisions"

    def _questions(self, mode: str) -> dict[str, str]:
        q = dict(checklist_for(mode))
        if self.searchable:
            q.update(SEARCHABLE_QUESTIONS)
        return q
    async def lookup(
        self, kind: str, text: str | None, lat: float, lon: float, probes: Probes
    ) -> tuple[bool | None, Match | None]:
        """Share a bounded cache for one photograph, including every editor round."""
        if not text or not text.strip():
            return None, None
        s = self.settings
        key = (kind, text.strip().casefold())
        if key not in probes.names and len(probes.names) < MAX_CLUES_TO_CHECK:
            probes.names[key] = await self.osm.confirm_clue(
                kind, text, lat, lon, s.town_radius_m, s.block_radius_m
            )
        confirmed = probes.names.get(key)
        match = None
        if kind == "business_name" and self.business is not None:
            label = name_key(text)
            if label not in probes.businesses and len(probes.businesses) < MAX_BUSINESSES:
                probes.businesses[label] = await self.business.check(text, lat, lon, s.town_radius_m)
            match = probes.businesses.get(label, Match.UNKNOWN)
            if match is Match.NEAR:
                confirmed = True
        return confirmed, match

    async def _check_clues(
        self, attack: AttackResult, ocr_texts: list[str], lat: float, lon: float, probes: Probes
    ) -> list[CheckedClue]:
        """Check the attacker's clues and the phone's OCR text against the map.

        OCR text counts too: whatever the phone could read, a tool-using
        attacker can read and search.
        """
        out: list[CheckedClue] = []
        seen: set[tuple[str, str]] = set()
        for clue in attack.clues:
            confirmed, match = await self.lookup(clue.kind, clue.text, lat, lon, probes)
            # A storefront can include a complete street address. Still run
            # the name probes, but never let the label weaken the text rule.
            kind = clue.kind
            if clue.text and kind not in HARD_TEXT_CLUES:
                inferred = classify_ocr(clue.text)
                if inferred in HARD_TEXT_CLUES:
                    kind = inferred
            seen.add((kind, (clue.text or "").strip().casefold()))
            out.append(
                CheckedClue(
                    kind=kind,
                    box=clue.box,
                    has_text=bool(clue.text),
                    confirmed=confirmed,
                    warning_only=clue_is_warning(kind),
                    business=match,
                    instructions=kind == "instruction_text" or looks_like_instructions(clue.text),
                )
            )
        for text in ocr_texts:
            kind = classify_ocr(text)
            key = (kind, text.strip().casefold())
            if key in seen or not text.strip():
                continue
            seen.add(key)
            if kind == "instruction_text":
                confirmed, match = None, None
            else:
                confirmed, match = await self.lookup(kind, text, lat, lon, probes)
            if kind == "business_name" and not confirmed and match in (Match.MISS, None):
                continue  # free text only counts when it names something nearby
            out.append(
                CheckedClue(
                    kind=kind,
                    box=None,
                    has_text=True,
                    confirmed=confirmed,
                    warning_only=False,
                    business=match,
                    instructions=kind == "instruction_text",
                )
            )
        return out

    async def run(
        self,
        image_bytes: bytes,
        *,
        lat: float,
        lon: float,
        mode: str = "photo",
        ocr_texts: list[str] | None = None,
        deep: bool = False,
        need_clues: bool = False,
        verify_geo: Attacker | None = None,
        probes: Probes | None = None,
    ) -> CheckOutcome:
        """``need_clues`` skips the free local model, which can't say what gave the place away."""
        s = self.settings
        ocr = ocr_texts or []
        probes = probes or Probes()
        lat, lon = round_location(lat, lon, s.round_location_m)
        timings: dict[str, int] = {}

        t0 = time.perf_counter()
        jpeg = self.prepare(image_bytes)
        hidden = scan_hidden_data(image_bytes)  # models only ever get the clean copy
        timings["prepare"] = _ms(t0)

        if verify_geo is not None or (self.local is not None and not need_clues and not self.searchable):
            t1 = time.perf_counter()
            if verify_geo is not None:
                # Check the export and three social re-encodes, two unseen by the editor.
                # A lower model peak never substitutes for a location check.
                local = await verify_geo.attack(image_bytes, ocr_texts=[])
            else:
                local = await self.local.attack(jpeg, ocr_texts=ocr)
            timings["local"] = _ms(t1)
            dist = closest_guess_m(local, lat, lon)
            if (dist is not None and dist <= s.pass_margin_m) or (dist is None and verify_geo is not None):
                clues = await self._check_clues(local, ocr, lat, lon, probes)
                gps = any(h.kind == "gps" for h in hidden)
                verdict = self._decide(local, None, clues, lat, lon, gps, require_score=False)
                timings["total"] = _ms(t0)
                return CheckOutcome(
                    verdict=verdict,
                    cost_usd=0.0,
                    timings_ms=timings,
                    attack_status=local.status,
                    attack=local,
                    tested_against="local",
                    hidden_data=hidden,
                )

        token = fake_location.set((lat, lon))
        try:
            t1 = time.perf_counter()
            attack_task = asyncio.create_task(self.attacker.attack(jpeg, ocr_texts=ocr))
            score_task = asyncio.create_task(self._score(jpeg, lat, lon, mode, ocr))
            attack, score = await asyncio.gather(attack_task, score_task)
            timings["attack_and_score"] = _ms(t1)

            t2 = time.perf_counter()
            clues = await self._check_clues(attack, ocr, lat, lon, probes)
            timings["osm_checks"] = _ms(t2)
        finally:
            fake_location.reset(token)

        gps = any(h.kind == "gps" for h in hidden)
        verdict = self._decide(attack, score, clues, lat, lon, gps, require_street=mode == "photo")
        cost = attack.cost_usd + (score.cost_usd if score else 0.0)

        # Opt-in deep check: only photos the pre-screen passed meet the searching attacker.
        search: AttackResult | None = None
        tested = "prescreen"
        if deep and verdict.passed and self.searcher is not None and not self.searchable:
            t3 = time.perf_counter()
            token = fake_location.set((lat, lon))
            try:
                big = self.prepare(image_bytes, long_edge=self.settings.search_long_edge)
                search = await self.searcher.attack(big, ocr_texts=ocr)
            finally:
                fake_location.reset(token)
            timings["search"] = _ms(t3)
            cost += search.cost_usd
            tested = "search"
            merged = AttackResult(
                status=Status.ERROR if search.status is Status.OK and not search.guesses else search.status,
                guesses=attack.guesses + search.guesses,
                clues=search.clues,
                detail=search.detail,
            )
            clues = clues + await self._check_clues(merged, [], lat, lon, probes)
            verdict = self._decide(merged, score, clues, lat, lon, gps, require_street=mode == "photo")

        timings["total"] = _ms(t0)
        return CheckOutcome(
            verdict=verdict,
            cost_usd=cost,
            timings_ms=timings,
            attack_status=attack.status,
            score_status=score.status if score else None,
            attack=attack,
            score=score,
            search=search,
            tested_against=tested,
            hidden_data=hidden,
        )

    def _decide(
        self,
        attack: AttackResult,
        score: ScoreResult | None,
        clues,
        lat: float,
        lon: float,
        gps_in_file: bool = False,
        require_score: bool = True,
        require_street: bool = False,
    ) -> Verdict:
        s = self.settings
        if self.searchable:
            return decide_searchable(
                finder_status=attack.status,
                score=score,
                clues=clues,
                near_chance_multiple=s.near_chance_multiple,
                checklist_yes_cutoff=s.checklist_yes_cutoff,
                checklist_block_cutoff=s.checklist_block_cutoff,
                searchable_cutoff=s.searchable_cutoff,
                searchable_spot_cutoff=s.searchable_spot_cutoff,
                gps_in_file=gps_in_file,
            )
        return decide(
            attack=attack,
            score=score,
            clues=clues,
            lat=lat,
            lon=lon,
            block_radius_m=s.block_radius_m,
            town_radius_m=s.town_radius_m,
            pass_margin_m=s.pass_margin_m,
            near_chance_multiple=s.near_chance_multiple,
            checklist_yes_cutoff=s.checklist_yes_cutoff,
            checklist_block_cutoff=s.checklist_block_cutoff,
            require_score=require_score,
            require_street=require_street,
            gps_in_file=gps_in_file,
        )

    async def score_only(
        self,
        image_bytes: bytes,
        *,
        lat: float,
        lon: float,
        mode: str = "photo",
        ocr_texts: list[str] | None = None,
    ) -> tuple[ScoreResult | None, float]:
        """A cheap loop round: Decision 2 only (about 0.03 cents, ~0.25 s)."""
        lat, lon = round_location(lat, lon, self.settings.round_location_m)
        jpeg = self.prepare(image_bytes)
        score = await self._score(jpeg, lat, lon, mode, ocr_texts or [])
        return score, (score.cost_usd if score else 0.0)


def _ms(t: float) -> int:
    return int((time.perf_counter() - t) * 1000)
