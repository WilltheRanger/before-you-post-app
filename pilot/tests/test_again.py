"""One slow or garbled answer among the five looks must not cost somebody their check."""

import asyncio
import json
import time

import httpx
import numpy as np
import pytest

from byp.app import build_pipeline, build_spotter
from byp.config import Settings
from byp.limits import CallBudget, SpendGuard, paid_from
from byp.providers.again import second_try
from byp.providers.base import ClueFinding, ScoreResult, Status
from byp.providers.budget import BudgetedPlanner, BudgetedScorer, BudgetedSpotter
from byp.providers.gemini_flash import EST_COST_PER_CALL_USD
from byp.providers.planner import Plan
from byp.providers.spotter import Spotted

SOON = 0.03  # seconds before the second try, in place of ten
SIGN = ClueFinding("street_sign", "Example St", None)
FOUND = Spotted(Status.OK, [SIGN], 0.003)


class Answers:
    """Gives these answers in turn, each after its own wait, and remembers what became of every request."""

    name = "scripted"

    def __init__(self, *script):
        self.script, self.asked, self.dropped = list(script), 0, 0

    async def __call__(self):
        wait, answer = self.script[self.asked]
        self.asked += 1
        try:
            await asyncio.sleep(wait)
        except asyncio.CancelledError:
            self.dropped += 1
            raise
        return answer

    async def spot(self, rgb):
        return await self()

    async def score(self, image_jpeg, **kwargs):
        return await self()

    async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
        return await self()


def failed(detail, *clues):
    return Spotted(Status.ERROR, list(clues), 0.001, detail)


async def test_a_quick_answer_is_asked_for_once():
    ask = Answers((0, FOUND))
    assert await second_try(ask, SOON) is FOUND and ask.asked == 1


async def test_a_stuck_request_no_longer_holds_up_the_check():
    ask = Answers((60, FOUND), (0, FOUND))
    t = time.perf_counter()
    assert (await second_try(ask, SOON)).status is Status.OK
    assert time.perf_counter() - t < 5
    await asyncio.sleep(0)
    assert ask.asked == 2 and ask.dropped == 1  # and the stuck one is let go


async def test_the_first_answer_still_counts_when_it_beats_the_second():
    ask = Answers((3 * SOON, FOUND), (60, None))
    assert await second_try(ask, SOON) is FOUND
    await asyncio.sleep(0)
    assert ask.asked == 2 and ask.dropped == 1


@pytest.mark.parametrize("detail", ["unparseable", "no_candidates", "no_clue_list", "odd_clue_list", "ReadTimeout", ""])
async def test_an_answer_nobody_can_read_is_asked_for_again_at_once(detail):
    ask = Answers((0, failed(detail)), (0, FOUND))
    t = time.perf_counter()
    out = await second_try(ask, 30)
    assert out.status is Status.OK and out.clues == [SIGN] and time.perf_counter() - t < 5
    assert out.cost_usd == pytest.approx(0.004)  # both were paid for


async def test_never_a_third_try():
    ask = Answers((0, failed("unparseable")), (0, failed("unparseable")), (0, FOUND))
    out = await second_try(ask, SOON)
    assert out.status is Status.ERROR and ask.asked == 2
    ask = Answers((2 * SOON, failed("unparseable")), (2 * SOON, failed("unparseable")), (0, FOUND))
    assert (await second_try(ask, SOON)).status is Status.ERROR and ask.asked == 2


async def test_two_failures_keep_what_either_could_make_out():
    ask = Answers((0, failed("odd_clue_list", SIGN)), (0, failed("unparseable")))
    out = await second_try(ask, SOON)
    assert out.status is Status.ERROR and out.clues == [SIGN] and out.cost_usd == pytest.approx(0.002)


@pytest.mark.parametrize("status", [Status.BLOCKED, Status.REFUSED])
async def test_a_refusal_is_an_answer(status):
    ask = Answers((0, Spotted(status)), (0, FOUND))
    assert (await second_try(ask, SOON)).status is status and ask.asked == 1


@pytest.mark.parametrize("detail", ["http_402", "http_429", "http_503", "daily_limit"])
async def test_what_the_service_or_our_own_limit_refused_is_not_asked_again(detail):
    ask = Answers((0, failed(detail)), (0, FOUND))
    out = await second_try(ask, SOON)
    assert out.detail == detail and ask.asked == 1


async def test_zero_turns_it_off():
    ask = Answers((2 * SOON, failed("unparseable")), (0, FOUND))
    assert (await second_try(ask, 0)).status is Status.ERROR and ask.asked == 1


async def test_a_phone_that_hangs_up_drops_both_requests():
    ask = Answers((60, FOUND), (60, FOUND))
    task = asyncio.create_task(second_try(ask, SOON))
    await asyncio.sleep(4 * SOON)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.sleep(0)
    assert ask.asked == 2 and ask.dropped == 2


# --- paid for like any other call ----------------------------------------------------


async def test_both_tries_are_paid_for_and_the_dropped_one_keeps_its_price():
    guard, calls = SpendGuard(1.0), CallBudget(10)
    ask = Answers((60, None), (0, Spotted(Status.OK, [SIGN], 0.004)))
    held = guard.reserve(0.02)
    with paid_from(held):
        await BudgetedSpotter(ask, calls, SOON).spot(None)
    assert calls.left() == 8
    # The stuck request may still be billed, so its estimate stays; the other cost 0.4 cents.
    assert guard.spent_today == pytest.approx(EST_COST_PER_CALL_USD + 0.004)


async def test_a_second_try_nobody_can_pay_for_waits_for_the_first():
    calls = CallBudget(1)
    ask = Answers((3 * SOON, FOUND), (0, None))
    out = await BudgetedSpotter(ask, calls, SOON).spot(None)
    assert out.status is Status.OK and ask.asked == 1 and calls.left() == 0


@pytest.mark.parametrize(
    ("wrap", "call", "good"),
    [
        (BudgetedScorer, lambda m: m.score(b""), ScoreResult(Status.OK)),
        (BudgetedPlanner, lambda m: m.plan(None, [], []), Plan(Status.OK)),
    ],
)
async def test_decisions_gets_a_second_try_too(wrap, call, good):
    ask = Answers((60, None), (0, good))
    assert (await call(wrap(ask, CallBudget(10), SOON))).status is Status.OK
    ask = Answers((0, good), (0, None))
    assert (await call(wrap(ask, CallBudget(10)))).status is Status.OK and ask.asked == 1


# --- in the real check ---------------------------------------------------------------


async def test_one_stuck_look_out_of_five_costs_seconds_not_the_check():
    budget = CallBudget(100)
    spotter = build_spotter(Settings(providers="live", gemini_api_key="k", ask_again_s=SOON), budget)
    requests = []

    async def reply(req):
        requests.append(req)
        if len(requests) == 3:
            await asyncio.sleep(60)
        text = json.dumps({"clues": []})
        return httpx.Response(200, json={"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": text}]}}]})

    for look in (spotter.whole, spotter.near):
        look._inner._client = httpx.AsyncClient(transport=httpx.MockTransport(reply))
    t = time.perf_counter()
    out = await spotter.spot(np.full((1536, 2048, 3), 150, np.uint8))
    assert out.status is Status.OK and time.perf_counter() - t < 10
    # On a busy machine other looks may be asked twice too, and dropped before they were sent.
    assert 5 < len(requests) <= 100 - budget.left() <= 10


def test_the_live_server_asks_twice_and_the_setting_turns_it_off():
    def waits(**kw):
        pipe = build_pipeline(Settings(providers="live", gemini_api_key="k", **kw))
        look = pipe.attacker.spotter
        return [m._again_s for m in (look.whole, look.near, pipe.scorer)]

    assert waits() == [10, 10, 10]
    assert waits(ask_again_s=0) == [0, 0, 0]
