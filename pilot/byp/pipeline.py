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

A photo can also be checked with no location (``lat`` and ``lon`` both None; default mode only). Then
nothing is looked up on a map, Decisions only judges what the photo itself shows, and the verdict is
"no_location": never a band, never a pass.

Nothing here logs or stores the image, the location, the guesses or any model
text.
"""

from __future__ import annotations

import asyncio
import time
import unicodedata
from collections.abc import Awaitable, Sequence
from dataclasses import dataclass, field, replace

from .business import BusinessChecks, Match, OfflineBusinesses, name_key
from .config import Settings
from .fix.finders import Finder
from .fix.own_reader import Read, read_jpeg
from .fix.regions import classify_text, names_a_street, overlap
from .geo import haversine_m, round_location
from .images import decode_safely, social_compress
from .injection import looks_like_instructions
from .metadata import HiddenData, scan_hidden_data
from .names import ordinary
from .prompts import SEARCHABLE_QUESTIONS, checklist_for
from .providers.base import (
    CODE_CLUES,
    HARD_TEXT_CLUES,
    OSM_CHECKABLE,
    Attacker,
    AttackResult,
    ChoiceScore,
    ClueFinding,
    Option,
    Scorer,
    ScoreResult,
    Status,
    is_everyday,
)
from .providers.fake import fake_location
from .rules import NO_LOCATION, CheckedClue, Verdict, closest_guess_m, clue_is_warning, decide, decide_searchable

# Names one photo may look up on the map. They go in one request, so this only bounds its size; the
# app sends at most 60 texts. A name past it stays "couldn't look up", never "not found".
MAX_NAMES = 80
MAX_BUSINESSES = 3
# Fewer choices than this say little about whether the place shows, so the search widens once.
FEW_OPTIONS = 10
WIDER_TOWNS_M = 150_000.0
WIDER_STREETS_M = 10_000.0
# Streets this close count as the user's own. The location is rounded to 100 m, so the nearest one
# on the map may well be the next street over.
NEXT_DOOR_M = 150.0


# Numbers on these are never a house number: they have rules of their own.
NOT_AN_ADDRESS = CODE_CLUES | {"road_marking"}


def _name_key(kind: str, text: str) -> tuple[str, str]:
    return kind, text.strip().casefold()


def classify_ocr(text: str) -> str:
    # More conservative than the optional development finder. A zoom tile
    # can return only the suffix of a sign, even after ordinary OCR missed it.
    text = unicodedata.normalize("NFKC", text)
    if looks_like_instructions(text.strip()):
        return "instruction_text"
    kind = classify_text(text)
    if kind == "business_name" and names_a_street(text):
        return "map_or_address_text" if any(c.isdigit() for c in text) else "street_sign"
    return kind


def _count_next_door(
    choice: ChoiceScore | None, options: list[Option], true_key: str | None, lat: float, lon: float, radius_m: float
) -> None:
    """Add up what the scorer put on the user's own place and everything beside it."""
    if choice is None or not choice.probs or true_key not in choice.probs:
        return
    near = {o.key for o in options if haversine_m(lat, lon, o.lat, o.lon) <= radius_m} | {true_key}
    choice.p_near = sum(choice.probs.get(k, 0.0) for k in near)
    choice.n_near = len(near)


def _kind_by_text(clue: ClueFinding) -> str:
    if clue.text and clue.kind not in HARD_TEXT_CLUES | NOT_AN_ADDRESS:
        inferred = classify_ocr(clue.text)
        if inferred in HARD_TEXT_CLUES:
            return inferred
    return clue.kind


@dataclass
class Probes:
    """Request-local budgets shared by the first attack and the searcher."""

    businesses: dict[str, Match] = field(default_factory=dict)
    # Only what the map answered. A lookup that failed isn't here, so the next round asks again.
    names: dict[tuple[str, str], bool] = field(default_factory=dict)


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
    # The clues the reader on our own server found. None: it failed. Internal only, like the rest above.
    read: list[Read] | None = field(default_factory=list)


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
        finders: Sequence[Finder] = (),
    ) -> None:
        self.settings = settings
        self.finders = finders  # our own reader; empty if this server has none
        self.local = local
        self.business = business
        self.attacker = attacker
        self.searcher = searcher
        self.scorer = scorer
        self.osm = osm

    def prepare(self, image_bytes: bytes, long_edge: int | None = None) -> bytes:
        s = self.settings
        edge = long_edge or s.social_long_edge
        img = decode_safely(image_bytes, max_bytes=s.max_upload_bytes, max_pixels=s.max_pixels, long_edge=edge)
        return social_compress(img, long_edge=edge, quality=s.social_jpeg_quality)

    def _copies(self, image_bytes: bytes) -> tuple[bytes, bytes]:
        """What the models look at: a social-app copy for the scorer, and one for the clue finder.

        The finder's is sharper. Small signs vanish from a 1,080 px copy, but not from the photo the
        user posts, and some apps keep 2,000 px and more.
        """
        s = self.settings
        edge = max(s.social_long_edge, s.finder_long_edge) if self.searchable else s.social_long_edge
        img = decode_safely(image_bytes, max_bytes=s.max_upload_bytes, max_pixels=s.max_pixels, long_edge=edge)
        jpeg = social_compress(img, long_edge=s.social_long_edge, quality=s.social_jpeg_quality)
        if not self.searchable:
            return jpeg, jpeg
        return jpeg, social_compress(img, long_edge=s.finder_long_edge, quality=s.finder_jpeg_quality)

    async def _options(self, lat: float, lon: float) -> tuple[list[Option], str | None, list[Option], str | None]:
        s = self.settings

        async def ask(search, n: int, radius_m: float, wider_m: float) -> tuple[list[Option], str | None]:
            options, true = await search(lat, lon, n, radius_m)
            # None: the map couldn't answer, and a bigger question won't help.
            if options is not None and len(options) < min(n, FEW_OPTIONS) and radius_m < wider_m:
                more, more_true = await search(lat, lon, n, wider_m)
                if more:
                    options, true = more, more_true
            return options or [], true

        (towns, true_town), (streets, true_street) = await asyncio.gather(
            ask(self.osm.nearby_towns, s.town_options, s.town_search_radius_m, WIDER_TOWNS_M),
            ask(self.osm.nearby_streets, s.street_options, s.street_search_radius_m, WIDER_STREETS_M),
        )
        return towns, true_town, streets, true_street

    async def _score(
        self, jpeg: bytes, lat: float | None, lon: float | None, mode: str, ocr: list[str]
    ) -> ScoreResult | None:
        if self.scorer is None:
            return None
        towns, true_town, streets, true_street = [], None, [], None
        if lat is not None:
            towns, true_town, streets, true_street = await self._options(lat, lon)
            if not towns:
                return ScoreResult(status=Status.ERROR, detail="no_osm_towns")
        score = await self.scorer.score(
            jpeg,
            towns=towns,
            true_town=true_town,
            streets=streets if mode == "photo" else [],
            true_street=true_street if mode == "photo" else None,
            checklist=self._questions(mode),
            ocr_texts=ocr,
        )
        _count_next_door(score.town, towns, true_town, lat, lon, self.settings.town_radius_m)
        _count_next_door(score.street, streets, true_street, lat, lon, NEXT_DOOR_M)
        return score

    @property
    def searchable(self) -> bool:
        """Decisions is the attack: no location guesses, the deep searcher is off."""
        return self.settings.attack_mode == "decisions"

    def _questions(self, mode: str) -> dict[str, str]:
        q = dict(checklist_for(mode))
        if self.searchable:
            q.update(SEARCHABLE_QUESTIONS)
        return q

    async def ask_map(
        self, wanted: list[tuple[str, str | None]], lat: float | None, lon: float | None, probes: Probes
    ) -> None:
        """Look up every new (kind, text) at once and remember what the map said."""
        if lat is None:
            return
        s = self.settings
        new: dict[tuple[str, str], tuple[str, str]] = {}
        for kind, text in wanted:
            if not text or not text.strip() or kind == "instruction_text":
                continue
            key = _name_key(kind, text)
            if key not in probes.names and len(probes.names) + len(new) < MAX_NAMES:
                new.setdefault(key, (kind, text))
        if not new:
            return
        found = await self.osm.confirm_clues(new.values(), lat, lon, s.town_radius_m, s.block_radius_m)
        for key, clue in new.items():
            if found.get(clue) is not None:
                probes.names[key] = found[clue]

    async def lookup(
        self, kind: str, text: str | None, lat: float | None, lon: float | None, probes: Probes
    ) -> tuple[bool | None, Match | None]:
        """Share a bounded cache for one photograph, including every editor round.

        Call ``ask_map`` first: this only reads what the map said (None: it couldn't say) and asks
        about businesses.
        """
        if lat is None or not text or not text.strip():
            return None, None
        confirmed = probes.names.get(_name_key(kind, text))
        match = None
        if kind == "business_name" and self.business is not None:
            label = name_key(text)
            if label not in probes.businesses and len(probes.businesses) < MAX_BUSINESSES:
                probes.businesses[label] = await self.business.check(text, lat, lon, self.settings.town_radius_m)
            match = probes.businesses.get(label, Match.UNKNOWN)
            if match is Match.NEAR:
                confirmed = True
        return confirmed, match

    async def _check_clues(
        self,
        attack: AttackResult,
        ocr_texts: list[str],
        lat: float | None,
        lon: float | None,
        probes: Probes,
        own: Sequence[Read] = (),
    ) -> list[CheckedClue]:
        """Check the attacker's clues, the phone's OCR text and what our own reader found against the map.

        Read text counts too: whatever a small free reader can read, a tool-using
        attacker can read and search.
        """
        out: list[CheckedClue] = []
        seen: set[tuple[str, str]] = set()
        # A storefront can include a complete street address: the words decide, not the label. And a STOP
        # sign is no clue at all, whatever it was called.
        listed = [(c, _kind_by_text(c)) for c in attack.clues if not is_everyday(c)]
        read = [(classify_ocr(text), text) for text in ocr_texts if not ordinary(text)]
        mine = [(r.kind, r.text) for r in own if r.text]
        await self.ask_map(
            [*((c.kind, c.text) for c, _ in listed), *((kind, c.text) for c, kind in listed), *read, *mine],
            lat,
            lon,
            probes,
        )
        for clue, kind in listed:
            confirmed, match = await self.lookup(clue.kind, clue.text, lat, lon, probes)
            if kind != clue.kind and not confirmed:
                confirmed, _ = await self.lookup(kind, clue.text, lat, lon, probes)
            seen.add(_name_key(kind, clue.text or ""))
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
        for kind, text in read:
            key = _name_key(kind, text)
            if key in seen or not text.strip():
                continue
            seen.add(key)
            if kind == "instruction_text":
                confirmed, match = None, None
            else:
                confirmed, match = await self.lookup(kind, text, lat, lon, probes)
            if kind == "business_name" and (lat is None or (confirmed is False and match in (Match.MISS, None))):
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
                    only_nearby=kind == "business_name",
                )
            )
        for r in own:
            key = _name_key(r.kind, r.text or "")
            if r.text and key in seen:
                continue
            if any(k == r.kind and c.box and overlap(c.box, r.box) > 0.3 and (c.text or not r.text) for c, k in listed):
                continue  # the same sign, read a little differently
            seen.add(key)
            confirmed = probes.names.get(key)
            # 23 can be a shirt: it counts if there is such a house on the user's block. A map that couldn't
            # say hasn't said there is none. About a plate it is never asked.
            unsettled = confirmed is None and lat is not None and r.kind in OSM_CHECKABLE | HARD_TEXT_CLUES
            if not (r.sure or confirmed or unsettled):
                continue
            out.append(
                CheckedClue(
                    kind=r.kind,
                    box=r.box,
                    has_text=bool(r.text),
                    confirmed=confirmed,
                    warning_only=False,
                    instructions=r.kind == "instruction_text",
                    only_nearby=not r.sure,
                )
            )
        return out

    async def run(
        self,
        image_bytes: bytes,
        *,
        lat: float | None,
        lon: float | None,
        mode: str = "photo",
        ocr_texts: list[str] | None = None,
        deep: bool = False,
        need_clues: bool = False,
        verify_geo: Attacker | None = None,
        probes: Probes | None = None,
        looked: Awaitable[AttackResult] | None = None,
        read: Awaitable[list[Read] | None] | None = None,
    ) -> CheckOutcome:
        """``need_clues`` skips the free local model, which can't say what gave the place away.

        ``looked``: somebody is already listing the clues in this very photo, so don't pay twice.
        Only for the default mode, where the first step lists clues and guesses nothing.
        ``read``: the same for our own reader.
        """
        s = self.settings
        ocr = ocr_texts or []
        probes = probes or Probes()
        if lat is not None:
            lat, lon = round_location(lat, lon, s.round_location_m)
        elif not self.searchable:
            raise ValueError("a guessed location says nothing without the real one")
        timings: dict[str, int] = {}

        t0 = time.perf_counter()
        jpeg, sharp = await asyncio.to_thread(self._copies, image_bytes)
        hidden = await asyncio.to_thread(scan_hidden_data, image_bytes)  # models only get the clean copy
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

        token = fake_location.set(None if lat is None else (lat, lon))
        try:
            t1 = time.perf_counter()
            attack, score, own = await asyncio.gather(
                looked if looked is not None and self.searchable else self.attacker.attack(sharp, ocr_texts=ocr),
                self._score(jpeg, lat, lon, mode, ocr),
                read if read is not None else read_jpeg(self.finders, sharp),
            )
            timings["attack_and_score"] = _ms(t1)

            t2 = time.perf_counter()
            clues = await self._check_clues(attack, ocr, lat, lon, probes, own or [])
            timings["osm_checks"] = _ms(t2)
        finally:
            fake_location.reset(token)

        gps = any(h.kind == "gps" for h in hidden)
        blind = own is None
        verdict = self._decide(attack, score, clues, lat, lon, gps, require_street=mode == "photo", blind=blind)
        cost = attack.cost_usd + (score.cost_usd if score else 0.0)

        # Opt-in deep check: only photos the pre-screen passed meet the searching attacker.
        search: AttackResult | None = None
        tested = "prescreen"
        if deep and verdict.passed and self.searcher is not None and not self.searchable:
            t3 = time.perf_counter()
            token = fake_location.set((lat, lon))
            try:
                big = await asyncio.to_thread(self.prepare, image_bytes, self.settings.search_long_edge)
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
            verdict = self._decide(merged, score, clues, lat, lon, gps, require_street=mode == "photo", blind=blind)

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
            read=None if own is None else [r for r in own if r.sure or any(c.box is r.box for c in clues)],
        )

    def judge(
        self, checked: CheckOutcome, lat: float | None, lon: float | None, mode: str, hidden: list[HiddenData]
    ) -> CheckOutcome:
        """The same answers, for a copy of the same picture whose file holds ``hidden``: a file with GPS in it
        fails whatever the picture shows. Nothing is asked again."""
        gps = any(h.kind == "gps" for h in hidden)
        verdict = self._decide(
            checked.attack,
            checked.score,
            checked.verdict.clues,
            lat,
            lon,
            gps,
            require_street=mode == "photo",
            blind=checked.read is None,
        )
        return replace(checked, verdict=verdict, hidden_data=hidden)

    def unscored(self, checked: CheckOutcome, why: str) -> CheckOutcome:
        """The same check as if the photo had come without a location: no band, and nothing in the answer
        that says whether it fits the place it was compared with. ``why`` is one of ``rules.UNSCORED``."""
        gps = any(h.kind == "gps" for h in checked.hidden_data)
        verdict = self._decide(
            checked.attack,
            checked.score,
            checked.verdict.clues,
            None,
            None,
            gps,
            unscored=why,
            blind=checked.read is None,
        )
        return replace(checked, verdict=verdict)

    def _decide(
        self,
        attack: AttackResult,
        score: ScoreResult | None,
        clues,
        lat: float | None,
        lon: float | None,
        gps_in_file: bool = False,
        require_score: bool = True,
        require_street: bool = False,
        unscored: str = NO_LOCATION,
        blind: bool = False,
    ) -> Verdict:
        """``blind``: our own reader was asked and gave no answer."""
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
                require_street=require_street,
                unscored=unscored if lat is None else "",
                own_reader_failed=blind,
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
            own_reader_failed=blind,
        )

    async def ask_about(self, picture: bytes, mode: str) -> ScoreResult | None:
        """What Decisions says about a picture by itself. It isn't compared with any place, so this is no result."""
        jpeg = await asyncio.to_thread(self.prepare, picture)
        return await self._score(jpeg, None, None, mode, [])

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
        jpeg = await asyncio.to_thread(self.prepare, image_bytes)
        score = await self._score(jpeg, lat, lon, mode, ocr_texts or [])
        return score, (score.cost_usd if score else 0.0)


def _ms(t: float) -> int:
    return int((time.perf_counter() - t) * 1000)
