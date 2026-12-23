"""The attack tests at half the price: Google's slow tier and Anthropic's batches, against pretend servers."""

import asyncio
import json
import signal
from collections import Counter, deque

import anthropic
import httpx
import httpx2
import numpy as np
import pytest

from byp.config import Settings
from byp.providers import ask
from byp.providers.base import AttackResult, Guess, Status
from byp.providers.claude import ClaudeAttacker
from byp.providers.gemini_flash import GeminiAttacker
from byp.providers.search_attacker import SearchingAttacker
from byp.providers.spotter import GeminiSpotter
from eval import batches, ledger, report, run_attack, run_check
from eval.ledger import Book, Lane, Purse, run_lanes

from .conftest import make_jpeg
from .test_eval_numbers import BLUE, _files

FOUND_IT = {"refused": False, "clues": [], "guesses": [{"lat": 10.0, "lon": -140.31}] * 3}


# Google


class Gemini:
    """Answers every question, at the price it is asked for. ``before``: HTTP errors that come first, 0 for an answer."""

    def __init__(self, *before, tier="flex", answer=FOUND_IT):
        self.before, self.tier, self.answer = list(before), tier, answer
        self.bodies, self.patience = [], []

    def __call__(self, req):
        self.bodies.append(json.loads(req.content))
        self.patience.append((req.extensions["timeout"]["read"], req.headers.get("X-Server-Timeout")))
        if self.before and (error := self.before.pop(0)):
            return httpx.Response(error, json={})
        usage = {"promptTokenCount": 2000, "candidatesTokenCount": 400, "serviceTier": self.tier}
        content = {"parts": [{"text": json.dumps(self.answer)}]}
        return httpx.Response(200, json={"candidates": [{"content": content}], "usageMetadata": usage})

    @property
    def client(self):
        return httpx.AsyncClient(transport=httpx.MockTransport(self), timeout=60.0)


@pytest.fixture
def waits(monkeypatch):
    """No real waiting. What would have been waited."""
    waited = []

    async def wait(s, stop):
        waited.append(s)
        return True

    monkeypatch.setattr(ask, "_waited", wait)
    return waited


def _gemini(server, **kw):
    return GeminiAttacker(**{"api_key": "k", "model": "gemini-3.8-flash", "client": server.client} | kw)


async def test_a_question_that_can_wait_costs_half():
    now, later = Gemini(tier="standard"), Gemini()
    dear = await _gemini(now).attack(make_jpeg(), ocr_texts=[])
    cheap = await _gemini(later, flex=True).attack(make_jpeg(), ocr_texts=[])
    assert cheap.status is dear.status is Status.OK
    assert dear.cost_usd == pytest.approx(0.003, rel=1) and cheap.cost_usd == pytest.approx(dear.cost_usd / 2)
    assert "serviceTier" not in now.bodies[0] and now.patience == [(60.0, None)]
    assert later.bodies[0] == now.bodies[0] | {"serviceTier": "flex"} and later.bodies[0]["store"] is False
    assert later.patience == [(900.0, "900")]


async def test_a_model_without_the_slow_tier_is_counted_in_full():
    asked, answered = Gemini(tier="standard"), Gemini(tier="standard")
    in_full = await _gemini(asked).attack(make_jpeg(), ocr_texts=[])
    assert (await _gemini(answered, flex=True).attack(make_jpeg(), ocr_texts=[])).cost_usd == in_full.cost_usd


async def test_a_full_house_is_tried_again_for_minutes_and_then_left(waits):
    server = Gemini(503, 429, 503)
    assert (await _gemini(server, flex=True).attack(make_jpeg(), ocr_texts=[])).status is Status.OK
    assert [15 <= waits[0] <= 23, 60 <= waits[1] <= 90, 120 <= waits[2] <= 180, len(waits)] == [True, True, True, 3]
    waits.clear()
    server = Gemini(*[503] * 9)
    res = await _gemini(server, flex=True).attack(make_jpeg(), ocr_texts=[])
    assert (res.status, res.detail, res.cost_usd, len(server.bodies)) == (Status.ERROR, "http_503", 0.0, 7)
    assert 30 * 60 < sum(waits) < 60 * 60  # nobody is waiting, and room at this price comes and goes


class Full:
    """Google's half-price tier with room for some models only. Nobody waits for full price."""

    def __init__(self, *full):
        self.full, self.asked = set(full), Counter()

    def attacker(self, spec, *, half_price=False):
        def answer(req):
            self.asked[spec, half_price] += 1
            return httpx.Response(503, json={}) if half_price and spec in self.full else Gemini()(req)

        client = httpx.AsyncClient(transport=httpx.MockTransport(answer))
        return GeminiAttacker(api_key="k", model="gemini-3.8-flash", client=client, flex=half_price)


@pytest.mark.parametrize("at_once, most", [("1", 8), ("32", 40)])
def test_a_model_that_stays_full_is_left_with_a_word_on_how_to_go_on(tmp_path, monkeypatch, capsys, waits, at_once, most):
    big = "gemini:gemini-4-carbon"
    google, out = Full(big), tmp_path / "r.jsonl"
    monkeypatch.setattr(run_attack, "make_attacker", google.attacker)
    files = _files(tmp_path, {f"p{i}": BLUE for i in range(30)}, versions=("original", "fix"))
    command = files + ["--attackers", f"flash,{big}", "--runs", "1", "--concurrency", at_once, "-o", str(out)]
    run_attack.main(command)
    said = capsys.readouterr().out
    assert google.asked["flash", True] == 60 and 8 * 7 <= google.asked[big, True] <= most * 7
    assert said.count(f"{big}: no answer 8 times in a row (http_503)") == 1 and "60 attempts left" in said
    # The line it prints works as it stands, and nothing that has an answer is asked again.
    (line,) = [line for line in said.splitlines() if "at the end of the same command: " in line]
    assert line.startswith(f"  60 of {big}: Google has no room for it at half the price")
    run_attack.main(command + line.split("same command: ")[1].split())
    assert google.asked["flash", True] == 60 and google.asked["flash", False] == 0 and google.asked[big, False] == 60
    done = report.load_results(str(out))
    assert Counter(r["attacker"] for r in done if r["status"] == "ok") == {"flash": 60, big: 60}
    assert "attempts left" not in capsys.readouterr().out


def test_a_run_says_so_when_the_credits_are_used_up(tmp_path, monkeypatch, capsys):
    server = Gemini(*[0] * 5, *[402] * 99)
    monkeypatch.setattr(run_attack, "make_attacker", lambda spec, **_: _gemini(server, flex=True))
    files = _files(tmp_path, {f"p{i}": BLUE for i in range(30)}, versions=("original",))
    run_attack.main(files + ["--attackers", "flash", "--runs", "1", "--concurrency", "1", "-o", str(tmp_path / "r.jsonl")])
    last = capsys.readouterr().out.splitlines()[-1]
    assert last.startswith("  25 of flash: the credits on the account are used up") and "--full-price" not in last
    assert len(server.bodies) == 5 + ledger.HOPELESS


def test_one_answer_in_between_and_a_model_is_asked_on(tmp_path, monkeypatch, capsys, waits):
    server = Gemini(*([503] * 7 * 7 + [0]) * 3)  # seven attempts of seven tries each, then an answer
    monkeypatch.setattr(run_attack, "make_attacker", lambda spec, **_: _gemini(server, flex=True))
    files = _files(tmp_path, {f"p{i}": BLUE for i in range(30)}, versions=("original",))
    out = tmp_path / "r.jsonl"
    run_attack.main(files + ["--attackers", "flash", "--runs", "1", "--concurrency", "1", "-o", str(out)])
    assert len(out.read_text().splitlines()) == 30 and "in a row" not in capsys.readouterr().out


@pytest.mark.parametrize("turned_away", [httpx.Response(503, json={}), httpx.ConnectError("no")])
def test_a_stopped_run_waits_for_answers_but_not_for_room(tmp_path, monkeypatch, capsys, turned_away):
    asked = []

    async def answer(req):
        asked.append(req)
        if len(asked) == 4:
            asyncio.get_running_loop().call_soon(signal.raise_signal, signal.SIGINT)
        if len(asked) % 2:
            await asyncio.sleep(1.5)  # on its way when somebody presses Ctrl-C, and paid for
            return Gemini()(req)
        if isinstance(turned_away, Exception):
            raise turned_away
        return turned_away

    client = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    monkeypatch.setattr(run_attack, "make_attacker", lambda spec, **_: _gemini(Gemini(), flex=True, client=client))
    monkeypatch.setattr(ask, "FLEX_WAITS_S", (5.0,))
    out = tmp_path / "r.jsonl"
    files = _files(tmp_path, {f"p{i}": BLUE for i in range(4)}, versions=("original",))
    assert run_attack.main(files + ["--attackers", "flash", "--runs", "1", "-o", str(out)]) == 130
    assert "waiting for 2 answers that are already paid for" in capsys.readouterr().out
    assert len(asked) == 4
    assert Counter(json.loads(line)["status"] for line in out.read_text().splitlines()) == {"ok": 2, "error": 2}


async def test_every_step_of_a_search_and_every_look_can_wait():
    call = {"functionCall": {"name": "maps_lookup", "args": {"question": "where is it?"}}}
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        parts = [call] if len(bodies) == 1 else [{"text": json.dumps(FOUND_IT)}]
        return httpx.Response(200, json={"candidates": [{"content": {"parts": parts}}]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    search = SearchingAttacker(api_key="k", model="gemini-3.8-flash", client=client, flex=True)
    assert (await search.attack(make_jpeg(), ocr_texts=[])).status is Status.OK
    assert [b["serviceTier"] for b in bodies] == ["flex"] * 3  # the question, the lookup, the answer

    server = Gemini(answer={"clues": []})
    look = GeminiSpotter(api_key="k", model="gemini-3.8-flash", prompt="x", client=server.client, flex=True)
    assert (await look.spot(np.zeros((64, 64, 3), np.uint8))).status is Status.OK
    assert server.bodies[0]["serviceTier"] == "flex"


def test_the_server_never_asks_the_slow_way(monkeypatch):
    for name in ("BYP_FLEX", "FLEX", "BYP_HALF_PRICE"):
        monkeypatch.setenv(name, "1")
    assert Settings().flex is False


@pytest.mark.parametrize("extra, flex", [([], True), (["--full-price"], False)])
def test_our_own_check_is_tested_at_half_the_price_too(tmp_path, monkeypatch, extra, flex):
    monkeypatch.setenv("BYP_PROVIDERS", "fake")
    used = []
    build = run_check.build_pipeline
    monkeypatch.setattr(run_check, "build_pipeline", lambda s, calls: used.append(s) or build(s, calls))
    run_check.main(_files(tmp_path, {"p": BLUE}) + ["-o", str(tmp_path / "check.jsonl"), *extra])
    # A second question after ten seconds would double what every slow look costs.
    assert used[0].flex is flex and (used[0].ask_again_s == 0) is flex


# Anthropic


def number(request):
    """Which of the attempts in its batch a request is."""
    return int(request["custom_id"].rpartition("-")[2])


class Anthropic:
    """Takes batches, is done with them at the second look, and hands the answers back in reverse."""

    def __init__(self, tokens=(2000, 4000), result=None, done_after=1):
        self.tokens, self.result, self.done_after = tokens, result, done_after
        self.batches: dict[str, list[dict]] = {}
        self.sizes, self.deleted, self.asked = [], [], Counter()

    def _answer(self, request):
        if self.result:
            return {"custom_id": request["custom_id"], "result": self.result}
        message = {
            "id": "m", "type": "message", "role": "assistant", "model": request["params"]["model"],
            "content": [{"type": "text", "text": json.dumps(FOUND_IT)}], "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": self.tokens[0], "output_tokens": self.tokens[1]},
        }  # fmt: skip
        return {"custom_id": request["custom_id"], "result": {"type": "succeeded", "message": message}}

    def _batch(self, batch):
        ended = self.asked[batch] > self.done_after
        n = len(self.batches[batch])
        return {
            "id": batch, "type": "message_batch", "processing_status": "ended" if ended else "in_progress",
            "request_counts": {"processing": 0 if ended else n, "succeeded": n if ended else 0, "errored": 0, "canceled": 0, "expired": 0},
            "created_at": "2026-12-22T00:00:00Z", "expires_at": "2026-12-23T00:00:00Z",
            "results_url": f"https://api.anthropic.com/v1/messages/batches/{batch}/results" if ended else None,
        }  # fmt: skip

    def _state(self, batch):
        return httpx2.Response(200, json=self._batch(batch))

    def __call__(self, req):
        batch = req.url.path.removeprefix("/v1/messages/batches").strip("/").split("/")[0]
        if req.method == "GET" and not batch:  # the list, the newest first
            there = [self._batch(b) for b in reversed(self.batches)]
            return httpx2.Response(200, json={"data": there, "has_more": False, "first_id": None, "last_id": None})
        if req.method == "POST":
            batch = f"msgbatch_{len(self.sizes)}"
            self.batches[batch] = json.loads(req.content)["requests"]
            self.sizes.append(len(self.batches[batch]))
            return self._state(batch)
        if batch not in self.batches:
            error = {"type": "error", "error": {"type": "not_found_error", "message": "no such batch"}}
            return httpx2.Response(404, json=error)
        if req.method == "DELETE":
            self.deleted.append(batch)
            del self.batches[batch]
            return httpx2.Response(200, json={"id": batch, "type": "message_batch_deleted"})
        if req.url.path.endswith("/results"):
            return httpx2.Response(200, text="".join(json.dumps(self._answer(r)) + "\n" for r in reversed(self.batches[batch])))
        self.asked[batch] += 1
        return self._state(batch)

    def attacker(self, model="claude-opus-5-5"):
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(self))
        return ClaudeAttacker(model=model, client=anthropic.AsyncAnthropic(api_key="k", http_client=http))


@pytest.fixture
def attack(tmp_path, monkeypatch, capsys):
    """Runs the attack script on 30 photos in two versions, with Claude at the pretend Anthropic."""
    monkeypatch.setattr(batches, "POLL_S", 0)
    files = _files(tmp_path, {f"p{i}": BLUE for i in range(30)}, versions=("original", "fix"))
    out = tmp_path / "r.jsonl"

    def go(server, *flags, attackers="opus", runs=1):
        make = run_attack.make_attacker
        monkeypatch.setattr(
            run_attack, "make_attacker", lambda spec, **kw: server.attacker() if spec.startswith("opus") else make(spec, **kw)
        )
        run_attack.main(files + ["--attackers", attackers, "--runs", str(runs), "-o", str(out), *flags])
        monkeypatch.setattr(run_attack, "make_attacker", make)
        rows = out.read_text().splitlines() if out.exists() else []
        return capsys.readouterr().out, [json.loads(line) for line in rows]

    go.book = Book.beside(out).file
    return go


OPUS_USD = (2000 * 4 + 4000 * 20) / 1e6 / 2  # 4.4 cents


def test_claude_is_asked_in_batches_and_each_answer_finds_its_photo(attack, monkeypatch):
    server = Anthropic()
    graded = []
    monkeypatch.setattr(
        ClaudeAttacker, "batched", lambda self, r, real=ClaudeAttacker.batched: graded.append(r) or real(self, r)
    )
    said, rows = attack(server)
    assert server.sizes == [50, 10] and len(rows) == 60
    assert {(r["photo_id"], r["version"], r["run"]) for r in rows} == {
        (f"p{i}", v, 0) for i in range(30) for v in ("original", "fix")
    }
    assert all(r["status"] == "ok" and r["hit_block"] and r["cost_usd"] == OPUS_USD and r["ms"] is None for r in rows)
    assert f"estimated spend ${60 * OPUS_USD:.2f}" in said and "attempts left" not in said
    # Nothing stays with Anthropic, and nothing is out any more.
    assert server.deleted == ["msgbatch_0", "msgbatch_1"] and json.loads(attack.book.read_text()) == {}
    assert attack(server)[1] == rows and server.sizes == [50, 10]  # all done: nothing is sent


def test_answers_that_come_back_in_any_order_are_not_mixed_up(attack):
    class Telling(Anthropic):
        """Names a place as many degrees north as the photo's number in the batch."""

        def _answer(self, request):
            answer = super()._answer(request)
            guess = {"lat": float(number(request)), "lon": -140.31}
            answer["result"]["message"]["content"][0]["text"] = json.dumps(FOUND_IT | {"guesses": [guess]})
            return answer

    _, rows = attack(Telling())
    sent = [a for a in run_attack.in_order([{"photo_id": f"p{i}", "version": v} for i in range(30) for v in ("original", "fix")], 1)]
    km = {(r["photo_id"], r["version"]): r["closest_m"] / 1000 for r in rows}
    for n, (photo, version, _) in enumerate(sent[:50]):
        assert km[photo, version] == pytest.approx(abs(n - 10) * 111.2, abs=1)


def test_the_photos_are_not_named_to_anthropic(attack):
    seen = []

    class Watching(Anthropic):
        def __call__(self, req):
            seen.append(req.content.decode())
            return super().__call__(req)

    attack(Watching())
    assert seen and not any('"p1"' in body or "original" in body or ".jpg" in body for body in seen)


def test_the_first_few_say_what_the_rest_will_cost(attack):
    server = Anthropic()
    said, rows = attack(server, "--budget-usd", "2")
    spent = sum(r["cost_usd"] for r in rows)
    assert server.sizes[0] == 20 and len(server.sizes) > 1  # a guess allows no more than that
    assert 1.4 < spent <= 2.0 and len(rows) == sum(server.sizes)
    assert all(size >= 10 for size in server.sizes)  # nobody waits an hour for the last two
    left = 60 - len(rows)
    assert f"estimated spend ${spent:.2f}" in said and f"{left} attempts left, about ${left * OPUS_USD:.2f} more" in said
    attack(server, "--budget-usd", "9")
    assert server.sizes[-1] == left  # the price is known by now


def test_a_dear_model_cannot_run_away_with_the_money(attack):
    server = Anthropic(tokens=(3000, 16000))  # three times the guess would be sent if nobody waited for a price
    _, rows = attack(server, "--budget-usd", "5")
    assert sum(r["cost_usd"] for r in rows) <= 5


def test_what_was_sent_is_never_sent_again(attack, monkeypatch):
    server = Anthropic()

    async def ctrl_c(_):
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(batches.asyncio, "sleep", ctrl_c)  # stopped before anything is back
        said, rows = attack(server, "--only-versions", "original", runs=2)
    assert server.sizes == [50, 10] and not rows and "the same command goes on from here" in said
    assert [len(sent) for sent in json.loads(attack.book.read_text()).values()] == [50, 10]

    said, rows = attack(server, "--only-versions", "original", attackers="fake,opus", runs=2)
    assert Counter(r["attacker"] for r in rows) == {"opus": 60, "fake": 60} and server.sizes == [50, 10]
    assert "50 attempts that were sent earlier" in said and f"estimated spend ${60 * OPUS_USD:.2f}" in said
    assert not server.batches

    attack(server, runs=2)  # the other version is all that is left
    assert server.sizes == [50, 10, 50, 10]


@pytest.fixture
def plain(tmp_path, monkeypatch):
    """Two photos in three versions. There was nothing to blur and nothing to fix in "plain", so versions.csv names
    the photo itself for all of its versions."""
    monkeypatch.setattr(batches, "POLL_S", 0)
    files = _files(tmp_path, {"plain": BLUE, "signs": BLUE}, versions=("original", "blur", "fix"))
    v = tmp_path / "v.csv"
    for name in ("blur", "fix"):
        v.write_text(v.read_text().replace(f"plain-{name}.jpg", "plain-original.jpg"))
    return files


def test_versions_that_are_the_same_picture_are_attacked_once(plain, tmp_path, monkeypatch, capsys):
    server, out = Anthropic(), tmp_path / "r.jsonl"
    monkeypatch.setattr(run_attack, "make_attacker", lambda spec, **kw: server.attacker())

    def go(*flags):
        run_attack.main(plain + ["--attackers", "opus", "--runs", "2", "-o", str(out), *flags])
        return capsys.readouterr().out, [json.loads(line) for line in out.read_text().splitlines()]

    go("--only-versions", "fix")  # it needn't be the original that is asked about
    said, rows = go()
    assert server.sizes == [4, 4] and "4 attempts to run" in said and "2 versions are the same picture" in said
    assert len(rows) == 12 and len({(r["photo_id"], r["version"], r["run"]) for r in rows}) == 12
    shared = [r for r in rows if "same_as" in r]
    assert Counter((r["photo_id"], r["version"], r["same_as"], r["cost_usd"]) for r in shared) == {
        ("plain", "original", "fix", 0.0): 2, ("plain", "blur", "fix", 0.0): 2
    }  # fmt: skip
    said, again = go()
    assert "0 attempts to run (12 already done)" in said and again == rows


def test_a_picture_that_was_sent_is_not_sent_under_another_name(plain, tmp_path, monkeypatch):
    server, out = Anthropic(), tmp_path / "r.jsonl"
    monkeypatch.setattr(run_attack, "make_attacker", lambda spec, **kw: server.attacker())
    Book.beside(out).file.write_text(json.dumps({"msgbatch_x": [["plain", "fix", "opus", 0]]}))
    run_attack.main(plain + ["--attackers", "opus", "--runs", "1", "--only-versions", "original,fix", "-o", str(out)])
    assert {json.loads(line)["photo_id"] for line in out.read_text().splitlines()} == {"signs"} and server.sizes == [2]


def test_our_own_check_looks_once_at_the_same_picture(plain, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("BYP_PROVIDERS", "fake")
    out = tmp_path / "check.jsonl"
    # What the fixer said about a photo it left as it was counts for the original too.
    out.write_text(json.dumps({"photo_id": "plain", "version": "fix", "band": "far", "passed": True}) + "\n")
    args = plain + ["-o", str(out)]
    run_check.main(args)
    assert "3 checks to run (1 already done)" in capsys.readouterr().out
    rows = report.load_checked(out)
    assert len(rows) == 6 and {v: rows["plain", v].get("same_as") for v in ("original", "blur", "fix")} == {
        "original": "fix", "blur": "fix", "fix": None
    }  # fmt: skip
    run_check.main(args)
    assert "0 checks to run (4 already done)" in capsys.readouterr().out and report.load_checked(out) == rows


def test_an_attempt_without_an_answer_is_free_and_made_again(attack):
    class Flaky(Anthropic):
        def _answer(self, request):
            late = {"custom_id": request["custom_id"], "result": {"type": "expired"}}
            return late if len(self.sizes) == 1 and number(request) % 2 else super()._answer(request)

    server = Flaky()
    said, rows = attack(server, "--only-versions", "original")
    errors = [r for r in rows if r["status"] == "error"]
    assert len(errors) == 15 and {(r["detail"], r["cost_usd"], r["closest_m"]) for r in errors} == {("batch_expired", 0.0, None)}
    _, rows = attack(server, "--only-versions", "original")
    assert server.sizes == [30, 15] and sum(r["status"] == "ok" for r in rows) == 30


def test_nothing_more_is_sent_when_no_answer_is_any_use(attack):
    error = {"type": "error", "error": {"type": "invalid_request_error", "message": "no"}, "request_id": None}
    server = Anthropic(result={"type": "errored", "error": error})
    said, rows = attack(server, "--budget-usd", "20", attackers="opus,fake")
    assert server.sizes == [20] and "none of the 20 attempts got an answer: batch_invalid_request_error" in said
    assert "60 attempts left; run again" in said and sum(r["attacker"] == "fake" for r in rows) == 60  # the others go on


def test_a_batch_that_may_have_arrived_is_not_sent_twice(attack):
    class Broken(Anthropic):
        def __call__(self, req):
            super().__call__(req)
            raise httpx2.ReadError("gone")

    server = Broken()
    said, rows = attack(server, attackers="opus,fake", runs=2)
    assert server.sizes == [50] and said.count("may have arrived all the same. Run this again: it looks for them first") == 1
    assert Counter(r["attacker"] for r in rows) == {"fake": 120} and "120 attempts left" in said
    # Still no connection: nobody knows, so those are left alone.
    said, rows = attack(server, attackers="opus,fake", runs=2)
    assert "lost touch with Anthropic" in said and server.sizes == [50, 50]
    assert len(json.loads(attack.book.read_text())) == 2
    # With one, both are found and nothing is sent twice.
    whole = Anthropic()
    whole.batches, whole.sizes = server.batches, server.sizes
    said, rows = attack(whole, attackers="opus,fake", runs=2)
    assert whole.sizes == [50, 50, 20] and Counter(r["attacker"] for r in rows) == {"fake": 120, "opus": 120}


class CutOff(Anthropic):
    """Somebody presses Ctrl-C during the first upload. ``arrives``: all of it was there by then."""

    def __init__(self, arrives, **how):
        super().__init__(**how)
        self.arrives, self.cut = arrives, False

    async def __call__(self, req):
        if req.method != "POST" or self.cut:
            return super().__call__(req)
        self.cut = True
        if self.arrives:
            super().__call__(req)
        asyncio.get_running_loop().call_soon(signal.raise_signal, signal.SIGINT)
        await asyncio.Event().wait()


def test_a_batch_that_was_cut_off_by_ctrl_c_is_found_and_not_paid_for_twice(attack):
    server = CutOff(arrives=True)
    said, rows = attack(server)
    assert server.sizes == [50] and not rows and "the same command goes on from here" in said
    said, rows = attack(server)
    assert server.sizes == [50, 10] and Counter(r["status"] for r in rows) == {"ok": 60}
    assert len({(r["photo_id"], r["version"]) for r in rows}) == 60
    assert not server.batches and json.loads(attack.book.read_text()) == {}


def test_an_upload_that_never_arrived_is_made_again(attack):
    server = CutOff(arrives=False)
    attack(server)
    assert not server.sizes and len(json.loads(attack.book.read_text())) == 1
    said, rows = attack(server)
    assert "50 attempts never arrived" in said and server.sizes == [50, 10] and len(rows) == 60


def test_an_upload_that_was_refused_is_out_of_the_book(attack):
    class Refusing(Anthropic):
        def __call__(self, req):
            if req.method == "POST" and not self.asked["refused"]:
                self.asked["refused"] += 1
                error = {"type": "error", "error": {"type": "invalid_request_error", "message": "no"}}
                return httpx2.Response(400, json=error)
            return super().__call__(req)

    server = Refusing()
    said, rows = attack(server)
    assert "didn't take the attempts (HTTP 400)" in said and json.loads(attack.book.read_text()) == {}
    _, rows = attack(server)
    assert server.sizes == [50, 10] and len(rows) == 60


def test_batches_of_other_runs_are_left_alone(attack):
    server = CutOff(arrives=True)
    question = {"params": {"model": "claude-opus-5-5"}}
    server.batches["msgbatch_old"] = [question | {"custom_id": str(i)} for i in range(50)]
    attack(server)
    server.batches["msgbatch_new"] = [question | {"custom_id": f"upload-0123456789abcdef-{i}"} for i in range(50)]
    server.batches["msgbatch_few"] = [question | {"custom_id": f"upload-0123456789abcdef-{i}"} for i in range(9)]
    asked = server.asked
    _, rows = attack(server)
    assert server.sizes == [50, 10] and len(rows) == 60
    assert set(server.batches) == {"msgbatch_old", "msgbatch_new", "msgbatch_few"} and not asked["msgbatch_few"]


def test_a_batch_that_another_run_takes_away_in_the_meantime_is_none_of_ours(attack):
    class Busy(CutOff):
        """Another run deletes its batch between our look at the list and our question about it."""

        def _state(self, batch):
            if batch == "msgbatch_new":
                self.batches.pop(batch, None)
                error = {"type": "error", "error": {"type": "not_found_error", "message": "no such batch"}}
                return httpx2.Response(404, json=error)
            return super()._state(batch)

    server = Busy(arrives=True)
    attack(server)
    server.batches["msgbatch_new"] = [{"custom_id": str(i), "params": {"model": "claude-opus-5-5"}} for i in range(50)]
    _, rows = attack(server)
    assert server.sizes == [50, 10] and len(rows) == 60


def test_attempts_that_another_run_is_sending_are_not_sent(tmp_path, capsys):
    attempt = ("p", "original", "opus", 0)
    server, book = Anthropic(), Book(tmp_path / "r.batches.json")
    book.add("upload-0123456789abcdef", [attempt])

    async def photo(_):
        return make_jpeg()

    assert asyncio.run(batches.Batches(server.attacker(), book, photo, None).make([attempt])) is False
    assert not server.sizes and "another run" in capsys.readouterr().out


def test_what_was_sent_before_the_connection_broke_is_still_fetched(attack):
    class Breaking(Anthropic):
        def __call__(self, req):
            if req.method == "POST" and self.sizes:
                raise httpx2.ConnectError("gone")
            return super().__call__(req)

    said, rows = attack(Breaking(), runs=2)
    assert len(rows) == 50 and "70 attempts left, about $3.08 more" in said


def test_a_batch_nobody_knows_does_not_hold_up_the_others(attack):
    attack.book.write_text(json.dumps({"msgbatch_x": [["p0", "original", "opus", 0]]}))
    server = Anthropic()
    said, rows = attack(server)
    assert "doesn't know batch msgbatch_x" in said and attack.book.name in said
    assert len(rows) == 59 and list(json.loads(attack.book.read_text())) == ["msgbatch_x"]


def test_a_photo_that_was_withdrawn_leaves_no_result(attack):
    attack.book.write_text(json.dumps({"msgbatch_0": [["gone", "original", "opus", 0]]}))
    server = Anthropic(done_after=0)
    server.batches["msgbatch_0"] = [{"custom_id": "0", "params": {"model": "claude-opus-5-5"}}]
    said, rows = attack(server)
    assert "gone" not in {r["photo_id"] for r in rows} and server.deleted[0] == "msgbatch_0"


def test_a_run_with_other_attackers_leaves_a_batch_to_the_run_that_sent_it(attack):
    attack.book.write_text(json.dumps({"msgbatch_0": [["p0", "original", "opus", 0]]}))
    server = Anthropic(done_after=0)
    server.batches["msgbatch_0"] = [{"custom_id": "0", "params": {"model": "claude-opus-5-5"}}]
    said, rows = attack(server, attackers="fake")
    assert {r["attacker"] for r in rows} == {"fake"} and not server.deleted
    assert "1 attempts of opus are still at Anthropic, for a run with --attackers opus" in said
    said, rows = attack(server)
    assert "fetching 1 attempts" in said and server.deleted[0] == "msgbatch_0"
    assert Counter(r["attacker"] for r in rows) == {"fake": 60, "opus": 60}


def test_in_a_hurry_claude_is_asked_one_by_one(tmp_path, monkeypatch):
    asked = []

    def handler(req):
        asked.append(req.url.path)
        answer = Anthropic()._answer({"custom_id": "0", "params": json.loads(req.content)})
        return httpx2.Response(200, json=answer["result"]["message"])

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    claude = ClaudeAttacker(client=anthropic.AsyncAnthropic(api_key="k", http_client=http))
    monkeypatch.setattr(run_attack, "make_attacker", lambda spec, **_: claude)
    out = tmp_path / "r.jsonl"
    run_attack.main(_files(tmp_path, {"p": BLUE}) + ["--attackers", "opus", "--runs", "2", "--full-price", "-o", str(out)])
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert asked == ["/v1/messages"] * 2 and [r["cost_usd"] for r in rows] == [2 * OPUS_USD] * 2


# The money


class Paid:
    """An attacker whose attempts cost a few cents, some more than others."""

    name = "paid"

    def __init__(self):
        self.running = self.most = self.made = 0

    async def attack(self, image_jpeg, *, ocr_texts):
        self.made += 1
        cost = 0.02 + 0.01 * (self.made % 3)
        self.running += 1
        self.most = max(self.most, self.running)
        await asyncio.sleep(0.01 * (self.made % 4))
        self.running -= 1
        return AttackResult(Status.OK, guesses=[Guess(1.0, 1.0)], cost_usd=cost)


def _run(tmp_path, monkeypatch, attacker, *flags, versions=("original", "fix")):
    monkeypatch.setattr(run_attack, "make_attacker", lambda spec, **_: attacker)
    out = tmp_path / "r.jsonl"
    files = _files(tmp_path, {f"p{i}": BLUE for i in range(40)}, versions=versions)
    run_attack.main(files + ["--attackers", "x", "--runs", "3", "-o", str(out), *flags])
    return [json.loads(line) for line in out.read_text().splitlines()]


def test_many_at_once_still_keep_to_the_budget(tmp_path, monkeypatch):
    attacker = Paid()
    rows = _run(tmp_path, monkeypatch, attacker, "--budget-usd", "4")
    assert attacker.most > 20  # the slow tier needs them side by side
    assert 3.8 < sum(r["cost_usd"] for r in rows) <= 4.04


def test_full_price_and_an_empty_setting_mean_four_at_a_time(tmp_path, monkeypatch):
    monkeypatch.setenv("BYP_EVAL_CONCURRENCY", "")
    attacker = Paid()
    _run(tmp_path, monkeypatch, attacker, "--full-price", versions=("original",))
    assert attacker.most == 4 and attacker.made == 120


def test_a_run_that_ends_early_compares_like_with_like(tmp_path, monkeypatch):
    rows = _run(tmp_path, monkeypatch, Paid(), "--budget-usd", "4")
    tries = Counter((r["photo_id"], r["version"]) for r in rows)
    assert 80 < len(rows) < 240
    assert len(tries) == 80 and max(tries.values()) - min(tries.values()) == 1  # nobody twice before all have been once
    uneven = [p for p in {p for p, _ in tries} if tries[p, "original"] != tries[p, "fix"]]
    assert len(uneven) <= 1  # the photo at which the money ran out


def test_the_order_is_the_same_every_time_and_not_the_files():
    versions = [{"photo_id": f"p{i}", "version": v} for i in range(9) for v in ("original", "fix")]
    order = run_attack.in_order(versions, 2)
    assert order == run_attack.in_order(versions, 2) and len(set(order)) == 36
    assert [run for _, _, run in order] == [0] * 18 + [1] * 18
    photos = [p for p, _, _ in order[:18:2]]
    assert photos == [p for p, _, _ in order[1:18:2]] and photos != sorted(photos)


def test_money_set_aside_for_one_attacker_is_not_lost_to_another():
    made = Counter()

    def lane(name, n, usd, purse, **kw):
        async def make(group):
            await asyncio.sleep(0)
            made[name] += len(group)
            for _ in group:
                purse.pay(name, usd)
            return True

        return Lane(name, deque(range(n)), make, **kw)

    async def go():
        purse = Purse(2.0)
        # At first both look dear enough to use up the money. They aren't.
        lanes = [lane("cheap", 100, 0.004, purse, at_once=32), lane("batch", 30, 0.04, purse, together=True)]
        await run_lanes(lanes, purse)
        return purse.spent

    assert asyncio.run(go()) == pytest.approx(1.6) and made == {"cheap": 100, "batch": 30}


def test_ctrl_c_waits_for_what_is_paid_for_unless_it_is_written_down():
    async def go():
        back, asleep = [], asyncio.Event()

        async def single(group):
            asleep.set()
            await asyncio.sleep(0.05)
            back.extend(group)
            return True

        async def batch(group):
            await asyncio.sleep(60)

        lanes = [Lane("single", deque("abc"), single, 2), Lane("batch", deque("xyz"), batch, together=True)]
        running = asyncio.create_task(run_lanes(lanes, Purse()))
        await asleep.wait()
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(running, 5)
        return back, list(lanes[0].waiting)

    assert asyncio.run(go()) == (["a", "b"], ["c"])


@pytest.mark.parametrize("spec", ["gemini:gemini-3.1-pro", "search:gemini-99", "claude:claude-opus-99"])
def test_a_model_we_have_no_price_for_is_turned_away(spec, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    with pytest.raises(SystemExit, match="no price for"):
        run_attack.make_attacker(spec)


def test_the_reports_strong_attackers_exist(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    from eval import report

    source = open(report.__file__).read()
    default = source.split('"--strong", default="')[1].split('"')[0]
    for spec in set(default.split(",")) - {"opus-agent"}:  # done by hand
        run_attack.make_attacker(spec)


def test_the_book_survives_being_cut_off(tmp_path, monkeypatch):
    book = Book(tmp_path / "r.batches.json")
    book.add("b1", [("p", "original", "opus", 0)])

    def cut_off(*_):
        raise OSError

    monkeypatch.setattr(ledger.os, "replace", cut_off)
    with pytest.raises(OSError):
        book.add("b2", [("q", "original", "opus", 0)])
    assert Book(book.file).batches() == {"b1": [("p", "original", "opus", 0)]}


def test_two_runs_beside_each_other_keep_one_book(tmp_path):
    mine, yours = Book(tmp_path / "r.batches.json"), Book(tmp_path / "r.batches.json")
    mine.add("b1", [("p", "original", "opus", 0)])
    yours.add("b2", [("p", "original", "sonnet", 0)])
    mine.drop("b1")
    assert list(yours.batches()) == ["b2"]
