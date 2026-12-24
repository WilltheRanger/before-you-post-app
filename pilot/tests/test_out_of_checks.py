"""What people hear while no photo gets a check: the day's limits are reached, or the account that pays Google ran dry.

"We couldn't check this photo" asks them to try again, so it has to stay the answer for a check that broke by itself.
"""

import json
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from byp import limits
from byp.app import TRY_LATER, UNPAID_REST_S, create_app
from byp.config import Settings
from byp.limits import CallBudget
from byp.providers.base import ScoreResult, Status
from byp.providers.budget import BudgetedReader, BudgetedScorer
from scripts.cost_of_a_fix import DRAWINGS, FakeGemini, answering, draw
from scripts.replay import PLACE, QuietMap

from .test_edit_loop import FORM
from .test_store import FakeRest, store

HOUSE = DRAWINGS["house with towers"]
PHOTO = draw(HOUSE)


class Google:
    """Answers from the drawing, and from request ``dry`` on as an account without money is answered."""

    def __init__(self, dry: int | None = None, status: int = 402):
        self.dry, self.status, self.asked = dry, status, 0
        self.gemini = FakeGemini(HOUSE)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked += 1
        if self.dry is not None and self.asked > self.dry:
            return httpx.Response(self.status, json={"error": {"message": "Your prepayment credits are depleted."}})
        return self.gemini(request)


async def unpaid_read(self, rgb, boxes, expected=()):
    limits.paying.get().unpaid += 1
    return Status.ERROR, [None] * len(boxes), 0.0


class Clock:
    now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now


def server(google, clock=None, rest=None, **settings) -> TestClient:
    s = replace(
        Settings(), providers="live", gemini_api_key="none", finders="", supabase_url="", turnstile_secret="", **settings
    )
    counts = store(rest) if rest else None  # made out here, or it would talk to Google
    with answering(google):
        app = create_app(s, store=counts)
    app.state.pipeline.osm = QuietMap()
    if clock:
        app.state.calls.clock = app.state.spend.clock = clock
    return TestClient(app)


def fix(c: TestClient, **form):
    r = c.post("/v1/fix", files={"image": ("p.jpg", PHOTO, "image/jpeg")}, data={**FORM, **PLACE, **form})
    return r if r.status_code != 200 or "stream" not in form else json.loads(r.text.strip().splitlines()[-1])


def out_of_checks(c: TestClient) -> bool:
    return c.get("/healthz").json()["out_of_checks"]


@pytest.mark.parametrize("status", [402, 403])  # no money left, and a key that was blocked
def test_an_account_that_cant_pay_is_said_as_it_is_and_nobody_is_asked_for_a_while(status, caplog):
    google, clock = Google(dry=0, status=status), Clock()
    c = server(google, clock)
    assert not out_of_checks(c)  # nobody has found out yet
    assert fix(c, stream="true") == {"type": "error", "status": 503, "detail": TRY_LATER}
    asked = google.asked
    assert asked < 10 and out_of_checks(c)
    # The next photo isn't sent anywhere, and its answer doesn't take a minute.
    r = fix(c)
    assert r.status_code == 503 and r.json()["detail"] == TRY_LATER and google.asked == asked
    assert sum("our account can't pay" in line for line in caplog.messages) == 1
    # After ten minutes one photo finds out whether that has changed.
    clock.now += UNPAID_REST_S + 1
    assert not out_of_checks(c)
    assert fix(c).status_code == 503 and google.asked > asked and out_of_checks(c)
    clock.now += UNPAID_REST_S + 1
    google.dry = None
    r = fix(c)
    assert r.status_code == 200 and r.json()["after"]["band"] != "unknown" and not out_of_checks(c)


@pytest.mark.parametrize("status", [429, 500, 503])
def test_a_service_that_is_only_busy_doesnt_close_the_app(status, monkeypatch):
    async def at_once(seconds, stop=None):
        return True

    monkeypatch.setattr("byp.providers.ask._waited", at_once)
    c = server(Google(dry=0, status=status))
    last = fix(c, stream="true")
    assert last["type"] == "result" and last["after"]["band"] == "unknown" and not last["after"]["passed"]
    assert not out_of_checks(c)


@pytest.mark.parametrize("dry", [0, 6, 12, 20])
def test_money_that_runs_out_during_a_fix_is_neither_a_pass_nor_a_failed_check(dry):
    google, rest = Google(dry=dry), FakeRest()
    c = server(google, rest=rest)
    last = fix(c, stream="true", compare="true")
    assert google.asked > dry, "the money lasted: take a smaller number"
    assert last == {"type": "error", "status": 503, "detail": TRY_LATER}
    assert not rest.counts  # the statistics don't hear of a check that failed
    # Of its two results a week the photo loses one at most, for the check of the photo as it came.
    assert sum(rest.slots.values()) <= (dry > 0)


async def test_a_photo_with_nothing_wrong_keeps_its_answer_whatever_it_went_without(monkeypatch):
    """Without its proofreading a sign ends up plain. That isn't worse than a photo without a result."""
    monkeypatch.setattr(BudgetedReader, "read", unpaid_read)
    c = server(Google())
    last = fix(c, stream="true", compare="true")
    assert last["type"] == "result" and last["after"]["passed"] and last["fixes"]


def test_a_check_alone_says_it_too():
    c = server(Google(dry=0))
    r = c.post("/v1/check", files={"image": ("p.jpg", PHOTO, "image/jpeg")}, data={**FORM, **PLACE})
    assert r.status_code == 503 and r.json()["detail"] == TRY_LATER


def test_the_days_limits_are_in_the_health_answer_too():
    c = server(Google(), gemini_daily_max=40)
    assert not out_of_checks(c)
    c.app.state.calls.take(30)
    assert out_of_checks(c) and fix(c).status_code == 503
    c = server(Google(), daily_spend_limit_usd=1.0)
    c.app.state.spend.record(0.9)
    assert out_of_checks(c) and fix(c).status_code == 503


def test_calls_come_back_after_the_rest_and_a_new_day_doesnt_end_it():
    clock = Clock()
    clock.now = 86400.0 * 20_000 - 60  # a minute before midnight
    calls = CallBudget(10, clock, rest_s=600)
    assert calls.take(3)
    calls.turned_down()
    assert calls.unpaid and calls.left() == 0 and not calls.take()
    clock.now += 120
    assert calls.left() == 0
    clock.now += 500
    assert not calls.unpaid and calls.left() == 10
    # A script with a budget of its own hears each error as it is.
    calls = CallBudget(10, clock)
    calls.turned_down()
    assert not calls.unpaid and calls.left() == 10


async def test_only_an_account_that_cant_pay_stops_the_calls():
    class Scorer:
        name = "scripted"
        detail = ""

        async def score(self, image_jpeg, **kwargs):
            return ScoreResult(Status.ERROR if self.detail else Status.OK, detail=self.detail)

    inner, calls = Scorer(), CallBudget(100, rest_s=60)
    scorer = BudgetedScorer(inner, calls)
    for inner.detail in ("", "http_400", "http_404", "http_429", "http_500", "timeout"):
        await scorer.score(b"")
    assert not calls.unpaid
    inner.detail = "http_402"
    assert (await scorer.score(b"")).detail == "http_402" and calls.unpaid
    assert (await scorer.score(b"")).detail == "daily_limit"  # so nothing asks twice, or waits
    assert limits.paying.get() is None
