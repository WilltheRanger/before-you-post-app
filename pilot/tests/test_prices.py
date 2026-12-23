"""What each call to Google is counted at. Made-up replies only; nothing goes online."""

import base64
from datetime import date

import httpx
import numpy as np
import pytest

from byp.config import Settings
from byp.images import Box
from byp.providers.base import Option, Status
from byp.providers.decisions import EST_COST_PER_REQUEST_USD, DecisionScorer
from byp.providers.editor import EST_COST_PER_EDIT_USD, NanoBananaEditor
from byp.providers.gemini_flash import EST_COST_PER_CALL_USD, GeminiAttacker
from byp.providers.planner import EST_COST_PER_PLAN_USD, Candidate, DecisionPlanner, EditStep
from byp.providers.prices import IMAGE_TOKENS_1K, decision_cost, lost_cost, price_of, reply_cost
from byp.providers.reader import EST_COST_PER_READ_USD, GeminiReader
from byp.providers.spotter import GeminiSpotter

from .conftest import make_jpeg
from .test_spotter import Server, _no_waiting, reply  # noqa: F401 - the fixture works by being here

FLASH, NANO = "gemini-3.8-flash", "gemini-nano-banana-3"
THIS_YEAR, NEXT_YEAR = date(2026, 12, 31), date(2027, 1, 1)
RGB = np.full((120, 160, 3), 90, np.uint8)
WHOLE = Box(0, 0, 1, 1)


def usage(sent=0, made=0, thought=0, pictures=None, **more) -> dict:
    out = {"promptTokenCount": sent, "candidatesTokenCount": made, "thoughtsTokenCount": thought, **more}
    if pictures is not None:
        out["candidatesTokensDetails"] = [
            {"modality": "IMAGE", "tokenCount": pictures},
            {"modality": "TEXT", "tokenCount": made - pictures},
        ]
    return out


# --- the price list ---------------------------------------------------------------


def test_flash_costs_twice_as_much_from_new_years_day():
    look = usage(sent=1500, made=100, thought=300)
    this_year, next_year = (reply_cost(FLASH, look, unknown=9, on=day) for day in (THIS_YEAR, NEXT_YEAR))
    assert this_year == pytest.approx((1500 * 0.75 + 400 * 3.75) / 1e6)
    assert next_year == pytest.approx(2 * this_year)


def test_a_picture_has_its_own_price_and_thinking_is_billed_as_words():
    edit = usage(sent=1450, made=IMAGE_TOKENS_1K + 20, thought=700, pictures=IMAGE_TOKENS_1K)
    picture = reply_cost(NANO, usage(sent=1, made=IMAGE_TOKENS_1K, pictures=IMAGE_TOKENS_1K), unknown=9)
    assert picture == pytest.approx(0.0336, abs=1e-5)  # the figure on Google's page for a 1K picture
    assert reply_cost(NANO, edit, unknown=9) == pytest.approx(0.0336 + (1450 * 1.50 + 720 * 7.50) / 1e6)
    # A reply that doesn't say what came back: all of it was the picture.
    assert reply_cost(NANO, usage(sent=1, made=IMAGE_TOKENS_1K), unknown=9) == pytest.approx(picture)


def test_half_price_when_it_may_take_minutes_and_a_tenth_for_what_was_still_cached():
    full = reply_cost(FLASH, usage(sent=1000), unknown=9, on=THIS_YEAR)
    assert reply_cost(FLASH, usage(sent=1000, serviceTier="flex"), unknown=9, on=THIS_YEAR) == pytest.approx(full / 2)
    assert reply_cost(FLASH, usage(sent=1000, serviceTier="standard"), unknown=9, on=THIS_YEAR) == pytest.approx(full)
    cached = usage(sent=1000, cachedContentTokenCount=1000)
    assert reply_cost(FLASH, cached, unknown=9, on=THIS_YEAR) == pytest.approx(full / 10)
    # A count that can't be right never makes a call cheaper than free.
    odd = usage(sent=1000, cachedContentTokenCount=5000)
    assert reply_cost(FLASH, odd, unknown=9, on=THIS_YEAR) == pytest.approx(full / 10)


@pytest.mark.parametrize("says", [None, "", [], {}, usage(), usage(sent=-5), usage(sent=True), {"promptTokenCount": "9"}])
def test_a_reply_that_does_not_say_counts_as_the_estimate(says):
    assert reply_cost(FLASH, says, unknown=0.007) == 0.007


@pytest.mark.parametrize("many", [10**400, 10**12], ids=["400 zeros", "12 zeros"])
def test_a_count_no_reply_can_have_ends_no_fix_and_uses_up_no_day(many):
    assert reply_cost(FLASH, usage(sent=many), unknown=0.007) == 0.007
    assert reply_cost(FLASH, usage(sent=1000, made=many), unknown=9) == reply_cost(FLASH, usage(sent=1000), unknown=9)
    assert decision_cost("gemini-decision-2", {"usage": {"total_input_tokens": many}}, unknown=0.004) == 0.004


def test_a_model_we_have_no_price_for_counts_as_the_estimate():
    assert price_of("gemini-of-tomorrow") is None
    assert reply_cost("gemini-of-tomorrow", usage(sent=1000), unknown=0.007) == 0.007
    assert decision_cost("gemini-of-tomorrow", {"usage": {"total_input_tokens": 10}}, unknown=0.004) == 0.004


def test_decisions_bills_only_what_goes_in():
    said = {"usage": {"total_input_tokens": 12_000, "total_output_tokens": 500}}
    assert decision_cost("gemini-decision-2", said, unknown=9) == pytest.approx(0.0012)
    for nothing in (None, {}, {"usage": None}, {"usage": {"total_input_tokens": None}}):
        assert decision_cost("gemini-decision-2", nothing, unknown=0.004) == 0.004


def test_no_reply_counts_unless_the_request_never_got_there():
    assert lost_cost(httpx.ReadTimeout("x"), 0.05) == lost_cost(httpx.ReadError("x"), 0.05) == 0.05
    assert lost_cost(httpx.ConnectError("x"), 0.05) == lost_cost(httpx.PoolTimeout("x"), 0.05) == 0.0


# --- every client -------------------------------------------------------------------

PICTURE = base64.b64encode(make_jpeg((90, 90, 90), size=(1024, 768))).decode()


def looks(client):
    return GeminiSpotter(api_key="k", model=FLASH, client=client).spot(RGB)


def guesses(client):
    return GeminiAttacker(api_key="k", model=FLASH, client=client).attack(make_jpeg(), ocr_texts=[])


def reads(client):
    return GeminiReader(api_key="k", model=FLASH, client=client).read(RGB, [WHOLE])


def edits(client):
    return NanoBananaEditor(api_key="k", model=NANO, client=client).edit(RGB, [EditStep("house", WHOLE, "swap", 1.0)], None)


def plans(client):
    return DecisionPlanner(api_key="k", model="gemini-decision-2", client=client).plan(RGB, [Candidate("other", WHOLE, "grid")], [])


def scores(client):
    places = [Option("a", "Aville", 10.0, -140.0), Option("b", "Beeville", 11.0, -140.0)]
    return DecisionScorer(api_key="k", model="gemini-decision-2", client=client).score(
        make_jpeg(), towns=places, true_town="a", streets=places, true_street="a", checklist={}, ocr_texts=[]
    )


CLIENTS = {
    looks: EST_COST_PER_CALL_USD,
    guesses: EST_COST_PER_CALL_USD,
    reads: EST_COST_PER_READ_USD,
    edits: EST_COST_PER_EDIT_USD,
    plans: EST_COST_PER_PLAN_USD,
    scores: EST_COST_PER_REQUEST_USD,
}


@pytest.fixture(autouse=True)
def _no_waiting_for_edits(monkeypatch):
    monkeypatch.setattr("byp.providers.editor.EDIT_WAITS_S", (0.0,))


async def bill(ask, answer) -> float:
    out = await ask(Server(answer).client())
    return out[2] if isinstance(out, tuple) else out.cost_usd


@pytest.mark.parametrize("ask", CLIENTS)
@pytest.mark.parametrize("code", [400, 402, 429, 500, 503])
async def test_a_request_that_ends_in_an_http_error_is_free(ask, code):
    assert await bill(ask, httpx.Response(code, json={"error": {"message": "no"}})) == 0


@pytest.mark.parametrize("ask", CLIENTS)
async def test_a_request_that_got_no_answer_may_still_be_billed(ask):
    assert await bill(ask, httpx.ReadTimeout("x")) == CLIENTS[ask] > 0


async def test_an_edit_whose_connection_drops_counts_beside_the_try_that_worked():
    made = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"inlineData": {"data": PICTURE}}]}}]}
    done = httpx.Response(200, json={**made, "usageMetadata": usage(sent=1, made=IMAGE_TOKENS_1K)})
    for hiccup, extra in ((httpx.ReadError("x"), EST_COST_PER_EDIT_USD), (httpx.ConnectError("x"), 0), (httpx.Response(429), 0)):
        out = await edits(Server(hiccup, done).client())
        assert out.status is Status.OK and out.cost_usd == pytest.approx(0.0336 + extra, abs=1e-5)


@pytest.mark.parametrize("ask", [looks, guesses, reads])
async def test_a_reply_is_priced_from_its_own_tokens_even_when_it_is_no_use(ask):
    said = usage(sent=1500, made=100, thought=300)
    for body in (reply("not what we asked for"), {"candidates": []}):
        paid = await bill(ask, httpx.Response(200, json={**body, "usageMetadata": said}))
        assert paid == pytest.approx(reply_cost(FLASH, said, unknown=9))


async def test_an_edit_is_priced_from_the_picture_it_made():
    said = usage(sent=1450, made=IMAGE_TOKENS_1K, thought=700, pictures=IMAGE_TOKENS_1K)
    for part in ({"inlineData": {"data": PICTURE}}, {"text": "I can't do that"}):
        answer = {"candidates": [{"finishReason": "STOP", "content": {"parts": [part]}}], "usageMetadata": said}
        assert await bill(edits, httpx.Response(200, json=answer)) == pytest.approx(0.0336 + 0.007425)


@pytest.mark.parametrize("ask", [plans, scores])
async def test_a_decision_is_priced_from_its_own_tokens(ask):
    said = {"answers": {}, "usage": {"total_input_tokens": 12_000}}
    assert await bill(ask, httpx.Response(200, json=said)) == pytest.approx(0.0012)


def test_every_model_the_server_uses_has_a_price():
    s = Settings()
    for model in (s.attack_model, s.spot_model, s.search_model, s.plan_model, s.decision_model, s.edit_model):
        assert price_of(model), model
    assert price_of(s.edit_model).image_out > 0
