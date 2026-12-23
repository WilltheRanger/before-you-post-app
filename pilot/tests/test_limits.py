"""Who a check counts against, and what happens to the money set aside for it. Fakes only."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.datastructures import Headers

import byp.app
from byp.app import CHECK_USD, OUR_FAULT, TRY_LATER, TYPICAL_EDITS, create_app, visitor
from byp.config import Settings
from byp.limits import CallBudget, SlidingWindowLimiter, SpendGuard, paid_from
from byp.providers.base import Status
from byp.providers.budget import BudgetedEditor, BudgetedReader
from byp.providers.editor import EST_COST_PER_EDIT_USD, EditResult, FakeEditor

from .conftest import make_jpeg
from .test_app import client, post
from .test_edit_loop import FORM as FIX_FORM
from .test_store import FakeRest, store

RED = (220, 30, 30)  # the fakes find a house number and a street sign in a red photo


# --- who is asking ----------------------------------------------------------------


def asking(host, *forwarded):
    raw = [(b"x-forwarded-for", f.encode()) for f in forwarded]
    return SimpleNamespace(client=SimpleNamespace(host=host) if host else None, headers=Headers(raw=raw))


@pytest.mark.parametrize(
    ("host", "counted_as"),
    [("203.0.113.7", "203.0.113.7"), ("::ffff:203.0.113.7", "203.0.113.7"), ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
     ("2001:db8:1:2::ffff", "2001:db8:1:2::/64"), ("testclient", "testclient"), (None, "?")],
)  # fmt: skip
def test_one_address_per_device_or_home_network(host, counted_as):
    assert visitor(asking(host), 0) == counted_as


def test_a_forwarded_address_counts_only_from_proxies_we_run():
    made_up = asking("203.0.113.7", "198.51.100.1, 198.51.100.2")
    assert visitor(made_up, 0) == "203.0.113.7"
    # One proxy of ours: only the address it added, the last, is true.
    assert visitor(made_up, 1) == "198.51.100.2"
    assert visitor(asking("203.0.113.7", "198.51.100.1", "198.51.100.2"), 1) == "198.51.100.2"
    assert visitor(asking("203.0.113.7"), 1) == "203.0.113.7"  # the header is missing


def test_a_made_up_address_does_not_reset_the_hourly_limit():
    c = client(checks_per_client_per_hour=2)

    def check(i):
        files = {"image": ("p.jpg", make_jpeg(seed=100 + i), "image/jpeg")}
        return c.post("/v1/check", files=files, data=FIX_FORM, headers={"X-Forwarded-For": f"198.51.100.{i}"}).status_code

    assert [check(i) for i in range(3)] == [200, 200, 429]


def test_old_visitors_are_forgotten():
    now = [0.0]
    lim = SlidingWindowLimiter(2, 3600, clock=lambda: now[0])
    for i in range(500):
        assert lim.allow(f"visitor {i}")
    now[0] = 3601
    assert lim.allow("somebody new") and len(lim._hits) == 1


def said(why: str, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json={"success": False, "error-codes": [why]})


@pytest.mark.parametrize(
    ("answer", "code"),
    [(httpx.ConnectTimeout("down"), 502), (httpx.Response(502), 502), (httpx.Response(200, text="<html>"), 502),
     (httpx.Response(200, json=[]), 502), (httpx.Response(500, json={"success": True}), 502),
     (said("invalid-input-secret"), 502), (said("invalid-input-secret", 400), 502), (said("internal-error"), 502),
     (said("invalid-input-response"), 403), (said("invalid-input-response", 400), 403), (said("timeout-or-duplicate"), 403),
     (httpx.Response(200, json={"success": False}), 403), (httpx.Response(200, json={"success": "yes"}), 403),
     (httpx.Response(200, json={"success": True}), 200)],
)  # fmt: skip
def test_the_bot_check_being_down_is_not_the_visitors_fault_and_never_a_way_in(monkeypatch, caplog, answer, code):
    class Cloudflare:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, data):
            if isinstance(answer, Exception):
                raise answer
            return answer

    c = client(turnstile_secret="hush")
    monkeypatch.setattr(byp.app.httpx, "AsyncClient", Cloudflare)
    assert post(c, make_jpeg(seed=1), turnstile_token="a token").status_code == code
    assert ("the bot check gave no answer: " in caplog.text) == (code == 502)  # or nobody would find a wrong secret
    assert "hush" not in caplog.text and "a token" not in caplog.text
    assert post(c, make_jpeg(seed=1)).status_code == 403  # no token at all
    assert post(c, make_jpeg(seed=1), turnstile_token="t" * 2049).status_code == 403  # longer than any real one


# --- money ------------------------------------------------------------------------


def test_a_request_pays_for_each_call_and_gives_the_rest_back():
    guard = SpendGuard(1.0)
    r = guard.reserve(0.4)
    assert guard.spent_today == pytest.approx(0.4)
    assert r.draw(0.1) and r.draw(0.2)
    r.correct(-0.05)  # the second call was cheaper than its estimate
    r.settle()
    r.settle()  # only the first counts
    assert guard.spent_today == pytest.approx(0.25)


def test_a_busy_photo_sets_more_aside_until_the_day_is_spent():
    guard = SpendGuard(1.0)
    r = guard.reserve(0.4)
    assert r.draw(0.4) and r.draw(0.5) and guard.spent_today == pytest.approx(0.9)
    assert not r.draw(0.2)  # would go past the cap
    r.settle()
    assert guard.spent_today == pytest.approx(0.9)


def test_a_request_that_ran_past_midnight_does_not_touch_the_new_day():
    now = [0.0]
    guard = SpendGuard(1.0, clock=lambda: now[0])
    r = guard.reserve(0.4)
    now[0] = 86400
    guard.record(0.1)
    r.settle()
    assert guard.spent_today == pytest.approx(0.1)


def check_app(rest: FakeRest, checks: float, per_week: int = 2) -> FastAPI:
    """A server with money for this many checks, and the weekly limit in ``rest``."""
    s = Settings(providers="fake", server_fix=False, daily_spend_limit_usd=checks * CHECK_USD)
    return create_app(s, store=store(rest, per_week))


async def test_a_check_that_cannot_be_paid_for_uses_up_no_weekly_result():
    rest = FakeRest()
    app = check_app(rest, checks=1.5)
    files = {"image": ("p.jpg", make_jpeg(seed=5), "image/jpeg")}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://x") as c:
        both = await asyncio.gather(*(c.post("/v1/check", files=files, data=FIX_FORM) for _ in range(2)))
    assert sorted(r.status_code for r in both) == [200, 503] and list(rest.slots.values()) == [1]


@pytest.mark.parametrize(("down", "code"), [(False, 429), (True, 502)])
def test_a_check_refused_for_its_weekly_results_keeps_no_money(down, code):
    c = TestClient(check_app(FakeRest(down=down), checks=99, per_week=0))
    assert post(c, make_jpeg(seed=6)).status_code == code and c.app.state.spend.spent_today == 0


async def test_no_edit_is_made_once_the_money_is_gone():
    inner, guard = FakeEditor(), SpendGuard(EST_COST_PER_EDIT_USD * 1.5)
    seen = []
    inner.edit = lambda *a, **k: seen.append(a) or _paid_edit()
    editor = BudgetedEditor(inner, CallBudget(100))
    with paid_from(guard.reserve(EST_COST_PER_EDIT_USD)):
        assert (await editor.edit(None, [], None)).status is Status.OK
        assert (await editor.edit(None, [], None)).detail == "daily_limit"
    assert len(seen) == 1


@pytest.mark.parametrize(
    ("answers", "status", "asked", "usd"),
    [
        ([Status.OK], Status.OK, 1, 0.002),
        ([Status.ERROR, Status.OK], Status.OK, 2, 0.004),
        ([Status.ERROR, Status.ERROR, Status.OK], Status.ERROR, 2, 0.004),
        ([Status.BLOCKED, Status.OK], Status.OK, 2, 0.004),
    ],
)
async def test_a_failed_reading_is_asked_for_once_more_before_the_signs_are_painted_again(answers, status, asked, usd):
    class Reader:
        name = "reader"
        calls = 0

        async def read(self, rgb, boxes, expected=()):
            self.calls += 1
            now = answers[self.calls - 1]
            return now, ["SAMPLE ST" if now is Status.OK else None] * len(boxes), 0.002

    inner, budget = Reader(), CallBudget(100)
    got, reads, cost = await BudgetedReader(inner, budget).read(None, [None])
    assert (got, reads, inner.calls) == (status, ["SAMPLE ST" if status is Status.OK else None], asked)
    assert cost == pytest.approx(usd) and budget.left() == 100 - asked
    # Nothing to read, nothing asked. And no reading once the day's calls are gone.
    assert await BudgetedReader(inner, budget).read(None, []) == (Status.OK, [], 0.0) and inner.calls == asked
    assert (await BudgetedReader(inner, CallBudget(0)).read(None, [None]))[0] is Status.ERROR and inner.calls == asked


async def _paid_edit():
    return EditResult(Status.OK, cost_usd=EST_COST_PER_EDIT_USD)


# --- fixes that end early -----------------------------------------------------------


class SlowEditor(FakeEditor):
    """Waits until told to go on, or breaks."""

    def __init__(self, breaks=False):
        super().__init__()
        self.breaks, self.calls = breaks, 0
        self.reached, self.go_on = asyncio.Event(), asyncio.Event()

    async def edit(self, *a, **k):
        self.calls += 1
        if self.breaks:
            raise RuntimeError("private words of the image model")
        self.reached.set()
        await self.go_on.wait()
        out = await super().edit(*a, **k)
        out.cost_usd = EST_COST_PER_EDIT_USD
        return out


def fix_app(editor, store=None, **settings):
    app = create_app(Settings(providers="fake", server_fix=True, fix_engine="edit", **settings), store=store)
    # The app's own budgeted editor, around ours.
    fixer = next(c.cell_contents for r in app.routes if getattr(r, "path", "") == "/v1/fix"
                 for c in r.endpoint.__closure__ if hasattr(c.cell_contents, "editor"))  # fmt: skip
    fixer.editor._inner = editor
    return app


@pytest.mark.parametrize("stream", ["true", "false"])
def test_a_fix_that_crashes_keeps_no_money_and_says_so_in_our_words(stream, caplog):
    app = fix_app(SlowEditor(breaks=True))
    c = TestClient(app)
    r = c.post("/v1/fix", files={"image": ("p.jpg", make_jpeg(RED, seed=2), "image/jpeg")}, data={**FIX_FORM, "stream": stream})
    if stream == "true":
        assert [e for e in map(json.loads, r.text.split("\n")[:-1])][-1] == {"type": "error", "detail": OUR_FAULT}
    else:
        assert (r.status_code, r.json()) == (500, {"detail": OUR_FAULT})
    assert "error=RuntimeError < " in caplog.text
    assert "private words" not in r.text and "private words" not in caplog.text
    # Only the edit that broke off stays counted: it may still be billed.
    assert app.state.spend.spent_today == pytest.approx(EST_COST_PER_EDIT_USD, abs=0.01)


def multipart(img: bytes, form: dict) -> tuple[bytes, bytes]:
    req = httpx.Request("POST", "http://x/v1/fix", files={"image": ("p.jpg", img, "image/jpeg")}, data=form)
    return req.read(), req.headers["content-type"].encode()


async def stream_fix(app, hang_up=None):
    """Call the app as a server would, and collect what it sends. ``hang_up``: when the phone goes away."""
    body, kind = multipart(make_jpeg(RED, seed=3), {**FIX_FORM, "stream": "true"})
    sent, given = [], False

    async def receive():
        nonlocal given
        if not given:
            given = True
            return {"type": "http.request", "body": body, "more_body": False}
        await (hang_up or asyncio.Event()).wait()
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.body":
            sent.append(message.get("body", b"").decode())

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "path": "/v1/fix",
        "raw_path": b"/v1/fix", "query_string": b"", "root_path": "", "scheme": "http", "server": ("x", 80),
        "client": ("203.0.113.9", 1), "headers": [(b"content-type", kind), (b"content-length", str(len(body)).encode())],
    }  # fmt: skip
    await app(scope, receive, send)
    return sent


async def test_a_phone_that_hangs_up_stops_the_fix_and_frees_its_money():
    editor, gone = SlowEditor(), asyncio.Event()
    app = fix_app(editor)
    request = asyncio.create_task(stream_fix(app, gone))
    await asyncio.wait_for(editor.reached.wait(), 20)
    held = app.state.spend.spent_today
    # One typical round, not the worst case (that was $1.70: three fixes at once shut out everybody else).
    assert 0.15 < held < 0.3
    gone.set()
    await asyncio.wait_for(request, 5)
    await asyncio.sleep(0.05)
    calls = editor.calls
    editor.go_on.set()
    await asyncio.sleep(0.05)
    assert editor.calls == calls  # nothing more is bought
    assert app.state.spend.spent_today == pytest.approx(calls * EST_COST_PER_EDIT_USD, abs=0.01)


async def test_a_quiet_fix_keeps_the_connection_alive(monkeypatch):
    monkeypatch.setattr(byp.app, "KEEP_ALIVE_S", 0.05)
    editor = SlowEditor()
    app = fix_app(editor)
    request = asyncio.create_task(stream_fix(app))
    await asyncio.wait_for(editor.reached.wait(), 20)
    await asyncio.sleep(0.3)
    editor.go_on.set()
    lines = "".join(await asyncio.wait_for(request, 20)).split("\n")
    assert sum(not line for line in lines) >= 4  # blank lines, which readers skip
    events = [json.loads(line) for line in lines if line]
    assert events[0]["type"] == "found" and events[-1]["type"] == "result"


def test_the_day_can_hold_ten_fixes_at_once():
    c = TestClient(create_app(Settings(providers="fake", server_fix=True, fix_engine="edit", checks_per_client_per_hour=99)))
    guard = c.app.state.spend
    held = [guard.reserve(2 * CHECK_USD + TYPICAL_EDITS * EST_COST_PER_EDIT_USD) for _ in range(40)]
    assert sum(h is not None for h in held) >= 10
    files = {"image": ("p.jpg", make_jpeg(RED, seed=4), "image/jpeg")}
    r = c.post("/v1/fix", files=files, data=FIX_FORM)
    assert r.status_code == 503 and r.json()["detail"] == TRY_LATER
