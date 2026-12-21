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
import json
import logging
import os
import uuid

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from .config import Settings, get_settings
from .fix.fill import default_filler, make_filler
from .fix.finders import make_finders
from .fix.edit_loop import LEVELS, MAX_EDIT_CALLS, EditLoop
from .fix.flow import FixPipeline
from .geo import valid_lat_lon
from .images import ImageRejected, decode_safely, salted_fingerprint
from .limits import CallBudget, SpendGuard, client_limiter, photo_limiter
from .store import MemoryPhotoSlots, NoCounts, SupabaseStore
from .osm import OsmClient
from .pipeline import CheckOutcome, CheckPipeline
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
from .providers.planner import DecisionPlanner, FakePlanner
from .providers.reader import FakeReader, GeminiReader
from .providers.gemini_flash import GeminiAttacker
from .providers.spotter import AttackSpotter, GeminiSpotter, SpotAttacker

log = logging.getLogger("byp")

MODES = {"photo", "screenshot"}
TRY_LATER = "We've used up today's checks. Please try again tomorrow."
# Rough worst case for one check (pre-screen ~2 cents; the searching
# attacker is capped separately by BYP_SEARCH_MAX_COST_USD).


def build_local_attacker(settings: Settings):
    if not settings.local_attacker:
        return None
    if settings.local_attacker == "geoclip":
        from .providers.geoclip import GeoClipAttacker

        return GeoClipAttacker()
    raise ValueError(f"unknown BYP_LOCAL_ATTACKER={settings.local_attacker!r}")


def build_spotter(settings: Settings) -> GeminiSpotter:
    return GeminiSpotter(api_key=settings.gemini_api_key, model=settings.spot_model, base_url=settings.gemini_base_url)


def build_pipeline(settings: Settings, calls: CallBudget | None = None) -> CheckPipeline:
    calls = calls or CallBudget(settings.gemini_daily_max)
    local = build_local_attacker(settings)
    if settings.providers == "live":
        if settings.attack_mode == "decisions":
            # No model guesses a location: the fast model only boxes and reads the clues.
            attacker = SpotAttacker(build_spotter(settings))
        else:
            attacker = GeminiAttacker(
                api_key=settings.gemini_api_key,
                model=settings.attack_model,
                base_url=settings.gemini_base_url,
            )
        scorer = DecisionScorer(
            api_key=settings.gemini_api_key,
            model=settings.decision_model,
            base_url=settings.gemini_base_url,
            send_store_false=settings.decisions_send_store_false,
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
            searcher = BudgetedAttacker(searcher, calls, calls=2 * settings.search_max_steps)
        return CheckPipeline(
            settings=settings,
            attacker=BudgetedAttacker(attacker, calls),
            scorer=BudgetedScorer(scorer, calls),
            osm=osm,
            searcher=searcher,
            local=local,
        )
    if settings.providers == "fake":
        return CheckPipeline(
            settings=settings,
            attacker=BudgetedAttacker(FakeAttacker(), calls),
            scorer=BudgetedScorer(FakeScorer(), calls),
            osm=FakeOsm(),
            local=local,
        )
    raise ValueError(f"unknown BYP_PROVIDERS={settings.providers!r}")


def build_fixer(settings: Settings, pipeline: CheckPipeline, calls: CallBudget | None = None) -> FixPipeline | EditLoop:
    fake = settings.providers == "fake"
    if settings.fix_engine == "edit":
        calls = calls or CallBudget(settings.gemini_daily_max)
        if fake:
            planner, editor, reader = FakePlanner(), FakeEditor(), FakeReader()
            spotter = AttackSpotter(pipeline.attacker)
        else:
            spotter = BudgetedSpotter(build_spotter(settings), calls)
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
            )
            reader = GeminiReader(
                api_key=settings.gemini_api_key, model=settings.attack_model, base_url=settings.gemini_base_url
            )
        return EditLoop(
            settings=settings,
            check=pipeline,
            planner=BudgetedPlanner(planner, calls),
            editor=BudgetedEditor(editor, calls),
            reader=BudgetedReader(reader, calls),
            spotter=spotter,
            finders=make_finders(settings.finders) if settings.finders else [],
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
            for c in v.clues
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


def create_app(
    settings: Settings | None = None,
    pipeline: CheckPipeline | None = None,
    fixer: FixPipeline | None = None,
    store: SupabaseStore | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    calls = CallBudget(settings.gemini_daily_max)
    pipeline = pipeline or build_pipeline(settings, calls)
    if fixer is None and settings.server_fix:
        fixer = build_fixer(settings, pipeline, calls)
    app = FastAPI(title="Before You Post: pilot check server", docs_url=None, redoc_url=None)

    origins = [o for o in os.environ.get("BYP_ALLOWED_ORIGINS", "").split(",") if o]
    if origins:
        app.add_middleware(
            CORSMiddleware, allow_origins=origins, allow_methods=["POST", "GET"], allow_headers=["*"]
        )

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
    counts = store or NoCounts()
    spend = SpendGuard(settings.daily_spend_limit_usd)
    app.state.settings = settings
    app.state.pipeline = pipeline
    app.state.spend = spend
    app.state.calls = calls
    app.state.per_photo = per_photo
    app.state.per_client = per_client

    def client_key(request: Request) -> str:
        fwd = request.headers.get("x-forwarded-for", "")
        ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "?")
        return hmac.new(settings.fingerprint_salt.encode(), ip.encode(), hashlib.sha256).hexdigest()

    async def verify_turnstile(token: str | None, request: Request) -> None:
        if not settings.turnstile_secret:
            return
        if not token:
            raise HTTPException(403, "bot check required")
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.post(
                "https://challenges.cloudflare.com/turnstile/v0/siteverify",
                data={"secret": settings.turnstile_secret, "response": token},
            )
        if r.status_code != 200 or not r.json().get("success"):
            raise HTTPException(403, "bot check failed")

    def parse_common(lat: float, lon: float, mode: str, ocr_texts: str, consent: bool, age_18_plus: bool) -> list[str]:
        if not consent:
            raise HTTPException(400, "consent is required before a photo leaves the phone")
        if not age_18_plus:
            raise HTTPException(403, "Before You Post is for adults (18+) only")
        if mode not in MODES:
            raise HTTPException(400, "mode must be photo or screenshot")
        if not valid_lat_lon(lat, lon):
            raise HTTPException(400, "invalid location")
        try:
            texts = json.loads(ocr_texts) if ocr_texts else []
        except json.JSONDecodeError as exc:
            raise HTTPException(400, "ocr_texts must be a JSON array of strings") from exc
        if not isinstance(texts, list) or not all(isinstance(t, str) for t in texts):
            raise HTTPException(400, "ocr_texts must be a JSON array of strings")
        return texts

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
    ) -> None:
        """Limits for ``checks`` model checks, of which ``scored`` results are shown."""
        await verify_turnstile(turnstile_token, request)
        if not per_client.allow(client_key(request)):
            raise HTTPException(429, "too many checks from this device; try again later")
        if not spend.can_spend(0.02 * checks + extra_usd + (settings.search_max_cost_usd if deep else 0)):
            raise HTTPException(503, TRY_LATER)
        # Two model calls a check; a deep check can add two per step.
        if calls.left() < 2 * checks + extra_calls + (2 * settings.search_max_steps if deep else 0):
            raise HTTPException(503, TRY_LATER)
        img = decode_safely(
            image_bytes, max_bytes=settings.max_upload_bytes, max_pixels=settings.max_pixels
        )
        slot = await photo_slots.take(salted_fingerprint(img, settings.fingerprint_salt), scored)
        if slot is None:
            raise HTTPException(503, TRY_LATER)  # the limit couldn't be checked: never run without it
        if not slot:
            raise HTTPException(429, "this photo has had its checks for this week")

    @app.exception_handler(ImageRejected)
    async def _bad_image(_: Request, exc: ImageRejected):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/healthz")
    async def healthz():
        return {"ok": True, "providers": settings.providers}

    @app.post("/v1/check")
    async def check(
        request: Request,
        image: UploadFile = File(...),
        lat: float = Form(...),
        lon: float = Form(...),
        mode: str = Form("photo"),
        ocr_texts: str = Form(""),
        consent: bool = Form(False),
        age_18_plus: bool = Form(False),
        turnstile_token: str | None = Form(None),
        deep: bool = Form(False),
    ):
        rid = uuid.uuid4().hex[:12]
        texts = parse_common(lat, lon, mode, ocr_texts, consent, age_18_plus)
        if deep and pipeline.searcher is None:
            raise HTTPException(400, "deep check is not enabled on this server")
        data = await image.read(settings.max_upload_bytes + 1)
        await gate(request, data, turnstile_token, deep=deep)
        outcome = await pipeline.run(data, lat=lat, lon=lon, mode=mode, ocr_texts=texts, deep=deep)
        del data
        spend.record(outcome.cost_usd)
        v = outcome.verdict
        log.info(
            "check rid=%s mode=%s band=%s passed=%s tested=%s attack=%s score=%s ms=%s",
            rid,
            mode,
            v.band.value,
            v.passed,
            outcome.tested_against,
            outcome.attack_status.value,
            outcome.score_status.value if outcome.score_status else "none",
            outcome.timings_ms.get("total"),
        )
        await counts.count(v.band.value, v.passed, after_fix=False)
        return {"request_id": rid, **check_body(outcome)}

    @app.post("/v1/fix")
    async def fix(
        request: Request,
        image: UploadFile = File(...),
        lat: float = Form(...),
        lon: float = Form(...),
        mode: str = Form("photo"),
        consent: bool = Form(False),
        consent_original: bool = Form(False),
        age_18_plus: bool = Form(False),
        turnstile_token: str | None = Form(None),
        compare: bool = Form(False),
        level: str = Form("normal"),
        stream: bool = Form(False),
    ):
        """One photo end to end: find clues, fill them, attack the result.

        With ``stream`` the answer is NDJSON: progress lines (``found`` with clue kinds and boxes,
        ``fixed`` per region, ``checking``), then one ``result`` line with the usual body. Progress
        never carries text, guesses or model words.
        """
        if fixer is None:
            raise HTTPException(404, "fixing on the server is not enabled")
        rid = uuid.uuid4().hex[:12]
        parse_common(lat, lon, mode, "", consent, age_18_plus)
        if not consent_original:
            raise HTTPException(400, "separate consent is required to send an unfixed photo")
        data = await image.read(settings.max_upload_bytes + 1)
        # Comparing shows two results for one photo, so it uses both weekly checks.
        shown = 2 if compare else 1
        if level not in LEVELS:
            raise HTTPException(400, "level must be normal, strong or max")
        if isinstance(fixer, EditLoop):
            # A fast clue spot, then up to 1 + extra rounds of: plan, edits in parallel (stand-ins and
            # scene edits on the photo, plain signs for the checked twin, re-wipes), proofread, check.
            lv = LEVELS[level]
            edit_rounds = 1 + (settings.fix_extra_rounds if lv.extra_rounds is None else lv.extra_rounds)
            deep = lv.deep and pipeline.searcher is not None
            await gate(
                request,
                data,
                turnstile_token,
                checks=(1 if compare else 0) + edit_rounds,
                scored=shown,
                extra_calls=1 + edit_rounds * (2 + 3 * MAX_EDIT_CALLS)
                + (2 * settings.search_max_steps * (edit_rounds - 1) if deep else 0),
                # Usually two to five crop edits a round; the cap is a bound, not the typical cost.
                extra_usd=edit_rounds * 2 * MAX_EDIT_CALLS * EST_COST_PER_EDIT_USD
                + (settings.search_max_cost_usd * (edit_rounds - 1) if deep else 0),
                deep=deep,
            )
        else:
            await gate(
                request, data, turnstile_token, checks=shown + settings.fix_extra_rounds, scored=shown
            )
        async def finish(data: bytes, on_event=None) -> dict:
            return await finish_fix(
                data, rid, lat=lat, lon=lon, mode=mode, compare=compare, level=level, on_event=on_event
            )

        if stream and isinstance(fixer, EditLoop):
            queue: asyncio.Queue = asyncio.Queue()

            async def on_event(ev: dict) -> None:
                await queue.put(ev)

            async def work() -> None:
                try:
                    await queue.put({"type": "result", **(await finish(data, on_event))})
                except Exception as exc:  # noqa: BLE001 - the stream must still end
                    log.warning("fix rid=%s error=%s", rid, type(exc).__name__)
                    await queue.put({"type": "error", "detail": TRY_LATER})

            async def lines():
                task = asyncio.create_task(work())
                try:
                    while True:
                        ev = await queue.get()
                        yield json.dumps(ev) + "\n"
                        if ev["type"] in ("result", "error"):
                            break
                finally:
                    await task

            return StreamingResponse(lines(), media_type="application/x-ndjson")
        return await finish(data)

    async def finish_fix(data: bytes, rid: str, *, lat, lon, mode, compare, level, on_event=None) -> dict:
        if isinstance(fixer, EditLoop):
            out = await fixer.run(data, lat=lat, lon=lon, mode=mode, compare=compare, level=level, on_event=on_event)
        else:
            out = await fixer.run(data, lat=lat, lon=lon, mode=mode, compare=compare)
        del data
        spend.record(out.cost_usd)
        log.info(
            "fix rid=%s mode=%s band=%s passed=%s rounds=%s fixes=%s attack=%s stopped=%s ms=%s",
            rid,
            mode,
            out.after.verdict.band.value,
            out.after.verdict.passed,
            out.rounds,
            len(out.fixes),
            out.after.attack_status.value,
            out.stopped or "-",
            out.timings_ms.get("total"),
        )
        if out.before is not None:
            await counts.count(out.before.verdict.band.value, out.before.verdict.passed, after_fix=False)
        await counts.count(out.after.verdict.band.value, out.after.verdict.passed, after_fix=True)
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
        image: UploadFile = File(...),
        lat: float = Form(...),
        lon: float = Form(...),
        mode: str = Form("photo"),
        ocr_texts: str = Form(""),
        consent: bool = Form(False),
        age_18_plus: bool = Form(False),
        turnstile_token: str | None = Form(None),
    ):
        """Fast loop round between fixes: Decision 2 only, no attacker."""
        texts = parse_common(lat, lon, mode, ocr_texts, consent, age_18_plus)
        data = await image.read(settings.max_upload_bytes + 1)
        await verify_turnstile(turnstile_token, request)
        if not per_client.allow(client_key(request)):
            raise HTTPException(429, "too many checks from this device; try again later")
        if not spend.can_spend(0.001) or calls.left() < 1:
            raise HTTPException(503, TRY_LATER)
        result, cost = await pipeline.score_only(data, lat=lat, lon=lon, mode=mode, ocr_texts=texts)
        del data
        spend.record(cost)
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

    # The built web app (web/dist), served from the same address so one deploy gives a link to try.
    web_dir = os.environ.get("BYP_WEB_DIR", "")
    if web_dir and os.path.isdir(web_dir):
        from fastapi.staticfiles import StaticFiles

        app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")

    return app


app = create_app()
