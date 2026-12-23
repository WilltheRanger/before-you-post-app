"""Supabase store: weekly photo limit, daily counts and totals, offline with a mock PostgREST."""

import asyncio
import json
import re
from datetime import date
from pathlib import Path
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient

from byp.accounts import SupabaseAccounts
from byp.app import create_app
from byp.config import Settings
from byp.store import SupabaseStore

from .conftest import make_jpeg

FORM = {"lat": "10.0001", "lon": "-140.3102", "consent": "true", "age_18_plus": "true"}
FP = "a" * 64
MIGRATIONS = sorted((Path(__file__).resolve().parents[1] / "supabase" / "migrations").glob("*.sql"))


class FakeRest:
    """Behaves like take_photo_slot/count_check/note_daily_use over PostgREST. Without ``daily_use``: a
    database that the last of them hasn't been added to yet."""

    def __init__(self, down: bool = False, daily_use: bool = True):
        self.slots: dict[str, int] = {}
        self.counts: dict[tuple, int] = {}
        self.use: dict[tuple[str, str], tuple[int, float]] = {}  # (day, run): calls and dollars
        self.calls: list[tuple[str, dict, dict]] = []
        self.down, self.daily_use = down, daily_use

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if self.down:
            return httpx.Response(503)
        body = json.loads(req.content)
        fn = req.url.path.rsplit("/", 1)[-1]
        self.calls.append((fn, body, dict(req.headers)))
        if fn == "take_photo_slot":
            used = self.slots.get(body["p_fp"], 0)
            if used >= body["p_limit"]:
                return httpx.Response(200, json=False)
            self.slots[body["p_fp"]] = used + 1
            return httpx.Response(200, json=True)
        if fn == "count_check":
            key = (body["p_band"], body["p_passed"], body["p_after_fix"])
            self.counts[key] = self.counts.get(key, 0) + 1
            return httpx.Response(204)
        if fn == "note_daily_use" and self.daily_use:
            self.use[body["p_day"], body["p_run"]] = body["p_calls"], body["p_usd"]
            others = [v for (day, run), v in self.use.items() if day == body["p_day"] and run != body["p_run"]]
            return httpx.Response(200, json=[{"calls": sum(c for c, _ in others), "usd": sum(u for _, u in others)}])
        return httpx.Response(404)


def store(rest: FakeRest, per_week: int = 2) -> SupabaseStore:
    return SupabaseStore(
        url="https://proj.supabase.test", key="sk", per_week=per_week, client=httpx.AsyncClient(transport=httpx.MockTransport(rest))
    )


async def test_two_scored_checks_a_week_then_refused():
    rest = FakeRest()
    st = store(rest)
    assert await st.take(FP, 1) and await st.take(FP, 1)
    assert await st.take(FP, 1) is False
    fn, body, headers = rest.calls[0]
    assert fn == "take_photo_slot" and body == {"p_fp": FP, "p_limit": 2}
    assert headers["apikey"] == "sk" and headers["authorization"] == "Bearer sk"


async def test_a_comparison_takes_both_slots_or_none():
    rest = FakeRest()
    st = store(rest)
    assert await st.take(FP, 1)
    assert await st.take(FP, 2) is False  # only one left: the first slot needs room for the second
    assert rest.slots[FP] == 1
    assert await st.take("b" * 64, 2) and rest.slots["b" * 64] == 2


async def test_store_down_is_none_never_a_yes():
    assert await store(FakeRest(down=True)).take(FP, 1) is None


async def test_counts_never_send_a_pass_that_isnt_far():
    rest = FakeRest()
    st = store(rest)
    await st.count("far", True, False)
    await st.count("town", True, True)  # can't happen, but must not be sent as a pass
    await st.count("nonsense", True, True)
    assert rest.counts == {("far", True, False): 1, ("town", False, True): 1}


def app_with(rest: FakeRest, **overrides) -> TestClient:
    s = Settings(providers="fake", server_fix=False, **overrides)
    return TestClient(create_app(s, store=store(rest, s.scored_checks_per_photo_per_week)))


def post(c, img):
    return c.post("/v1/check", files={"image": ("p.jpg", img, "image/jpeg")}, data=FORM)


def test_check_uses_supabase_for_the_photo_limit_and_counts():
    rest = FakeRest()
    c = app_with(rest)
    img = make_jpeg((20, 40, 220))
    assert post(c, img).status_code == 200
    assert post(c, img).status_code == 200
    assert post(c, img).status_code == 429
    assert sum(rest.counts.values()) == 2
    # Only the fingerprint, counts and the day's totals go out: no photo, location or model text.
    sent = json.dumps([b for _, b, _ in rest.calls])
    assert "10.0001" not in sent and "140.31" not in sent
    assert {fn: set(body) for fn, body, _ in rest.calls} == {
        "note_daily_use": {"p_day", "p_run", "p_calls", "p_usd"},
        "take_photo_slot": {"p_fp", "p_limit"},
        "count_check": {"p_band", "p_passed", "p_after_fix"},
    }


def test_check_is_refused_when_the_limit_cannot_be_checked():
    c = app_with(FakeRest(down=True))
    assert post(c, make_jpeg((20, 40, 220))).status_code == 502


def slow_to_count(rest: FakeRest, wait):
    """The same database, but it takes its time over the statistics."""

    async def answer(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/count_check"):
            await wait()
        return rest(req)

    return answer


@pytest.mark.parametrize(
    ("path", "form", "counted"),
    [("/v1/check", {}, 1), ("/v1/fix", {"compare": "true"}, 2), ("/v1/fix", {"compare": "true", "stream": "true"}, 2)],
)
async def test_the_answer_does_not_wait_for_the_statistics(path, form, counted):
    rest, well = FakeRest(), asyncio.Event()
    app = create_app(Settings(providers="fake"), store=store(slow_to_count(rest, well.wait)))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://x") as c:
        files, data = {"image": make_jpeg((220, 30, 30))}, {**FORM, "consent_original": "true", **form}
        r = await asyncio.wait_for(c.post(path, files=files, data=data), 20)
    assert r.status_code == 200 and '"error"' not in r.text and rest.counts == {}
    well.set()
    async with asyncio.timeout(5):
        while sum(rest.counts.values()) < counted:
            await asyncio.sleep(0.01)


def test_a_server_that_stops_writes_its_statistics_down_first():
    rest = FakeRest()
    s = Settings(providers="fake", server_fix=False)
    with TestClient(create_app(s, store=store(slow_to_count(rest, lambda: asyncio.sleep(0.3))))) as c:
        assert post(c, make_jpeg((20, 40, 220))).status_code == 200
    assert sum(rest.counts.values()) == 1


@pytest.mark.parametrize(("salt", "lines"), [("", 1), ("change-me", 1), ("our own", 0)])
def test_a_server_without_its_own_salt_says_what_a_new_key_does(salt, lines, caplog):
    keys = {"gemini_api_key": "k", "supabase_secret_key": "hush", "fingerprint_salt": salt}
    live = Settings(providers="live", server_fix=False, finders="", **keys)
    create_app(live, store=store(FakeRest()))
    said = [m for m in caplog.messages if "BYP_FINGERPRINT_SALT" in m and "weekly limits start again" in m]
    assert len(said) == lines
    assert "hush" not in caplog.text and live.fingerprint_salt not in caplog.text


def test_settings_turn_supabase_on_only_with_both_vars(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    s = Settings(providers="fake", server_fix=False)
    assert s.supabase_url == "" and s.supabase_secret_key == ""
    c = TestClient(create_app(s))
    img = make_jpeg((20, 40, 220))
    assert [post(c, img).status_code for _ in range(3)] == [200, 200, 429]  # in-memory limiter


# No database runs in the tests, so these two read the migrations.


async def test_every_call_gives_what_its_function_in_the_migrations_takes():
    sql = "\n".join(p.read_text(encoding="utf-8") for p in MIGRATIONS)
    takes = {fn: set(re.findall(r"\bp_\w+", args)) for fn, args in re.findall(r"create function public\.(\w+)\((.*)\)\n", sql)}
    rest = FakeRest()
    st, http = store(rest), httpx.AsyncClient(transport=httpx.MockTransport(rest))
    await st.take(FP, 1)
    await st.count("far", True, False)
    await st.note_daily_use(UUID(int=1), date(2026, 12, 28), 6, 0.05)
    await st.save_picks(UUID(int=1), [])
    try:
        await SupabaseAccounts(url="https://proj.supabase.test", key="sk", client=http).take_slot("key", 5, 3600)
    except Exception:  # noqa: BLE001 - this stand-in has no login limits; only what was asked matters
        pass
    assert {fn: set(body) for fn, body, _ in rest.calls} == takes


def test_only_the_server_can_use_what_the_migrations_make():
    for path in MIGRATIONS:
        sql = path.read_text(encoding="utf-8")
        for table in re.findall(r"create table (public\.\w+)", sql):
            assert f"alter table {table} enable row level security" in sql and f"revoke all on table {table} from anon, authenticated" in sql
        for fn in re.findall(r"create function (public\.\w+)\(", sql):
            assert re.search(rf"revoke execute on function {fn}\(.*\) from public, anon, authenticated;", sql), fn
            assert re.search(rf"grant execute on function {fn}\(.*\) to service_role;", sql), fn
