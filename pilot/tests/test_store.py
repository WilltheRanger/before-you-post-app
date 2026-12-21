"""Supabase store: weekly photo limit and daily counts, offline with a mock PostgREST."""

import json

import httpx
from fastapi.testclient import TestClient

from byp.app import create_app
from byp.config import Settings
from byp.store import SupabaseStore

from .conftest import make_jpeg

FORM = {"lat": "10.0001", "lon": "-140.3102", "consent": "true", "age_18_plus": "true"}
FP = "a" * 64


class FakeRest:
    """Behaves like take_photo_slot/count_check over PostgREST."""

    def __init__(self, down: bool = False):
        self.slots: dict[str, int] = {}
        self.counts: dict[tuple, int] = {}
        self.calls: list[tuple[str, dict, dict]] = []
        self.down = down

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
    # Only the fingerprint and counts go out: no photo, location or model text.
    sent = json.dumps([b for _, b, _ in rest.calls])
    assert "10.0001" not in sent and "140.31" not in sent and set(json.loads(sent)[0]) == {"p_fp", "p_limit"}


def test_check_is_refused_when_the_limit_cannot_be_checked():
    c = app_with(FakeRest(down=True))
    assert post(c, make_jpeg((20, 40, 220))).status_code == 503


def test_settings_turn_supabase_on_only_with_both_vars(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    s = Settings(providers="fake", server_fix=False)
    assert s.supabase_url == "" and s.supabase_secret_key == ""
    c = TestClient(create_app(s))
    img = make_jpeg((20, 40, 220))
    assert [post(c, img).status_code for _ in range(3)] == [200, 200, 429]  # in-memory limiter
