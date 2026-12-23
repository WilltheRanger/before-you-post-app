"""The day's budget when the server stops and starts again. ``FakeRest`` plays the database that both runs use, and
nothing here is paid for."""

import asyncio
import time

import httpx
import pytest

from byp import limits
from byp.app import create_app
from byp.config import Settings
from byp.limits import REST_S, CallBudget, DailyBudget, SpendGuard, paid_from
from byp.providers.fake import FakeAttacker

from .conftest import make_jpeg
from .test_edit_loop import FORM
from .test_limits import SlowEditor, fix_app, stream_fix
from .test_store import FakeRest, store

RED = (220, 30, 30)
DAY = 86400.0


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(limits, "KEEP_S", 0.01)


class Clock:
    def __init__(self, now: float = 20_000 * DAY + 43_200):
        self.now = now

    def __call__(self) -> float:
        return self.now


def run_of(rest, usd: float = 1.0, calls: int = 100, clock=time.time) -> DailyBudget:
    """A server that has just started."""
    return DailyBudget(CallBudget(calls, clock), SpendGuard(usd, clock), store(rest))


def told(rest: FakeRest) -> list[tuple[int, float]]:
    return [(b["p_calls"], b["p_usd"]) for fn, b, _ in rest.calls if fn == "note_daily_use"]


def on(budget: DailyBudget, answer) -> DailyBudget:
    """The same server with ``answer`` for a database."""
    budget._store._client = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    return budget


async def shortly() -> None:
    await asyncio.sleep(0.1)


# --- one budget for the whole day --------------------------------------------------


async def test_a_new_server_counts_on_from_where_the_last_one_stopped():
    rest = FakeRest()

    async def check_on_a_new_server(seed: int) -> int:
        app = create_app(Settings(providers="fake", gemini_daily_max=4), store=store(rest))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://x") as c:
            files = {"image": ("p.jpg", make_jpeg(seed=seed), "image/jpeg")}
            code = (await c.post("/v1/check", files=files, data=FORM)).status_code
        await shortly()
        return code

    # A check makes two calls here.
    assert [await check_on_a_new_server(seed) for seed in range(3)] == [200, 200, 503]
    assert sorted(calls for calls, _ in rest.use.values()) == [0, 2, 2]


async def test_dollars_count_on_too():
    rest = FakeRest()
    first = run_of(rest)
    with paid_from(await first.reserve(0.5, 5)) as _:
        limits.paying.get().draw(0.3)
    await shortly()
    second = run_of(rest)
    assert await second.reserve(0.8, 1) is None and await second.reserve(0.7, 1) is not None


async def test_what_a_running_fix_has_set_aside_counts_even_if_its_server_is_gone():
    rest = FakeRest()
    editor = SlowEditor()
    crashed = asyncio.create_task(stream_fix(fix_app(editor, store(rest), daily_spend_limit_usd=0.3)))
    await asyncio.wait_for(editor.reached.wait(), 20)

    new = create_app(Settings(providers="fake", daily_spend_limit_usd=0.3), store=store(rest))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(new), base_url="http://x") as c:
        r = await c.post("/v1/fix", files={"image": ("p.jpg", make_jpeg(RED, seed=1), "image/jpeg")}, data=FORM)
    assert r.status_code == 503 and new.state.calls.left() < 500
    crashed.cancel()


async def test_the_days_totals_are_known_before_the_first_paid_call():
    rest = FakeRest()

    class Watched(FakeAttacker):
        async def attack(self, image_jpeg, *, ocr_texts):
            assert told(rest) == [(2, 0.01)]
            return await super().attack(image_jpeg, ocr_texts=ocr_texts)

    app = create_app(Settings(providers="fake"), store=store(rest))
    app.state.pipeline.attacker._inner = Watched()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://x") as c:
        r = await c.post("/v1/check", files={"image": ("p.jpg", make_jpeg(seed=1), "image/jpeg")}, data=FORM)
    assert r.status_code == 200 and "attack_error" not in r.json()["reasons"]


async def test_a_paid_call_costs_no_round_trip():
    rest = FakeRest()
    budget = run_of(rest)
    with paid_from(await budget.reserve(0.5, 20)):
        for _ in range(18):
            assert budget.calls.take() and limits.paying.get().draw(0.02)
            await asyncio.sleep(0.02)
        assert told(rest) == [(20, 0.5)]
        assert budget.calls.take(4) and limits.paying.get().draw(0.3)  # more than was set aside
        await shortly()
        assert told(rest)[1:] == [(22, 0.66)]
    await shortly()
    assert told(rest)[2:] == [] and budget._keeper.done()


@pytest.mark.parametrize("runs", [1, 2])
async def test_twenty_visitors_at_once_never_get_more_than_the_day_has(runs):
    rest = FakeRest()

    async def takes_a_moment(req):
        await asyncio.sleep(0.02)
        return rest(req)

    servers = [on(run_of(rest), takes_a_moment) for _ in range(runs)]
    got = await asyncio.gather(*(s.reserve(0.1, 1) for s in servers for _ in range(20)))
    assert (10 if runs == 1 else 1) <= sum(g is not None for g in got) <= 10
    if runs == 1:
        assert told(rest) == [(1, 0.1), (10, 1.0)]  # those who come while one is on its way share the next


async def test_calls_that_are_expected_are_not_promised_twice():
    budget = DailyBudget(CallBudget(30), SpendGuard(5.0))
    first = await budget.reserve(0.1, 18)
    assert await budget.reserve(0.1, 18) is None and await budget.reserve(0.1, 12) is not None
    first.settle()
    assert await budget.reserve(0.1, 18) is not None


async def test_what_another_run_gives_back_is_heard_of_within_a_minute():
    rest, clock = FakeRest(), Clock()
    old, new = run_of(rest, clock=clock), run_of(rest, clock=clock)
    held = await old.reserve(0.9, 5)
    assert await new.reserve(0.3, 5) is None
    await shortly()
    held.settle()
    await shortly()
    asked = len(told(rest))
    assert not new.has(0.3, 5)
    await shortly()
    assert len(told(rest)) == asked  # a day that is used up doesn't keep the database busy
    clock.now += REST_S + 1
    assert not new.has(0.3, 5)
    await shortly()
    assert new.has(0.3, 5)


async def test_the_day_starts_again_at_midnight_utc():
    rest, clock = FakeRest(), Clock(20_001 * DAY - 1)
    old, new = run_of(rest, clock=clock), run_of(rest, clock=clock)
    late = await old.reserve(0.9, 50)
    assert await new.reserve(0.9, 50) is None
    clock.now += 2
    assert await new.reserve(0.9, 50) is not None
    late.settle()  # yesterday's
    assert old.spend.spent_today == 0
    await shortly()
    today = [usd for (day, _), (_, usd) in rest.use.items() if day == "2024-10-05"]
    assert sum(today) == 0.9 and {day for day, _ in rest.use} == {"2024-10-04", "2024-10-05"}


async def test_an_answer_about_yesterday_does_not_count_today():
    clock = Clock(20_001 * DAY - 1)

    class Slow:
        async def note_daily_use(self, run, day, calls, usd):
            clock.now += 2
            return 99, 0.99

    budget = DailyBudget(CallBudget(100, clock), SpendGuard(1.0, clock), Slow())
    assert await budget.reserve(0.5, 5) is not None and budget.calls.left() == 100 and budget.spend.spent_today == 0


# --- a database that can't say -------------------------------------------------------


def broken(kind: str):
    async def answer(req: httpx.Request) -> httpx.Response:
        if kind == "hangs":
            await asyncio.sleep(60)
        if kind == "no connection":
            raise httpx.ConnectError("down")
        if len(kind) == 3 and kind.isdigit():
            return httpx.Response(int(kind), text="words of the database")
        return httpx.Response(200, text=kind)

    return answer


KINDS = ["404", "500", "503", "no connection", "hangs", "", "null", "[]", "{}", "7", '"x"', "<html>", '[{"calls": 1}]', "[1]",
         '[{"calls": -1, "usd": 0}]', '[{"calls": 0, "usd": -1}]', '[{"calls": 0, "usd": NaN}]', '[{"calls": Infinity, "usd": 0}]',
         '[{"calls": 0, "usd": Infinity}]', '[{"calls": "x", "usd": 0}]', '[{"calls": 0, "usd": null}]']  # fmt: skip


@pytest.mark.parametrize("kind", KINDS)
async def test_without_the_database_one_run_still_keeps_to_its_budget_and_says_so_once(kind, monkeypatch, caplog):
    monkeypatch.setattr(limits, "WAIT_S", 0.05)
    clock = Clock()
    budget = on(run_of(FakeRest(), clock=clock), broken(kind))
    for _ in range(3):
        assert await budget.reserve(0.3, 5) is not None
        clock.now += REST_S + 1
    assert await budget.reserve(0.3, 5) is None
    assert budget.spend.spent_today == pytest.approx(0.9)
    (line,) = caplog.messages
    assert line.startswith("the daily budget is in memory only: ") and "words of" not in line


async def test_a_database_that_hangs_holds_up_one_visitor_a_minute(monkeypatch):
    monkeypatch.setattr(limits, "WAIT_S", 0.2)
    clock, asked = Clock(), []

    async def hang(req):
        asked.append(req)
        await asyncio.sleep(60)

    budget = on(run_of(FakeRest(), usd=5.0, clock=clock), hang)

    async def waited() -> float:
        t0 = time.perf_counter()
        assert await budget.reserve(0.01, 1) is not None
        return time.perf_counter() - t0

    assert 0.15 < await waited() < 0.6
    assert max([await waited() for _ in range(5)]) < 0.05 and len(asked) == 1
    clock.now += REST_S + 1
    assert 0.15 < await waited() < 0.6 and len(asked) == 2


async def test_what_was_used_during_an_outage_is_written_down_afterwards(caplog):
    rest, clock = FakeRest(daily_use=False), Clock()
    budget = run_of(rest, clock=clock)
    with paid_from(await budget.reserve(0.4, 5)) as _:
        limits.paying.get().draw(0.4)
    rest.daily_use = True  # somebody applied the migration
    clock.now += REST_S + 1
    assert await budget.reserve(0.1, 5) is not None
    assert list(rest.use.values()) == [(5, 0.5)]
    assert await run_of(rest, clock=clock).reserve(0.6, 5) is None


async def test_a_total_whose_answer_got_lost_is_written_again():
    rest, clock = FakeRest(), Clock()
    budget = run_of(rest, clock=clock)
    (await budget.reserve(0.1, 1)).settle()
    await shortly()

    def loses_the_answer(req):
        rest(req)
        raise httpx.ReadTimeout("")

    (await on(budget, loses_the_answer).reserve(0.5, 5)).settle()
    assert list(rest.use.values()) == [(5, 0.5)]
    clock.now += REST_S + 1
    assert not on(budget, rest).has(99, 99)
    await shortly()
    assert list(rest.use.values()) == [(0, 0.0)]


async def test_a_visitor_who_leaves_while_the_database_is_asked_keeps_no_money():
    budget = on(run_of(FakeRest()), broken("hangs"))
    visitor = asyncio.create_task(budget.reserve(0.5, 5))
    await asyncio.sleep(0.05)
    assert budget.spend.spent_today == 0.5
    visitor.cancel()
    await asyncio.wait([visitor])
    assert budget.spend.spent_today == 0 and not budget._telling.locked()
