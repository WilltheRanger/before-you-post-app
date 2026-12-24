"""The one command that tries a whole fix against the real Google models, tried here against made-up ones."""

import json

import httpx
import numpy as np
import pytest
from PIL import Image

from byp.images import Box
from byp.providers.base import Status
from byp.providers.planner import EditStep, Plan
from scripts import live_test
from scripts.cost_of_a_fix import DRAWINGS, PLATE, SIGN, Drawing, FakeGemini, draw
from scripts.live_test import STEPS, complaints, door_or_shirt, main, side_by_side
from scripts.replay import porch

from .conftest import make_jpeg


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "a-key-nobody-has")
    monkeypatch.setenv("BYP_FINDERS", "fake")  # reads nothing on these drawings
    monkeypatch.setattr(live_test, "OUT", tmp_path)


@pytest.fixture
def online(monkeypatch):
    """What is on the other end of every connection that isn't given one of its own."""
    real = httpx.AsyncClient

    def answers(handler) -> None:
        class Wired(real):
            def __init__(self, **kwargs) -> None:
                super().__init__(**{"transport": httpx.MockTransport(handler), **kwargs})

        monkeypatch.setattr(httpx, "AsyncClient", Wired)

    return answers


class Google:
    """Says what it thinks of a request, as the real one does before it looks at the credits."""

    def __init__(self, wrong=lambda body: "") -> None:
        self.wrong, self.asked = wrong, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        name = request.url.path.rsplit("/", 1)[-1]
        self.asked.append(name)
        words = self.wrong(body.get("generateContentRequest", body))
        if words:
            return httpx.Response(400, json={"error": {"message": words}})
        if name == "decisions":
            return httpx.Response(402, json={"error": {"message": "Your credits are used up."}})
        return httpx.Response(200, json={"totalTokens": 1173})


# --- the rehearsal ------------------------------------------------------------------


async def test_a_rehearsal_asks_google_about_every_request_and_pays_for_none(online, capsys):
    online(google := Google())
    assert await main(["--rehearse", "--only", "porch,again,words"]) == 0
    said = capsys.readouterr().out
    assert said.count("  ok") == 3 and "LOOK" not in said and "refused" not in said and "$" not in said
    # Nothing is ever asked of a model that costs money: only what it would take.
    assert set(google.asked) == {"decisions", "gemini-3.8-flash:countTokens", "gemini-nano-banana-3:countTokens"}


async def test_a_rehearsal_shows_what_google_would_refuse(online, capsys):
    online(Google(lambda body: "No such shape." if "imageConfig" in body.get("generationConfig", {}) else ""))
    assert await main(["--rehearse", "--only", "porch"]) == 1
    said = capsys.readouterr().out
    assert "LOOK" in said and "edits thrown away: http_400" in said
    assert "gemini-nano-banana-3" in said and "refused with 400: No such shape." in said


async def test_a_refusal_that_the_fix_gets_over_still_counts_in_a_rehearsal(online, capsys):
    online(Google(lambda body: "No such question." if "decoy" in body.get("questions", {}) else ""))
    assert await main(["--rehearse", "--only", "plate"]) == 1
    assert "refused with 400: No such question." in capsys.readouterr().out


async def test_a_field_we_leave_out_after_being_told_is_no_problem(online, capsys):
    online(Google(lambda body: "Unknown parameter 'store'." if "questions" in body and "store" in body else ""))
    assert await main(["--rehearse", "--only", "porch"]) == 0
    assert "(expected)" in capsys.readouterr().out


# --- the real thing -----------------------------------------------------------------


@pytest.fixture
def drawings(monkeypatch):
    """Drawings in place of the app's samples, which the made-up Gemini couldn't read."""
    photos = {"porch.webp": DRAWINGS["front porch"], "row/car-plate.webp": Drawing((PLATE,))}
    monkeypatch.setattr(live_test, "sample", lambda name: draw(photos[name]))
    return photos


async def test_a_live_run_says_what_it_cost_and_keeps_the_pictures(online, drawings, capsys, tmp_path):
    online(gemini := FakeGemini(drawings["porch.webp"]))
    assert await main(["--only", "porch,again"]) == 0
    said = capsys.readouterr().out
    usd = sum(usd for _, usd in gemini.bills)
    assert said.count("  ok") == 2 and "cents" in said and f"${usd:.2f}" in said and "the slowest" in said
    assert {p.name for p in tmp_path.iterdir()} == {"porch.jpg", "again.jpg"}


async def test_the_app_plays_an_answer_that_passed(online, drawings, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(live_test, "RECORDINGS", tmp_path / "recordings")
    online(FakeGemini(drawings["porch.webp"]))
    assert await main(["--only", "porch,again", "--record"]) == 0
    assert capsys.readouterr().out.count("The app plays this answer now") == 1  # only the porch is a sample
    kept = json.loads((tmp_path / "recordings/porch.json").read_text())
    kinds = [line["type"] for line in kept["lines"]]
    assert kinds[0] == "found" and kinds[-1] == "result" and {"fixed", "checking"} <= set(kinds)
    result = kept["lines"][-1]
    assert result["after"]["passed"] and result["fixes"] and "timings_ms" not in result["after"]
    assert set(result) == {"type", *live_test.READ["result"]}  # the photo is a file of its own
    sizes = [Image.open(folder / "porch.webp").size for folder in (live_test.PHOTOS, tmp_path / "recordings")]
    assert sizes[0] == sizes[1]


def test_an_answer_that_took_two_rounds_can_be_played_too(monkeypatch, tmp_path):
    monkeypatch.setattr(live_test, "RECORDINGS", tmp_path)
    done = {"type": "result", "fixes": [], "not_fixed": [], "before": None, "after": {"passed": True, "timings_ms": {}}}
    tick = {"type": "fixed", "kind": "skyline", "box": [0, 0, 1, 1]}
    lines = [{"type": "found", "clues": []}, {"type": "checking"}, {"type": "again"}, tick, {"type": "checking"}, done]
    live_test.record("porch.webp", lines, make_jpeg())
    kept = json.loads((tmp_path / "porch.json").read_text())["lines"]
    assert [line["type"] for line in kept] == [line["type"] for line in lines]


async def test_an_answer_that_did_not_pass_is_not_for_the_app(online, drawings, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(live_test, "RECORDINGS", tmp_path / "recordings")
    gemini = FakeGemini(drawings["porch.webp"])
    online(lambda request: httpx.Response(400) if "nano-banana" in request.url.path else gemini(request))  # paints nothing
    assert await main(["--only", "porch", "--record"]) == 1
    assert "Not recorded" in capsys.readouterr().out and not (tmp_path / "recordings").exists()
    with pytest.raises(SystemExit):
        await main(["--rehearse", "--record"])


async def test_it_stops_when_the_credits_are_used_up(online, drawings, capsys):
    asked = []

    def broke(request):
        asked.append(request)
        return httpx.Response(402, json={"error": {"message": "Your credits are used up."}})

    online(broke)
    assert await main([]) == 2
    said = capsys.readouterr().out
    assert "used up" in said and "aistudio.google.com/billing" in said and "porch" not in said
    assert len(asked) < 25  # the first photo, and then no more


async def test_it_stops_at_its_budget(online, drawings, capsys):
    online(gemini := FakeGemini(drawings["porch.webp"]))
    assert await main(["--only", "porch", "--budget-usd", "0.06"]) == 1
    assert sum(usd for _, usd in gemini.bills) <= 0.06
    said = capsys.readouterr().out
    assert "no answer: We're out of checks for now" in said and "Stopped at the $0.06 budget" in said


async def test_answers_that_were_paid_for_only_come_back_when_asked_for(online, drawings, monkeypatch, tmp_path):
    monkeypatch.setenv("BYP_REPLAY_DIR", str(tmp_path / "kept"))

    async def bills(*args: str) -> int:
        online(gemini := FakeGemini(drawings["porch.webp"]))
        assert await main(["--only", "porch", *args]) == 0
        return len(gemini.bills)

    assert await bills("--replay") > 10 and await bills("--replay") == 0
    assert await bills() > 10  # before a demo, what Google said yesterday proves nothing


async def test_the_key_and_the_parts_are_checked_first(monkeypatch, capsys):
    with pytest.raises(SystemExit):
        await main(["--only", "porch,nonsense"])
    monkeypatch.setenv("GEMINI_API_KEY", "")
    assert await main([]) == 2 and "not set" in capsys.readouterr().out


# --- what counts as wrong -------------------------------------------------------------

PORCH, NOWHERE = STEPS[0], next(s for s in STEPS if not s.located)
FIXED = {"kind": "street_sign", "box": [0, 0, 1, 1], "action": "swapped"}


def answer(passed=True, reasons=(), fixes=(FIXED,), not_fixed=()) -> dict:
    after = {"passed": passed, "reasons": list(reasons)}
    return {"type": "result", "after": after, "fixes": list(fixes), "not_fixed": list(not_fixed)}


@pytest.mark.parametrize(
    ("step", "result", "still", "lost", "says"),
    [
        (PORCH, answer(), 0, [], ""),
        (NOWHERE, answer(False, ["no_location"]), 0, [], ""),
        (NOWHERE, answer(False, ["no_location", "readable_code"]), 0, [], "did not pass"),
        (PORCH, answer(False, ["clue_finder_error"]), 0, [], "clue_finder_error"),
        (PORCH, answer(fixes=[]), 0, [], "not changed: street_sign"),
        (PORCH, answer(fixes=[{**FIXED, "action": "filled"}]), 0, [], "without lettering: street_sign"),
        (PORCH, answer(not_fixed=[{"kind": "skyline", "reason": "still_found"}]), 0, [], "still there: skyline"),
        (PORCH, answer(not_fixed=[{"kind": "house", "reason": "part_of_the_scene"}]), 0, [], ""),
        (PORCH, answer(), 2, [], "2 real sign(s) can still be read"),
        (PORCH, answer(), 0, ["wrong_aspect", "wrong_aspect", "http_429"], "wrong_aspect x2, http_429 x1"),
        (PORCH, {"type": "error", "detail": "503 try later"}, 0, [], "no answer: 503 try later"),
    ],
)
def test_what_is_wrong_is_said_in_words(step, result, still, lost, says):
    wrong = complaints(step, result, still, lost)
    assert (says in "; ".join(wrong)) if says else wrong == []


class Planner:
    def __init__(self, *leads: bool | None) -> None:
        self.leads = list(leads)

    async def plan(self, rgb, candidates, decoys, grid_cutoff=None) -> Plan:
        assert [c.source for c in candidates] == ["unsure"]
        leads = self.leads.pop(0)
        if leads is None:
            return Plan(Status.ERROR, detail="http_500")
        return Plan(Status.OK, [EditStep("house_number", candidates[0].box, "blank", 0.9)] if leads else [])


async def test_a_house_number_counts_and_a_shirt_does_not():
    part = np.zeros((8, 8, 3), np.uint8), SIGN.box
    assert await door_or_shirt(Planner(True, False), part, part) == []
    assert await door_or_shirt(Planner(False, True), part, part) == [
        "a number on a front door does not count",
        "a number on a shirt counts as a clue",
    ]
    assert "http_500" in (await door_or_shirt(Planner(None, False), part, part))[0]


# --- its pictures -------------------------------------------------------------------


def test_the_samples_are_there_and_the_boxes_are_on_the_numbers():
    for step in STEPS:
        assert len(live_test.sample(step.photo)) > 10_000
    assert live_test.sample("porch.webp") == porch()
    rgb, box = live_test.shirt()
    for picture, at in ((rgb, box), (live_test.pixels(live_test.sample(live_test.DOOR)), live_test.DOOR_BOX)):
        inside = at.to_pixels(picture.shape[1], picture.shape[0])
        part = picture[inside[1] : inside[3], inside[0] : inside[2]]
        assert part.std() > 40  # letters on a plaque, not plain wall or cloth
    assert box == Box(0.33, 0.42, 0.67, 0.65)


def test_before_and_after_stand_side_by_side():
    photo = draw(Drawing(()))
    both = side_by_side(photo, photo)
    w, h = Image.open(live_test.io.BytesIO(photo)).size
    assert both.size == (2 * w + 12, h)
