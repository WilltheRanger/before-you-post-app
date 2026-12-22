"""The scripts' store of paid replies: the same made-up photo is only paid for once."""

import httpx
import pytest

from byp.config import Settings
from byp.providers.prices import reply_cost
from scripts.cost_of_a_fix import DRAWINGS, FakeGemini, answering, draw
from scripts.replay import PLACE, QuietMap, Tape, porch

HOUSE = DRAWINGS["house with towers"]
KEY = "a-key-nobody-has"


async def fix(folder, budget=1.0, **changes):
    """One fix with a new tape: the outcome, the tape, and what the made-up Gemini billed."""
    tape, gemini = Tape(budget, folder), FakeGemini(HOUSE)
    with answering(gemini):
        _, fixer = tape.build(Settings(providers="live", gemini_api_key=KEY, **changes))
    return await fixer.run(draw(HOUSE), **PLACE, compare=True), tape, gemini.bills


async def test_a_photo_is_paid_for_once(tmp_path):
    out, tape, bills = await fix(tmp_path)
    assert out.after.verdict.passed and tape.replayed == 0 and tape.asked == len(bills) > 20
    assert tape.paid_usd == pytest.approx(sum(usd for _, usd in bills)) == pytest.approx(out.cost_usd)
    again, tape, bills = await fix(tmp_path)
    assert bills == [] and tape.asked == 0 and tape.saved_usd == pytest.approx(out.cost_usd)
    assert again.photo == out.photo and again.cost_usd == pytest.approx(out.cost_usd)
    # What is kept holds no key.
    assert not any(KEY.encode() in f.read_bytes() or KEY in f.name for f in tmp_path.iterdir())


async def test_a_change_costs_only_what_it_changes(tmp_path):
    out, _, _ = await fix(tmp_path)
    other, tape, bills = await fix(tmp_path, edit_long_edge=1536)
    assert other.after.verdict.passed and other.photo != out.photo
    # The looks, the first check and the plan were all paid for before; the pictures sent in another size are new.
    assert 1 <= [what for what, _ in bills].count("image edit") <= 3 and tape.replayed >= 8
    assert tape.paid_usd < 0.9 * out.cost_usd


async def test_it_stops_at_its_budget(tmp_path):
    out, tape, bills = await fix(tmp_path, budget=0.08)
    assert tape.used_up and tape.paid_usd <= 0.08 and "budget" in str(tape)
    assert sum(usd for _, usd in bills) == pytest.approx(tape.paid_usd) and not out.after.verdict.passed


def reply(n: int) -> dict:
    usage = {"promptTokenCount": 1000 * n, "candidatesTokenCount": 10}
    return {"candidates": [{"content": {"parts": [{"text": str(n)}]}}], "usageMetadata": usage}


class Google:
    """Answers with 1, 2, 3 and so on, or with the errors it is given first."""

    def __init__(self, *errors: int):
        self.errors, self.n, self.urls = list(errors), 0, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.urls.append(request.url.path)
        if self.errors:
            return httpx.Response(self.errors.pop(0))
        self.n += 1
        return httpx.Response(200, json=reply(self.n))


MODEL = "gemini-3.8-flash"
URL = f"https://gemini.example/v1/models/{MODEL}:generateContent"


def client(tape: Tape, google: Google) -> httpx.AsyncClient:
    with tape.listening():
        return httpx.AsyncClient(transport=httpx.MockTransport(google))


async def ask(c: httpx.AsyncClient, words: str = "Where?") -> str | int:
    r = await c.post(URL, json={"contents": words}, headers={"x-goog-api-key": KEY})
    return r.json()["candidates"][0]["content"]["parts"][0]["text"] if r.status_code == 200 else r.status_code


async def test_the_same_question_twice_in_one_run_has_two_answers(tmp_path):
    google = Google()
    c = client(tape := Tape(1.0, tmp_path), google)
    assert [await ask(c), await ask(c), await ask(c, "Who?")] == ["1", "2", "3"]
    assert tape.paid_usd == pytest.approx(sum(reply_cost(MODEL, reply(n)["usageMetadata"], unknown=0) for n in (1, 2, 3)))
    tape.start_over()
    assert [await ask(c), await ask(c, "Who?"), await ask(c)] == ["1", "3", "2"] and google.n == 3
    assert await ask(c) == "4"  # a third time is new


async def test_an_error_is_neither_kept_nor_paid_for(tmp_path):
    google = Google(503, 402)
    c = client(tape := Tape(1.0, tmp_path), google)
    assert [await ask(c), await ask(c)] == [503, 402] and tape.paid_usd == 0 and not list(tmp_path.iterdir())
    assert await ask(c) == "1" and "HTTP 503" in str(tape) and "HTTP 402" in str(tape)
    tape.start_over()
    assert await ask(c) == "1"  # the errors don't come back


async def test_only_paid_questions_are_kept(tmp_path):
    google = Google()
    c = client(Tape(0.0, tmp_path), google)  # not a cent to spend, and the map is free
    assert (await c.post("https://map.example/api/interpreter", json={})).status_code == 200
    assert await ask(c) == 402 and google.urls == ["/api/interpreter"] and not list(tmp_path.iterdir())


def test_other_clients_are_left_alone(tmp_path):
    before = httpx.AsyncClient
    with Tape(1.0, tmp_path).listening():
        assert httpx.AsyncClient is not before
    assert httpx.AsyncClient is before


async def test_the_made_up_places_sound_real_and_no_sign_is_among_them():
    towns, true_town = await QuietMap().nearby_towns(**PLACE, n=50, radius_m=1)
    streets, true_street = await QuietMap().nearby_streets(**PLACE, n=50, radius_m=1)
    assert true_town in {t.key for t in towns} and true_street in {s.key for s in streets}
    assert not any(ch.isdigit() for place in towns + streets for ch in place.label)
    assert await QuietMap().confirm_clues({("house_number", "1234")}, **PLACE, radius_m=1) == {("house_number", "1234"): False}


def test_the_porch_is_the_same_file_every_time():
    assert porch() == porch() and len(porch()) > 200_000
