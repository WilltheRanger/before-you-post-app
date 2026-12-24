"""FastAPI app: the check endpoint the web app calls.

Run locally (no keys needed, fake providers):
    BYP_PROVIDERS=fake uvicorn byp.app:app --reload

Threat model: a tool-using agent (strong model + web search, maps, Street
View). This server is a fast pre-screen of what that agent would find, so a
"passed" result is reported as "passed the pre-screen", never "safe".

Responses carry only a band, pass/fail, reason codes, clue types and boxes,
and which kinds of hidden data the file holds. Never the AI's guess, its
words, the clue text, the hidden values or the location.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import random
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse

from .accounts import SupabaseAccounts, add_accounts
from .business import BusinessChecks, OfflineBusinesses
from .config import Settings, get_settings
from .errors import OUR_FAULT, OurFault, place
from .fix.edit_loop import LEVELS, EditLoop
from .fix.enhance import NanoBanana, OfflineEditor, Unavailable, edit_region, target_box
from .fix.fill import default_filler, make_filler
from .fix.finders import make_finders
from .fix.own_reader import own_finders
from .fix.flow import FixPipeline
from .geo import valid_lat_lon
from .images import ImageRejected, decode_safely, encode_jpeg, is_empty, salted_fingerprint
from .limits import CallBudget, DailyBudget, Reservation, SpendGuard, client_limiter, paid_from, photo_limiter
from .metadata import scan_hidden_data
from .store import MemoryPhotoSlots, NoCounts, SupabaseStore
from .osm import EitherMap, Map, OsmClient
from .pipeline import CheckOutcome, CheckPipeline
from .providers.base import HARD_TEXT_CLUES
from .providers.budget import (
    BudgetedAttacker,
    BudgetedEditor,
    BudgetedPlanner,
    BudgetedReader,
    BudgetedScorer,
    BudgetedSpotter,
)
from .providers.decisions import DecisionScorer
from .providers.editor import EST_COST_PER_EDIT_USD, FakeEditor, NanoBananaEditor
from .providers.fake import FakeAttacker, FakeOsm, FakeScorer
from .providers.gemini_flash import EST_COST_PER_CALL_USD, GeminiAttacker
from .providers.planner import DecisionPlanner, FakePlanner
from .providers.reader import FakeReader, GeminiReader
from .providers.spotter import CLOSE_UP_PROMPT, SPOT_PROMPT, AttackSpotter, GeminiSpotter, SpotAttacker, Spotter
from .providers.zoom import ZoomSpotter
from .rules import NO_ANSWER, NO_CHECKS_LEFT, Verdict
from .spot import add_spot_test
from .uploads import UploadLimit

log = logging.getLogger("byp")

MODES = {"photo", "screenshot"}
PhotoUpload = Annotated[UploadFile, File()]
TRY_LATER = "We're out of checks for now. Please try again tomorrow."  # the day's limits, or the account's money
TOKEN_MAX = 2048  # Cloudflare's longest
# What Cloudflare says about a visitor's token. Its other error codes are about our secret or its own servers.
BAD_TOKEN = {"missing-input-response", "invalid-input-response", "timeout-or-duplicate"}
# Set aside for one check that looks at the photo once: the look and a question to Decisions. Each close-up
# adds a call, and the searching attacker is capped separately by BYP_SEARCH_MAX_COST_USD.
CHECK_USD = 0.01
# Image edits in the first round of a photo with a few signs and some trees (scripts/cost_of_a_fix.py). A fix
# sets one such round aside; a busier photo or a further round draws more as it goes (limits.Reservation),
# so the daily cap holds for every call without each fix locking up its worst case.
TYPICAL_EDITS = 4
UNPAID_REST_S = 600.0  # once our account couldn't pay for a call, no photo is let through for this long
KEEP_ALIVE_S = 10.0  # the longest silence on a streamed fix
STOP_S = 5.0  # how long a server that stops waits until its last statistics and the day's totals are written down
EVENTS = "text/event-stream"
VISIT = re.compile(r"[0-9a-f]{32}")


def log_to_stderr() -> None:
    """For whoever starts the server: a line about each check and fix, with what it cost. Only ours, as other
    packages' lines at this level can hold an address that was looked up."""
    logging.basicConfig()
    log.setLevel(logging.INFO)


def build_local_attacker(settings: Settings):
    if not settings.local_attacker:
        return None
    if settings.local_attacker == "geoclip":
        from .providers.geoclip import GeoClipAttacker

        return GeoClipAttacker()
    raise ValueError(f"unknown BYP_LOCAL_ATTACKER={settings.local_attacker!r}")


def build_spotter(settings: Settings, calls: CallBudget) -> Spotter:
    """The clue finder: the whole photo and, unless BYP_ZOOM turns them off, close-ups of its parts.
    Every look is paid for on its own."""

    def look(prompt: str) -> BudgetedSpotter:
        return BudgetedSpotter(
            GeminiSpotter(
                api_key=settings.gemini_api_key,
                model=settings.spot_model,
                base_url=settings.gemini_base_url,
                prompt=prompt,
                long_edge=settings.finder_long_edge,
                flex=settings.flex,
            ),
            calls,
            settings.ask_again_s,
        )

    if settings.looks == 1:
        return look(SPOT_PROMPT)
    return ZoomSpotter(look(SPOT_PROMPT), look(CLOSE_UP_PROMPT), settings.zoom)


def build_map(settings: Settings, overpass: Map, folder: Path | None = None) -> Map:
    """The map that the check asks: Overture's open files, Overpass, or one for what the other can't say."""
    if settings.open_map == "off":
        return overpass
    from .open_map import OpenMap

    files = OpenMap(folder=folder)
    return EitherMap(files, overpass) if settings.open_map == "first" else EitherMap(overpass, files)


def build_pipeline(
    settings: Settings,
    calls: CallBudget | None = None,
    spend: SpendGuard | None = None,
    *,
    trap=None,
    rng: random.Random | None = None,
) -> CheckPipeline:
    """``rng``: only from a script that wants the same photo to be asked about in the same words twice."""
    calls = calls or CallBudget(settings.gemini_daily_max)
    local = (
        trap if trap is not None and settings.local_attacker == "geoclip" else build_local_attacker(settings)
    )
    if settings.providers == "live":
        if settings.attack_mode == "decisions":
            # No model guesses a location: the fast model only boxes and reads the clues.
            attacker = SpotAttacker(build_spotter(settings, calls))
        else:
            attacker = BudgetedAttacker(
                GeminiAttacker(
                    api_key=settings.gemini_api_key,
                    model=settings.attack_model,
                    base_url=settings.gemini_base_url,
                    flex=settings.flex,
                ),
                calls,
            )
        scorer = DecisionScorer(
            api_key=settings.gemini_api_key,
            model=settings.decision_model,
            base_url=settings.gemini_base_url,
            send_store_false=settings.decisions_send_store_false,
            rng=rng,
        )
        osm = OsmClient(
            overpass_url=settings.overpass_url,
            user_agent=settings.osm_user_agent,
            min_interval_s=settings.osm_min_interval_s,
            cache_ttl_s=settings.osm_cache_ttl_s,
        )
        searcher = None
        if settings.search_attack:
            from .providers.search_attacker import SearchingAttacker, osm_tools

            searcher = SearchingAttacker(
                api_key=settings.gemini_api_key,
                model=settings.search_model,
                base_url=settings.gemini_base_url,
                google_search=settings.search_google,
                google_maps=settings.search_maps,
                tools=osm_tools(osm, settings.nominatim_url, settings.osm_user_agent)
                if settings.search_osm_tools
                else None,
                max_steps=settings.search_max_steps,
                timeout_s=settings.search_timeout_s,
                max_cost_usd=settings.search_max_cost_usd,
                thinking_level=settings.search_thinking or None,
            )
            # Each step is one model call, and may trigger a Maps lookup of its own.
            searcher = BudgetedAttacker(
                searcher, calls, calls=2 * settings.search_max_steps, usd=settings.search_max_cost_usd
            )
        return CheckPipeline(
            settings=settings,
            attacker=attacker,
            scorer=BudgetedScorer(scorer, calls, settings.ask_again_s),
            osm=build_map(settings, osm),
            searcher=searcher,
            local=local,
            business=BusinessChecks(settings, calls, spend or SpendGuard(settings.daily_spend_limit_usd)),
            finders=own_finders(settings.finders),
        )
    if settings.providers == "fake":
        return CheckPipeline(
            settings=settings,
            attacker=BudgetedAttacker(FakeAttacker(), calls),
            scorer=BudgetedScorer(FakeScorer(), calls),
            osm=FakeOsm(),
            local=local,
            business=OfflineBusinesses(),
            finders=own_finders(settings.finders),
        )
    raise ValueError(f"unknown BYP_PROVIDERS={settings.providers!r}")


def build_fixer(
    settings: Settings, pipeline: CheckPipeline, calls: CallBudget | None = None, *, rng: random.Random | None = None
) -> FixPipeline | EditLoop:
    """``rng``: as above. Without one, nobody can tell which made-up names come next."""
    fake = settings.providers == "fake"
    if settings.fix_engine == "edit":
        calls = calls or CallBudget(settings.gemini_daily_max)
        if fake:
            planner, editor, reader = FakePlanner(), FakeEditor(), FakeReader()
            spotter = AttackSpotter(pipeline.attacker)
        else:
            spotter = build_spotter(settings, calls)
            planner = DecisionPlanner(
                api_key=settings.gemini_api_key,
                model=settings.plan_model,
                base_url=settings.gemini_base_url,
                send_store_false=settings.decisions_send_store_false,
                cutoff=settings.edit_leak_cutoff,
                grid_cutoff=settings.edit_grid_cutoff,
            )
            editor = NanoBananaEditor(
                api_key=settings.gemini_api_key,
                model=settings.edit_model,
                base_url=settings.gemini_base_url,
                long_edge=settings.edit_long_edge,
                thinking=settings.edit_thinking,
            )
            reader = GeminiReader(
                api_key=settings.gemini_api_key, model=settings.attack_model, base_url=settings.gemini_base_url
            )
        return EditLoop(
            settings=settings,
            check=pipeline,
            planner=BudgetedPlanner(planner, calls, settings.ask_again_s),
            editor=BudgetedEditor(editor, calls),
            reader=BudgetedReader(reader, calls),
            spotter=spotter,
            finders=own_finders(settings.finders),
            rng=rng,
        )
    if settings.fix_engine != "fill":
        raise ValueError(f"unknown BYP_FIX_ENGINE={settings.fix_engine!r}")
    return FixPipeline(
        settings=settings,
        check=pipeline,
        finders=make_finders(settings.finders or ("fake" if fake else "text,barcodes,plates")),
        filler=make_filler(settings.filler or ("plain" if fake else default_filler(settings.fill_model)), settings.fill_model),
    )


def check_body(outcome: CheckOutcome) -> dict:
    """Everything the app may learn about a check. Adding to this is a threat-model change."""
    v = outcome.verdict
    # A street sign or number plaque with nothing left to read on it is not a clue.
    listed = [c for c in v.clues if c.has_text or c.kind not in HARD_TEXT_CLUES]
    return {
        "band": v.band.value,
        "passed": v.passed,
        "reasons": v.reasons,
        "clues": [
            {
                "kind": c.kind,
                "box": c.box.as_list() if c.box else None,
                "confirmed": c.confirmed,
                "warning_only": c.warning_only,
            }
            for c in listed
        ],
        "checklist_hits": v.checklist_hits,
        # Kind and a fixed sentence, never the value found.
        "hidden_data": [{"kind": h.kind, "message": h.message} for h in outcome.hidden_data],
        "near_chance": {"town": v.town_near_chance, "street": v.street_near_chance},
        # "prescreen" (single-shot only) or "search" (also survived the
        # searching attacker). Never present a pass as "safe".
        "tested_against": outcome.tested_against,
        "timings_ms": outcome.timings_ms,
    }


def visitor(request: Request, trusted_proxies: int) -> str:
    """The address to count checks against: one per device, or per home network for IPv6."""
    ip = request.client.host if request.client else "?"
    if trusted_proxies > 0:
        # Each proxy adds the address it saw to the end; everything before ours can be made up.
        hops = [h.strip() for h in ",".join(request.headers.getlist("x-forwarded-for")).split(",") if h.strip()]
        if len(hops) >= trusted_proxies:
            ip = hops[-trusted_proxies]
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if addr.version == 6 and addr.ipv4_mapped is None:
        # One phone can use billions of addresses inside its own /64.
        return str(ipaddress.ip_network((addr, 64), strict=False))
    return str(addr.ipv4_mapped if addr.version == 6 else addr)


def create_app(
    settings: Settings | None = None,
    pipeline: CheckPipeline | None = None,
    fixer: FixPipeline | EditLoop | None = None,
    store: SupabaseStore | None = None,
    *,
    trap=None,
    accounts: SupabaseAccounts | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    calls = CallBudget(settings.gemini_daily_max, rest_s=UNPAID_REST_S)
    spend = SpendGuard(settings.daily_spend_limit_usd)
    if trap is None and settings.geoclip_trap:
        from .fix.trap import GeoClipTrap

        trap = GeoClipTrap(long_edge=settings.social_long_edge, quality=settings.social_jpeg_quality)
    pipeline = pipeline or build_pipeline(settings, calls, spend, trap=trap)
    if fixer is None and settings.server_fix:
        fixer = build_fixer(settings, pipeline, calls)
    counting: set[asyncio.Task] = set()  # results on their way into the statistics

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        await asyncio.wait({*counting, asyncio.create_task(budget.finish())}, timeout=STOP_S)

    app = FastAPI(title="Before You Post: pilot check server", docs_url=None, redoc_url=None, lifespan=lifespan)

    def client_key(request: Request) -> str:
        ip = visitor(request, settings.trusted_proxies)
        return hmac.new(settings.fingerprint_salt.encode(), ip.encode(), hashlib.sha256).hexdigest()

    # Before CORS, so that the app can read what these two answer.
    app.add_middleware(UploadLimit, max_photo=settings.max_upload_bytes, who=client_key)
    app.add_middleware(OurFault)
    origins = [o for o in os.environ.get("BYP_ALLOWED_ORIGINS", "").split(",") if o]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["POST", "GET"],
            allow_headers=["*"],
            expose_headers=["Retry-After"],
        )

    working: set[asyncio.Task] = set()  # streamed fixes in progress; the event loop alone may forget a task
    # Whether a photo can be fixed without a location. A guess attacker has nothing to compare then.
    anywhere = isinstance(fixer, EditLoop) and pipeline.searchable
    looks = settings.looks if settings.providers == "live" and settings.attack_mode == "decisions" else 1
    per_client = client_limiter(settings.checks_per_client_per_hour)
    per_photo = photo_limiter(settings.scored_checks_per_photo_per_week)
    if store is None and settings.supabase_url and settings.supabase_secret_key:
        store = SupabaseStore(
            url=settings.supabase_url,
            key=settings.supabase_secret_key,
            per_week=settings.scored_checks_per_photo_per_week,
        )
    # The weekly photo limit lives in Supabase when it's set up, else in this process's memory.
    photo_slots = store or MemoryPhotoSlots(per_photo)
    if store and settings.salt_follows_key:
        log.warning("no BYP_FINGERPRINT_SALT of our own: if SUPABASE_SECRET_KEY changes, all photos' weekly limits start again")
    counts = store or NoCounts()

    def count(v: Verdict, *, after_fix: bool) -> None:
        """Add a result to the statistics. No answer waits for the database to do it."""
        task = asyncio.create_task(counts.count(v.band.value, v.passed, after_fix=after_fix))
        counting.add(task)
        task.add_done_callback(counting.discard)

    budget = DailyBudget(calls, spend, store)
    app.state.settings = settings
    app.state.pipeline = pipeline
    app.state.spend = spend
    app.state.calls = calls
    app.state.per_photo = per_photo
    app.state.per_client = per_client

    @app.middleware("http")
    async def private_responses(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/v1/") or request.url.path == "/healthz":
            response.headers["Cache-Control"] = "private, no-store"
        return response

    async def verify_turnstile(token: str | None, request: Request) -> None:
        if not settings.turnstile_secret:
            return
        if not token or len(token) > TOKEN_MAX:
            raise HTTPException(403, "bot check required")
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                r = await c.post(
                    "https://challenges.cloudflare.com/turnstile/v0/siteverify",
                    data={"secret": settings.turnstile_secret, "response": token},
                )
            answer = r.json()
            if r.status_code == 200 and answer.get("success") is True:
                return
            why = set(answer.get("error-codes") or [f"status {r.status_code}"])
        except (httpx.HTTPError, ValueError, AttributeError, TypeError) as exc:
            why = {type(exc).__name__}
        if why <= {*BAD_TOKEN, "status 200"}:
            raise HTTPException(403, "bot check failed")
        # That says nothing about this visitor. Still no check without it.
        log.warning("the bot check gave no answer: %s", " ".join(sorted(map(str, why))))
        raise HTTPException(502, "the bot check isn't answering; please try again")

    def parse_common(
        lat: float | None, lon: float | None, mode: str, ocr_texts: str, consent: bool, age_18_plus: bool
    ) -> list[str]:
        if not consent:
            raise HTTPException(400, "consent is required before a photo leaves the phone")
        if not age_18_plus:
            raise HTTPException(403, "Before You Post is for adults (18+) only")
        if mode not in MODES:
            raise HTTPException(400, "mode must be photo or screenshot")
        if lat is None and lon is None:  # only /v1/fix gets this far without one
            if not anywhere:
                raise HTTPException(400, "this server needs a location")
        elif lat is None or lon is None or not valid_lat_lon(lat, lon):
            raise HTTPException(400, "invalid location")
        try:
            texts = json.loads(ocr_texts) if ocr_texts else []
            if not isinstance(texts, list) or not all(isinstance(t, str) for t in texts):
                raise ValueError
            "".join(texts).encode()  # fails on half a character ("\ud800"), which can't be sent on
        except (ValueError, RecursionError) as exc:  # also no JSON, a number too long, or lists nested too deep
            raise HTTPException(400, "ocr_texts must be a JSON array of strings") from exc
        if len(texts) > 60 or any(len(t) > 120 for t in texts):
            raise HTTPException(400, "too much OCR evidence")
        return texts

    async def admit(request: Request, token: str | None) -> None:
        await verify_turnstile(token, request)
        if not per_client.allow(client_key(request)):
            raise HTTPException(429, "too many checks from this device; try again later")

    def fingerprint(image_bytes: bytes) -> str:
        img = decode_safely(
            image_bytes, max_bytes=settings.max_upload_bytes, max_pixels=settings.max_pixels, long_edge=1024
        )
        if is_empty(img):  # no clue to find on it, so it would pass
            raise ImageRejected("nothing on this picture")
        return salted_fingerprint(img, settings.fingerprint_salt)

    def price(checks: int, *, deep: bool = False, extra_calls: int = 0, extra_usd: float = 0.0) -> tuple[float, int]:
        """What to set aside for a request, in dollars and in paid calls."""
        check_usd = CHECK_USD + (looks - 1) * EST_COST_PER_CALL_USD
        # A check looks for clues and asks Decisions once; a deep check can add two calls per step.
        return (
            check_usd * checks + (settings.search_max_cost_usd if deep else 0) + extra_usd,
            (looks + 1) * checks + extra_calls + (2 * settings.search_max_steps if deep else 0),
        )

    async def gate(
        request: Request,
        image_bytes: bytes,
        turnstile_token: str | None,
        *,
        checks: int = 1,
        scored: int = 1,
        deep: bool = False,
        extra_calls: int = 0,
        extra_usd: float = 0.0,
    ) -> tuple[Reservation, str]:
        """Limits for ``checks`` model checks, of which ``scored`` results are surely shown: those come off
        the photo's weekly allowance now. Also returns the photo's fingerprint, to ask for more later."""
        await admit(request, turnstile_token)
        estimate, paid_calls = price(checks, deep=deep, extra_calls=extra_calls, extra_usd=extra_usd)
        if not budget.has(estimate, paid_calls):
            raise HTTPException(503, TRY_LATER)
        fp = await asyncio.to_thread(fingerprint, image_bytes)
        # The money first: a check that can't be paid for must not use up one of the photo's results.
        reservation = await budget.reserve(estimate, paid_calls)
        if reservation is None:
            raise HTTPException(503, TRY_LATER)
        try:
            slot = await photo_slots.take(fp, scored) if scored else True
            if slot is None:  # never run without the limit
                raise HTTPException(502, "we couldn't look up the checks this photo has had; please try again")
            if not slot:
                raise HTTPException(429, "this photo has had its checks for this week")
        except BaseException:  # also a request that is called off
            reservation.settle()
            raise
        return reservation, fp

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, exc: RequestValidationError):
        # FastAPI's default response includes invalid form values verbatim.
        return JSONResponse(status_code=422, content={"detail": "invalid request"})

    @app.exception_handler(ImageRejected)
    async def _bad_image(_: Request, exc: ImageRejected):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    def out_of_checks() -> bool:
        """Whether a photo with a few signs would be turned away now: by the day's limits, or because our account
        can't pay."""
        return not budget.has(*price(2, extra_calls=2 + TYPICAL_EDITS, extra_usd=TYPICAL_EDITS * EST_COST_PER_EDIT_USD))

    def say_if_out(pending: Reservation, v: Verdict) -> None:
        """The day's limits or our money can end while a photo is being fixed. What came of it may stand if nothing is
        wrong with it. Otherwise "couldn't check" or "try a stronger level" would ask people to come back at once, and
        no photo gets a check for now."""
        if pending.unpaid and not (v.passed or not (v.scored or v.problems)):
            raise HTTPException(503, TRY_LATER)

    accounts_on = add_accounts(app, settings, client_key, accounts)

    @app.get("/healthz")
    async def healthz():
        return {
            "ok": True,
            "version": settings.version or None,
            "providers": settings.providers,
            "server_fix": fixer is not None,
            "anywhere": anywhere,
            "nano": settings.nano_edit
            and (settings.providers == "fake" or (settings.paid_providers and bool(settings.gemini_api_key))),
            "geo": trap is not None,
            "turnstile": bool(settings.turnstile_secret),
            "deep": pipeline.searcher is not None,
            "own_reader": bool(pipeline.finders),
            "accounts": accounts_on,
            "out_of_checks": out_of_checks(),
        }

    @app.post("/v1/enhance")
    async def enhance(
        request: Request,
        image: PhotoUpload,
        consent: bool = Form(False),
        consent_edit: bool = Form(False),
        age_18_plus: bool = Form(False),
        nano: bool = Form(False),
        box: str = Form(""),
        geo: bool = Form(False),
        turnstile_token: str | None = Form(None),
    ):
        """An edited JPEG only. No score and no caller-supplied prompt or location."""
        if not age_18_plus:
            raise HTTPException(403, "adults only")
        if not consent or not consent_edit:
            raise HTTPException(400, "separate editing consent required")
        if not (nano or geo):
            raise HTTPException(400, "choose an edit")
        if (nano and not settings.nano_edit) or (geo and trap is None):
            raise HTTPException(404, "requested edit unavailable")
        live = settings.providers == "live"
        if nano and live and not (settings.paid_providers and settings.gemini_api_key):
            raise HTTPException(503, "requested edit unavailable")
        try:
            region = target_box(box, settings.fix_max_area) if nano else None
        except ValueError:
            raise HTTPException(400, "invalid edit area") from None
        data = await image.read(settings.max_upload_bytes + 1)
        if not data.startswith(b"\xff\xd8") or len(data) > settings.max_upload_bytes:
            raise HTTPException(400, "expected a cleaned JPEG")
        await admit(request, turnstile_token)
        photo = decode_safely(
            data, max_bytes=settings.max_upload_bytes, max_pixels=min(2048**2, settings.max_pixels)
        )
        if max(photo.size) > 2048 or scan_hidden_data(data):
            raise HTTPException(400, "expected a cleaned JPEG")
        estimate = (settings.edit_cost_usd if nano and live else 0) + (settings.trap_cost_usd if geo else 0)
        if (nano and live and settings.edit_cost_usd <= 0) or (geo and settings.trap_cost_usd <= 0):
            raise HTTPException(503, TRY_LATER)
        paid_calls = 1 if nano and live else 0
        pending = await budget.reserve(estimate, paid_calls)
        if pending is None:
            raise HTTPException(503, TRY_LATER)
        # A flat price for this one non-scoring edit. Keep the charge
        # if the provider times out or the returned image fails verification.
        pending.settle(estimate)
        calls.take(paid_calls)
        try:
            # The original baseline for the trap is the exact on-phone export,
            # unless Nano Banana has already produced a different candidate.
            jpeg = data
            if region:
                editor = NanoBanana(settings) if live else OfflineEditor()
                photo = await edit_region(photo, region, editor)
                jpeg = encode_jpeg(photo, quality=95)
            if geo:
                jpeg = await asyncio.to_thread(trap.protect, jpeg)
                if not jpeg:
                    raise Unavailable()
        except Exception:  # noqa: BLE001 - third-party inference failures must stay private
            # Never forward a provider error, rejected output or an unverified image.
            raise HTTPException(503, "edit could not be verified") from None
        return Response(jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.post("/v1/check")
    async def check(
        request: Request,
        image: PhotoUpload,
        lat: float = Form(...),
        lon: float = Form(...),
        mode: str = Form("photo"),
        ocr_texts: str = Form(""),
        consent: bool = Form(False),
        age_18_plus: bool = Form(False),
        turnstile_token: str | None = Form(None),
        deep: bool = Form(False),
        geo: bool = Form(False),
    ):
        rid = uuid.uuid4().hex[:12]
        texts = parse_common(lat, lon, mode, ocr_texts, consent, age_18_plus)
        if deep and pipeline.searcher is None:
            raise HTTPException(400, "deep check is not enabled on this server")
        data = await image.read(settings.max_upload_bytes + 1)
        if geo and trap is None:
            raise HTTPException(503, "requested check unavailable")
        if geo and settings.trap_cost_usd <= 0:
            raise HTTPException(503, TRY_LATER)
        extra = settings.trap_cost_usd if geo else 0.0
        pending, _ = await gate(request, data, turnstile_token, deep=deep, extra_usd=extra)
        with paid_from(pending):
            pending.draw(extra)
            outcome = await pipeline.run(
                data, lat=lat, lon=lon, mode=mode, ocr_texts=texts, deep=deep, verify_geo=trap if geo else None
            )
        del data
        v = outcome.verdict
        log.info(
            "check rid=%s mode=%s band=%s passed=%s tested=%s attack=%s score=%s ms=%s usd=%.4f",
            rid,
            mode,
            v.band.value,
            v.passed,
            outcome.tested_against,
            outcome.attack_status.value,
            outcome.score_status.value if outcome.score_status else "none",
            outcome.timings_ms.get("total"),
            pending.spent,
        )
        say_if_out(pending, v)
        count(v, after_fix=False)
        return {"request_id": rid, **check_body(outcome)}

    @app.post("/v1/fix")
    async def fix(
        request: Request,
        image: PhotoUpload,
        lat: float | None = Form(None),
        lon: float | None = Form(None),
        mode: str = Form("photo"),
        consent: bool = Form(False),
        consent_original: bool = Form(False),
        age_18_plus: bool = Form(False),
        turnstile_token: str | None = Form(None),
        compare: bool = Form(False),
        level: str = Form("normal"),
        stream: bool = Form(False),
        visit: str = Form(""),
    ):
        """One photo end to end: find clues, fill them, attack the result.

        With ``stream`` the answer comes line by line: progress (``found`` with clue kinds and boxes,
        ``fixed`` per region, ``checking``, ``again`` before another round), then one ``result`` with the
        usual body. Progress never carries text, guesses or model words. The lines are NDJSON, or server-sent
        events for a client that accepts those.

        Without ``lat`` and ``lon`` the photo is fixed but not scored: "no_location" instead of a band. The
        same goes for a photo that has had its two results for the week ("no_checks_left").
        """
        if fixer is None:
            raise HTTPException(404, "fixing on the server is not enabled")
        rid = uuid.uuid4().hex[:12]
        parse_common(lat, lon, mode, "", consent, age_18_plus)
        if not consent_original:
            raise HTTPException(400, "separate consent is required to send an unfixed photo")
        data = await image.read(settings.max_upload_bytes + 1)
        compare = compare and lat is not None  # without a location there is no result to show
        # A before and after are about one place, so they count as one of the photo's weekly results. The edit
        # loop asks for it once it has one to show, so a photo is fixed whether or not it can still be scored.
        scored = 0 if anywhere else 1
        if level not in LEVELS:
            raise HTTPException(400, "level must be normal, strong or max")
        if visit and not VISIT.fullmatch(visit):
            raise HTTPException(400, "visit must be 32 hex digits")
        if isinstance(fixer, EditLoop):
            # A look for clues (which the "before" result shares), then a round of plan, edits, proofread and
            # check. Later rounds and retries come out of the same daily limits, call by call.
            deep = LEVELS[level].deep and pipeline.searcher is not None and not pipeline.searchable
            pending, fp = await gate(
                request,
                data,
                turnstile_token,
                checks=2,
                scored=scored,
                extra_calls=2 + TYPICAL_EDITS,
                extra_usd=TYPICAL_EDITS * EST_COST_PER_EDIT_USD,
                deep=deep,
            )
        else:
            # The photo as it came too, to compare.
            checks = (2 if compare else 1) + settings.fix_extra_rounds
            pending, fp = await gate(request, data, turnstile_token, checks=checks, scored=scored)

        async def claim() -> str:
            slot = await photo_slots.take(fp, 1)
            # The limit couldn't be asked about: never show a result without it.
            return "" if slot else NO_ANSWER if slot is None else NO_CHECKS_LEFT

        async def finish(data: bytes, on_event=None) -> dict:
            return await finish_fix(
                data,
                rid,
                pending,
                lat=lat,
                lon=lon,
                mode=mode,
                compare=compare,
                level=level,
                on_event=on_event,
                claim=claim if anywhere else None,
                visit=visit,
            )

        if stream and isinstance(fixer, EditLoop):
            queue: asyncio.Queue = asyncio.Queue()
            # Modal, where this runs, only promises to pass events on as they come. Anything else it may hold back
            # (https://modal.com/docs/guide/streaming-endpoints), and then every step reaches the app with the result.
            events = EVENTS in request.headers.get("accept", "")

            async def on_event(ev: dict) -> None:
                await queue.put(ev)

            async def work() -> None:
                try:
                    await queue.put({"type": "result", **(await finish(data, on_event))})
                except HTTPException as exc:
                    await queue.put({"type": "error", "status": exc.status_code, "detail": exc.detail})
                except Exception as exc:  # noqa: BLE001 - the stream must still end
                    log.warning("fix rid=%s error=%s", rid, place(exc))
                    await queue.put({"type": "error", "detail": OUR_FAULT})

            # Started here, not by the first read: a phone that hangs up before then must not leave
            # the money set aside for this fix locked up for the day.
            task = asyncio.create_task(work())
            working.add(task)
            task.add_done_callback(working.discard)

            async def lines():
                upcoming = asyncio.create_task(queue.get())
                try:
                    while True:
                        # The image model can be quiet for a minute. An empty line now and then keeps
                        # phones and proxies from giving up on the connection; readers skip it.
                        done, _ = await asyncio.wait({upcoming}, timeout=KEEP_ALIVE_S)
                        if not done:
                            yield "\n"
                            continue
                        ev = upcoming.result()
                        line = json.dumps(ev)
                        yield f"data: {line}\n\n" if events else line + "\n"
                        if ev["type"] in ("result", "error"):
                            break
                        upcoming = asyncio.create_task(queue.get())
                finally:
                    # The phone hung up: nobody will see the result, so don't pay for the rest.
                    upcoming.cancel()
                    task.cancel()

            return StreamingResponse(lines(), media_type=EVENTS if events else "application/x-ndjson")
        return await finish(data)

    async def finish_fix(
        data: bytes, rid: str, pending: Reservation, *, lat, lon, mode, compare, level, visit, on_event=None, claim=None
    ) -> dict:
        with paid_from(pending):
            if isinstance(fixer, EditLoop):
                out = await fixer.run(
                    data,
                    lat=lat,
                    lon=lon,
                    mode=mode,
                    compare=compare,
                    level=level,
                    on_event=on_event,
                    claim=claim,
                    visit=visit,
                )
            else:
                out = await fixer.run(data, lat=lat, lon=lon, mode=mode, compare=compare)
        del data
        v = out.after.verdict
        log.info(
            "fix rid=%s mode=%s unscored=%s band=%s passed=%s rounds=%s fixes=%s attack=%s stopped=%s ms=%s usd=%.4f",
            rid,
            mode,
            "-" if v.scored else v.reasons[0],
            v.band.value,
            v.passed,
            out.rounds,
            len(out.fixes),
            out.after.attack_status.value,
            out.stopped or "-",
            out.timings_ms.get("total"),
            pending.spent,
        )
        say_if_out(pending, v)
        if out.before is not None:
            count(out.before.verdict, after_fix=False)
        if v.scored or NO_ANSWER in v.reasons:  # the others weren't checks: "unknown" would look like a failure
            count(v, after_fix=True)
        return {
            "request_id": rid,
            "photo": "data:image/jpeg;base64," + base64.b64encode(out.photo).decode(),
            "hidden_data": [{"kind": h.kind, "message": h.message} for h in out.hidden_data],
            "fixes": [{"kind": f.kind, "box": f.box.as_list(), "action": f.action} for f in out.fixes],
            "not_fixed": [{"kind": n.kind, "box": n.box.as_list(), "reason": n.reason} for n in out.not_fixed],
            # The band before the fix counts as a second shown result, so only with compare.
            "before": {"band": out.before.verdict.band.value} if out.before and compare else None,
            "after": check_body(out.after),
            "timings_ms": out.timings_ms,
        }

    @app.post("/v1/score")
    async def score(
        request: Request,
        image: PhotoUpload,
        lat: float = Form(...),
        lon: float = Form(...),
        mode: str = Form("photo"),
        ocr_texts: str = Form(""),
        consent: bool = Form(False),
        age_18_plus: bool = Form(False),
        turnstile_token: str | None = Form(None),
    ):
        """Fast loop round between fixes: Decision 2 only, no attacker. Off unless BYP_SCORE_ENDPOINT=1."""
        if not settings.score_endpoint:
            raise HTTPException(404, "scoring alone is not enabled")
        texts = parse_common(lat, lon, mode, ocr_texts, consent, age_18_plus)
        data = await image.read(settings.max_upload_bytes + 1)
        await admit(request, turnstile_token)
        pending = await budget.reserve(0.001, 1)
        if pending is None:
            raise HTTPException(503, TRY_LATER)
        with paid_from(pending):
            result, _ = await pipeline.score_only(data, lat=lat, lon=lon, mode=mode, ocr_texts=texts)
        del data
        s = settings
        if result is None or result.status.value != "ok":
            return {"status": result.status.value if result else "unavailable", "near_chance": None, "checklist_hits": []}
        return {
            "status": "ok",
            "near_chance": {
                "town": result.town.near_chance(s.near_chance_multiple) if result.town else None,
                "street": result.street.near_chance(s.near_chance_multiple) if result.street else None,
            },
            "checklist_hits": sorted(q for q, p in result.checklist.items() if p >= s.checklist_yes_cutoff),
        }

    # The spot-the-edit test, for as long as a deploy comes with one (eval/spot_the_edit.py).
    spot_dir = os.environ.get("BYP_SPOT_DIR", "")
    if spot_dir and os.path.isfile(os.path.join(spot_dir, "pairs.json")):
        add_spot_test(app, Path(spot_dir), store, client_key)

    # The built web app (web/dist), served from the same address so one deploy gives a link to try.
    web_dir = os.environ.get("BYP_WEB_DIR", "")
    if web_dir and os.path.isdir(web_dir):
        from fastapi.staticfiles import StaticFiles

        class WebFiles(StaticFiles):
            async def get_response(self, path, scope):
                # Match the static host (web/public/_headers, which also says what they are for).
                response = await super().get_response(path, scope)
                policy = "frame-ancestors 'none'"
                if scope["path"].startswith("/assets/"):
                    policy += ", default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'"
                    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
                response.headers.update(
                    {
                        "Cross-Origin-Opener-Policy": "same-origin",
                        "Referrer-Policy": "no-referrer",
                        "X-Content-Type-Options": "nosniff",
                        "Content-Security-Policy": policy,
                        "Permissions-Policy": "camera=(self), geolocation=(self), microphone=()",
                    }
                )
                return response

        app.mount("/", WebFiles(directory=web_dir, html=True), name="web")

    return app


app = create_app()
