"""The stop for paid runs, against a made-up Google that says what each answer used."""

import asyncio
import json

import httpx
import pytest

from eval import meter as meters
from eval.meter import MOST_USD, Meter

HOST = "https://generativelanguage.googleapis.com/v1beta"
PICTURE = f"{HOST}/models/gemini-nano-banana-3:generateContent"
WORDS = f"{HOST}/models/gemini-3.8-flash:generateContent"
FOUR_CENTS = {"usageMetadata": {"promptTokenCount": 2000, "candidatesTokenCount": 1120, "thoughtsTokenCount": 453}}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(meters, "BUSY_WAITS_S", (0.0, 0.0))


def client(meter, answer):
    """A client as the server makes them, with ``answer`` in the place of Google, and what gets through to it."""
    sent = []

    async def google(request):
        sent.append(request)
        return await answer(request) if asyncio.iscoroutinefunction(answer) else answer(request)

    with meter.listening():
        return httpx.AsyncClient(transport=httpx.MockTransport(google)), sent


def ok(request):
    return httpx.Response(200, json=FOUR_CENTS)


async def test_an_answer_counts_with_its_real_price(tmp_path):
    meter = Meter(tmp_path / "m.sqlite", 1.0)
    c, sent = client(meter, ok)
    assert (await c.post(PICTURE, json={})).status_code == 200
    assert meter.spent_usd == pytest.approx(0.04, abs=0.001) and len(sent) == 1
    await c.get("https://map.example/towns")  # not Google, not counted
    assert meter.spent_usd == pytest.approx(0.04, abs=0.001)


async def test_nothing_is_sent_that_might_not_fit(tmp_path):
    meter = Meter(tmp_path / "m.sqlite", 0.30)
    c, sent = client(meter, ok)
    said = [(await c.post(PICTURE, json={})).status_code for _ in range(4)]
    # After two there are 8 cents gone, and 25 more might be 33.
    assert said == [200, 200, 402, 402] and len(sent) == 2 and meter.stopped and meter.spent_usd <= 0.30
    assert (await c.post(WORDS, json={})).status_code == 200  # a small one still fits
    assert (await c.post(f"{HOST}/models/gemini-9:generateContent", json={})).status_code == 402  # who knows its price


async def test_requests_wait_for_each_other_rather_than_fail(tmp_path):
    most, together = [], 0

    async def slow(request):
        nonlocal together
        together += 1
        most.append(together)
        await asyncio.sleep(0.01)
        together -= 1
        return ok(request)

    meter = Meter(tmp_path / "m.sqlite", 0.60)
    c, sent = client(meter, slow)
    said = await asyncio.gather(*(c.post(PICTURE, json={}) for _ in range(6)))
    assert [r.status_code for r in said] == [200] * 6 and max(most) == 2 and not meter.stopped


async def test_the_limit_holds_for_all_runs_together_and_over_a_crash(tmp_path):
    file = tmp_path / "m.sqlite"
    first, second = Meter(file, 0.60), Meter(file, 0.60)
    a, _ = client(first, ok)
    b, _ = client(second, ok)
    await a.post(PICTURE, json={})
    await b.post(PICTURE, json={})
    assert first.spent_usd == second.spent_usd == pytest.approx(0.08, abs=0.002)

    async def never(request):
        await asyncio.sleep(60)

    c, _ = client(first, never)
    lost = asyncio.create_task(c.post(PICTURE, json={}))
    await asyncio.sleep(0.01)
    lost.cancel()  # Google may have done the work
    with pytest.raises(asyncio.CancelledError):
        await lost
    again = Meter(file, 0.60)
    assert again.spent_usd == pytest.approx(0.08 + MOST_USD["picture"], abs=0.002)


@pytest.mark.parametrize(
    ("answer", "usd"),
    [
        (lambda r: httpx.Response(503, json={"error": {}}), 0.0),
        (lambda r: httpx.Response(200, json={"candidates": []}), MOST_USD["picture"]),  # it doesn't say
        (lambda r: httpx.Response(200, content=b"half an ans"), MOST_USD["picture"]),
    ],
)
async def test_errors_are_free_and_answers_without_a_price_are_not(tmp_path, answer, usd):
    meter = Meter(tmp_path / "m.sqlite", 1.0)
    c, _ = client(meter, answer)
    try:
        await c.post(PICTURE, json={})
    except json.JSONDecodeError:
        pass
    assert meter.spent_usd == pytest.approx(usd)


async def test_a_busy_google_gets_some_time(tmp_path, monkeypatch):
    said = [503, 429, 200]
    meter = Meter(tmp_path / "m.sqlite", 0.30)
    c, sent = client(meter, lambda r: ok(r) if (code := said.pop(0)) == 200 else httpx.Response(code, json={"error": {}}))
    assert (await c.post(PICTURE, json={"a": 1})).status_code == 200
    assert len(sent) == 3 and {r.content for r in sent} == {b'{"a":1}'}
    assert meter.spent_usd == pytest.approx(0.04, abs=0.001) and not meter.stopped  # only the answer was paid for

    monkeypatch.setattr(meters, "BUSY_WAITS_S", (60.0,))
    c, sent = client(meter, lambda r: httpx.Response(503, json={"error": {}}))
    waiting = asyncio.create_task(c.post(PICTURE, json={}))
    await asyncio.sleep(0.01)
    waiting.cancel()  # while nothing is at Google
    with pytest.raises(asyncio.CancelledError):
        await waiting
    assert len(sent) == 1 and meter.spent_usd == pytest.approx(0.04, abs=0.001)


async def test_a_connection_that_is_gone_for_a_moment(tmp_path):
    tries = []

    def answer(request):
        tries.append(request)
        if len(tries) < 3:
            raise httpx.ConnectError("no internet")
        return ok(request)

    meter = Meter(tmp_path / "m.sqlite", 0.30)
    c, _ = client(meter, answer)
    assert (await c.post(PICTURE, json={})).status_code == 200
    assert meter.spent_usd == pytest.approx(0.04, abs=0.001)


@pytest.mark.parametrize(
    ("status", "error", "why"),
    [
        (402, {}, "there are no credits left"),
        (403, {}, "Google doesn't allow this to the key"),
        (429, {"details": [{"retryDelay": "40000s"}]}, "today's quota is used up"),
    ],
)
async def test_an_account_that_cannot_pay_is_a_reason_to_stop(tmp_path, status, error, why):
    meter = Meter(tmp_path / "m.sqlite", 1.0)
    c, sent = client(meter, lambda r: httpx.Response(status, json={"error": error}))
    assert (await c.post(PICTURE, json={})).status_code == status
    assert len(sent) == 1 and len(meter.stopped) == 1 and meter.why == why and meter.spent_usd == 0


async def test_a_lost_connection_may_have_cost_something(tmp_path):
    def broken(kind):
        def answer(request):
            raise kind("gone")

        return answer

    meter = Meter(tmp_path / "m.sqlite", 1.0)
    for kind, usd in ((httpx.ConnectError, 0.0), (httpx.ReadTimeout, MOST_USD["picture"])):
        c, _ = client(meter, broken(kind))
        with pytest.raises(kind):
            await c.post(PICTURE, json={})
        assert meter.spent_usd == pytest.approx(usd)


async def test_two_keys_have_a_limit_each(tmp_path):
    meter = Meter(tmp_path / "m.sqlite", 10.0, pictures_usd=0.30, rest_usd=5.0)
    c, sent = client(meter, ok)
    assert [(await c.post(PICTURE, json={})).status_code for _ in range(3)] == [200, 200, 402]
    assert (await c.post(WORDS, json={})).status_code == 200
    again = Meter(tmp_path / "m.sqlite", 10.0, rest_usd=0.02)  # and it holds over the next run
    c, sent = client(again, ok)
    assert (await c.post(WORDS, json={})).status_code == 402 and not sent
