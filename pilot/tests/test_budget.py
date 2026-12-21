"""Daily call budget, and the free local model that runs before the paid one."""

import pytest
from fastapi.testclient import TestClient

from byp.app import TRY_LATER, build_pipeline, create_app
from byp.config import Settings
from byp.limits import CallBudget
from byp.pipeline import CheckPipeline
from byp.providers.base import AttackResult, Guess, Status
from byp.providers.fake import FakeOsm, FakeScorer, ScriptedAttacker

from .conftest import make_jpeg
from .test_app import FORM, LAT, LON, client, post

BLUE = (30, 30, 220)


def test_budget_resets_each_day_and_takes_all_or_nothing():
    now = [0.0]
    b = CallBudget(3, clock=lambda: now[0])
    assert b.take(2) and not b.take(2) and b.take(1) and not b.take()
    now[0] = 86400
    assert b.left() == 3


def test_checks_stop_with_a_plain_message_when_calls_run_out():
    c = client(gemini_daily_max=3, score_endpoint=True)
    assert post(c, make_jpeg(BLUE, seed=1)).status_code == 200  # two calls
    r = post(c, make_jpeg(BLUE, seed=2))
    assert r.status_code == 503 and r.json()["detail"] == TRY_LATER
    files = {"image": ("p.jpg", make_jpeg(BLUE, seed=3), "image/jpeg")}
    assert c.post("/v1/score", files=files, data=FORM).status_code == 200  # the last call
    assert c.post("/v1/score", files=files, data=FORM).status_code == 503


@pytest.mark.parametrize("limit", [0, 1])
async def test_running_out_halfway_is_never_a_pass(limit):
    s = Settings(providers="fake")
    out = await build_pipeline(s, CallBudget(limit)).run(make_jpeg(BLUE), lat=LAT, lon=LON)
    assert not out.verdict.passed


def pipeline(local: AttackResult):
    s = Settings(providers="fake", attack_mode="flash")  # the local guesser only runs in the eval's mode
    paid = ScriptedAttacker(AttackResult(Status.OK, [Guess(LAT + 5, LON)]))
    return paid, CheckPipeline(
        settings=s, attacker=paid, scorer=FakeScorer(0.0), osm=FakeOsm(), local=ScriptedAttacker(local)
    )


def test_local_hit_fails_the_photo_without_a_paid_call():
    paid, pipe = pipeline(AttackResult(Status.OK, [Guess(LAT, LON)]))
    body = post(TestClient(create_app(Settings(providers="fake", attack_mode="flash"), pipe)), make_jpeg(seed=4)).json()
    assert (body["band"], body["passed"], body["tested_against"]) == ("block", False, "local")
    assert body["reasons"] == ["guess_inside_margin"] and paid.calls == 0


@pytest.mark.parametrize("local", [AttackResult(Status.OK, [Guess(LAT - 9, LON)]), AttackResult(Status.ERROR)])
async def test_local_miss_or_error_still_asks_the_paid_model(local):
    paid, pipe = pipeline(local)
    out = await pipe.run(make_jpeg(seed=5), lat=LAT, lon=LON)
    assert paid.calls == 1 and out.tested_against == "prescreen"


async def test_fix_flow_skips_the_local_model_because_it_needs_clues():
    paid, pipe = pipeline(AttackResult(Status.OK, [Guess(LAT, LON)]))
    await pipe.run(make_jpeg(seed=6), lat=LAT, lon=LON, need_clues=True)
    assert paid.calls == 1 and pipe.local.calls == 0


def test_local_attacker_is_off_by_default_and_unknown_names_are_refused():
    assert build_pipeline(Settings(providers="fake")).local is None
    with pytest.raises(ValueError):
        build_pipeline(Settings(providers="fake", local_attacker="nope"))
