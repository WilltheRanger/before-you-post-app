"""Logging in with an emailed code, offline with a mock Supabase."""

import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from byp.accounts import Sessions, SupabaseAccounts
from byp.app import create_app
from byp.config import Settings

UID = "11111111-2222-4333-8444-555555555555"
ANA = "ana@example.com"
KEY = "test-secret-key"
GOOD = "123456"


class FakeSupabase:
    """Behaves like Supabase Auth and take_login_slot. Every email gets the same code."""

    def __init__(self):
        self.slots: dict[str, int] = {}
        self.sent: list[dict] = []
        self.users: dict[str, dict] = {}
        self.calls: list[httpx.Request] = []
        self.broken: dict[str, httpx.Response] = {}  # path ending -> what it answers instead

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(req)
        path = req.url.path
        for end, answer in self.broken.items():
            if path.endswith(end):
                return answer
        body = json.loads(req.content) if req.content else {}
        if path == "/rest/v1/rpc/take_login_slot":
            used = self.slots.get(body["p_key"], 0)
            if used >= body["p_limit"]:
                return httpx.Response(200, json=False)
            self.slots[body["p_key"]] = used + 1
            return httpx.Response(200, json=True)
        if path == "/auth/v1/otp":
            self.sent.append(body)
            self.users.setdefault(body["email"], {"id": UID, "email": body["email"], "app_metadata": {"provider": "email"}})
            return httpx.Response(200, json={})
        if path == "/auth/v1/verify":
            if body["token"] != GOOD or body["email"] not in self.users:
                return httpx.Response(403, json={"code": 403, "error_code": "otp_expired", "msg": "expired"})
            return httpx.Response(200, json={"access_token": "theirs", "user": self.users[body["email"]]})
        if path == f"/auth/v1/admin/users/{UID}":
            user = next((u for u in self.users.values() if u["id"] == UID), None)
            if user is None:
                return httpx.Response(404, json={})
            if req.method == "DELETE":
                del self.users[user["email"]]
                return httpx.Response(200, json={})
            user["app_metadata"] |= body["app_metadata"]
            return httpx.Response(200, json=user)
        return httpx.Response(500)


@pytest.fixture
def supabase():
    return FakeSupabase()


def site(supabase, **settings) -> TestClient:
    chosen = {"providers": "fake", "accounts": True, "supabase_url": "https://proj.supabase.test", "supabase_secret_key": KEY}
    accounts = SupabaseAccounts(
        url="https://proj.supabase.test", key=KEY, client=httpx.AsyncClient(transport=httpx.MockTransport(supabase))
    )
    return TestClient(create_app(Settings(**chosen | settings), accounts=accounts))


def log_in(app, email=ANA, code=GOOD):
    return app.post("/v1/login", json={"email": email, "code": code})


def bearer(answer):
    return {"Authorization": f"Bearer {answer.json()['session']}"}


def test_a_new_person_gets_a_code_says_they_are_an_adult_and_is_in(supabase):
    app = site(supabase)
    assert app.get("/healthz").json()["accounts"] is True
    assert app.post("/v1/login/code", json={"email": " Ana@Example.com "}).json() == {"sent": True}
    assert supabase.sent == [{"email": ANA, "create_user": True}]
    first = log_in(app)
    assert first.json()["status"] == "new"
    made = app.post("/v1/account", json={"age_18_plus": True}, headers=bearer(first))
    assert made.json()["status"] == "ok"
    assert log_in(app).json()["status"] == "ok"
    # What the app gets says nothing about the person or Supabase.
    assert set(made.json()) == {"status", "session", "ends"}
    assert ANA not in made.text and "theirs" not in first.text
    assert made.headers["cache-control"] == "private, no-store"


def test_nobody_gets_an_account_without_saying_they_are_an_adult(supabase):
    app = site(supabase)
    app.post("/v1/login/code", json={"email": ANA})
    first = log_in(app)
    for said in ({}, {"age_18_plus": False}):
        assert app.post("/v1/account", json=said, headers=bearer(first)).status_code == 403
    assert log_in(app).json()["status"] == "new"
    # and what they hold until then opens nothing else
    assert app.post("/v1/account/delete", headers=bearer(first)).status_code == 401


def test_a_wrong_code_and_an_unknown_address_look_the_same(supabase):
    app = site(supabase)
    app.post("/v1/login/code", json={"email": ANA})
    wrong, unknown = log_in(app, code="000000"), log_in(app, email="bo@example.com")
    assert wrong.status_code == unknown.status_code == 200
    assert wrong.json() == unknown.json() == {"status": "wrong"}


def test_codes_and_tries_run_out_for_an_address_and_for_a_device(supabase):
    app = site(supabase, login_codes_per_email_per_hour=2, login_codes_per_device_per_hour=3, login_tries_per_email_per_hour=2)
    ask = lambda email: app.post("/v1/login/code", json={"email": email}).status_code  # noqa: E731
    assert [ask(ANA), ask(ANA.upper()), ask(ANA)] == [200, 200, 429]
    assert ask("bo@example.com") == 429  # the device's third was the refused one
    assert len(supabase.sent) == 2
    assert [log_in(app, code="000000").status_code for _ in range(2)] == [200, 200]
    assert log_in(app).status_code == 429  # even the right code, once the tries are gone


def test_the_whole_site_has_a_daily_limit_on_emails(supabase):
    app = site(supabase, login_codes_per_day=2)
    codes = [app.post("/v1/login/code", json={"email": f"p{i}@example.com"}).status_code for i in range(3)]
    assert codes == [200, 200, 429]


def test_the_limits_never_see_an_address(supabase):
    app = site(supabase)
    app.post("/v1/login/code", json={"email": ANA})
    log_in(app)
    asked = [r.content.decode() for r in supabase.calls if r.url.path.endswith("take_login_slot")]
    assert len(asked) == 5
    assert not any("ana" in a or "testclient" in a for a in asked)
    assert all(len(k) == 64 for k in supabase.slots) and len(supabase.slots) == 5


@pytest.mark.parametrize("answer", [httpx.Response(500), httpx.Response(404, json={}), httpx.Response(200, json=None)])
def test_without_the_limits_nobody_gets_in(supabase, answer):
    app = site(supabase)
    supabase.broken["take_login_slot"] = answer
    assert app.post("/v1/login/code", json={"email": ANA}).status_code in (429, 503)
    assert log_in(app).status_code in (429, 503)
    assert supabase.sent == [] and not any(r.url.path.startswith("/auth") for r in supabase.calls)


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(401, json={"message": "Invalid API key"}),
        httpx.Response(500, text="oops"),
        httpx.Response(200, json={}),
        httpx.Response(200, json={"user": {"id": UID, "email": "someone@else.com", "app_metadata": {"age_18_plus": True}}}),
        httpx.Response(200, json={"user": {"id": "../settings", "email": ANA}}),
    ],
)
def test_an_odd_answer_is_never_a_login(supabase, answer):
    app = site(supabase)
    supabase.broken["/verify"] = answer
    said = log_in(app)
    assert said.status_code == 503 and "session" not in said.text


def test_an_email_that_could_not_be_sent_is_not_called_sent(supabase):
    app = site(supabase)
    for answer, status in ((httpx.Response(429, json={}), 429), (httpx.Response(500, json={"msg": ANA}), 503)):
        supabase.broken["/otp"] = answer
        said = app.post("/v1/login/code", json={"email": ANA})
        assert said.status_code == status and ANA not in said.text


def test_deleting_an_account_needs_its_own_session_and_removes_the_address(supabase):
    app = site(supabase)
    app.post("/v1/login/code", json={"email": ANA})
    me = bearer(app.post("/v1/account", json={"age_18_plus": True}, headers=bearer(log_in(app))))
    for headers in ({}, {"Authorization": "Bearer "}, {"Authorization": me["Authorization"][:-1] + "x"}):
        assert app.post("/v1/account/delete", headers=headers).status_code == 401
    assert ANA in supabase.users
    assert app.post("/v1/account/delete", headers=me).json() == {"deleted": True}
    assert supabase.users == {}
    assert app.post("/v1/account/delete", headers=me).json() == {"deleted": True}  # a second tap


def test_a_session_ends_and_cannot_be_made_up():
    now = [1000.0]
    ours = Sessions(KEY, clock=lambda: now[0])
    token = ours.make(UID, "account", 60)["session"]
    assert ours.read(token, "account") == UID
    assert ours.read(token, "finish") is None
    assert Sessions("another", clock=lambda: now[0]).read(token, "account") is None
    payload, signature = token.split(".")
    for bad in ("", ".", token + "0", f"{payload}A.{signature}", f"é.{signature}"):
        assert ours.read(bad, "account") is None
    now[0] += 61
    assert ours.read(token, "account") is None


@pytest.mark.parametrize("email", ["", "ana", "ana@", "ana@example", "a b@example.com", "a@example.com\nBcc: b@example.com", "a@x.com,b@x.com", "a" * 250 + "@x.com"])
def test_only_one_real_address_gets_through(supabase, email):
    assert site(supabase).post("/v1/login/code", json={"email": email}).status_code in (400, 422)
    assert supabase.calls == []


def test_a_code_is_six_digits(supabase):
    app = site(supabase)
    for code in ("12345", "1234567", "12345a", "１２３４５６", ""):
        said = log_in(app, code=code)
        assert said.status_code == 422 and said.json() == {"detail": "invalid request"}
    assert supabase.calls == []


def test_nothing_about_the_person_is_logged(supabase, caplog):
    app = site(supabase)
    with caplog.at_level(logging.DEBUG, logger="byp"):
        app.post("/v1/login/code", json={"email": ANA})
        log_in(app)
        supabase.broken["/verify"] = httpx.Response(500, text=ANA)
        log_in(app)
    said = "\n".join(r.getMessage() for r in caplog.records if r.name == "byp")
    assert "status=500" in said
    assert ANA not in said and GOOD not in said


@pytest.mark.parametrize("off", [{"accounts": False}, {"supabase_url": ""}, {"supabase_secret_key": ""}])
def test_accounts_are_off_until_everything_is_set_up(supabase, off):
    app = site(supabase, **off)
    assert app.get("/healthz").json()["accounts"] is False
    assert app.post("/v1/login/code", json={"email": ANA}).status_code in (404, 405)
