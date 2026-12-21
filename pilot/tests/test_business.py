"""Only the evidence of a match, never the business or its location, reaches a phone."""

from __future__ import annotations

import json

import httpx
import pytest
from byp.app import create_app
from byp.config import Settings
from byp.limits import CallBudget, SpendGuard
from byp.pipeline import CheckPipeline
from byp.providers.base import AttackResult, ClueFinding, Guess, Status
from byp.providers.fake import FakeOsm, FakeScorer, ScriptedAttacker
from fastapi.testclient import TestClient

from .conftest import make_jpeg
from .test_app import LAT, LON, post


@pytest.fixture(autouse=True)
def _guess_mode(monkeypatch):
    # These cover the eval's guess-attack rules (BYP_ATTACK_MODE=flash); the app's default mode,
    # where Decisions is the attack, is covered in test_searchable.py.
    monkeypatch.setenv("BYP_ATTACK_MODE", "flash")

NAME = "QZX Sample Mart"


def cited(name):
    citation = {"type": "place_citation", "name": name, "url": "https://maps.example/fixture"}
    return {
        "status": "completed",
        "steps": [
            {
                "type": "model_output",
                "content": [{"type": "text", "text": "prose is not evidence", "annotations": [citation]}],
            }
        ],
    }


def test_overture_index_only_matches_a_nearby_name_in_its_coverage(tmp_path):
    from byp.business import Overture, index_places

    index = tmp_path / "places.db"
    feature = {
        "properties": {"names": {"primary": "Qžx Sample-Mart"}},
        "geometry": {"type": "Point", "coordinates": [LON, LAT]},
    }
    index_places([feature], index, (LON - 1, LAT - 1, LON + 1, LAT + 1))
    overture = Overture(str(index))
    assert overture.lookup(NAME, LAT, LON, 500)
    assert overture.lookup(NAME, LAT + 0.4, LON, 500) is False
    assert overture.lookup("Mart", LAT, LON, 500) is False
    assert overture.lookup(NAME, LAT + 1, LON, 500) is None
    assert Overture("").lookup(NAME, LAT, LON, 500) is None


@pytest.mark.parametrize(
    "source,expected",
    [
        ("overture", "near"),
        ("places", "near"),
        ("maps", "searchable"),
        ("miss", "miss"),
        ("refusal", "unknown"),
        ("invalid", "unknown"),
        ("timeout", "unknown"),
    ],
)
async def test_three_independent_probes_require_grounded_evidence(tmp_path, source, expected):
    from byp.business import BusinessChecks, index_places

    index = tmp_path / "places.db"
    feature = {
        "properties": {"names": {"primary": NAME}},
        "geometry": {"type": "Point", "coordinates": [LON, LAT]},
    }
    index_places([feature] if source == "overture" else [], index, (LON - 1, LAT - 1, LON + 1, LAT + 1))
    seen = set()

    def handler(request):
        body = json.loads(request.content)
        seen.add(request.url.host)
        assert NAME not in str(request.url)
        if request.url.host == "places.googleapis.com":
            assert request.url.path.endswith("places:searchText")
            assert body["textQuery"] == NAME and body["locationBias"]["circle"]["radius"] == 500
            assert "places.location" in request.headers["x-goog-fieldmask"]
            return httpx.Response(
                200,
                json={
                    "places": [
                        {
                            "displayName": {"text": NAME},
                            "location": {
                                "latitude": LAT if source == "places" else LAT + 2,
                                "longitude": LON,
                            },
                        },
                        {
                            "displayName": {"text": "QZX Other Mart"},
                            "location": {"latitude": LAT, "longitude": LON},
                        },
                    ]
                },
            )
        assert request.url.path == "/v1beta/interactions"
        assert request.headers["api-revision"] == "2026-05-20"
        assert body["store"] is False and body["tools"] == [{"type": "google_maps"}]
        assert str(LAT) not in str(body) and str(LON) not in str(body)
        assert NAME not in body["system_instruction"]
        assert json.dumps([NAME]) in body["input"]
        if source == "timeout":
            raise httpx.ReadTimeout("timeout")
        if source == "refusal":
            return httpx.Response(400, json={"error": "SAFETY"})
        if source == "invalid":
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": NAME}]}}]})
        return httpx.Response(200, json=cited(NAME if source == "maps" else "Other"))

    s = Settings(gemini_api_key="fake", places_key="fake", overture_index=str(index), paid_providers=True)
    budget, spend = CallBudget(2), SpendGuard(1)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        probes = BusinessChecks(s, budget, spend, client=client)
        assert (await probes.check(NAME, LAT, LON, 500)).value == expected
        assert len(seen) == 2 and budget.left() == 0 and spend.spent_today > 0
        assert (await probes.check("another", LAT, LON, 500)).value == "unknown"


@pytest.mark.parametrize(
    "status,band,reason",
    [
        ("near", "block", "confirmed_clue"),
        ("unknown", "unknown", "business_lookup_unknown"),
        ("searchable", "town", "business_searchable"),
        ("miss", "far", None),
    ],
)
def test_duplicate_ocr_and_attack_share_one_probe_and_never_echo_text(status, band, reason, caplog):
    from byp.business import Match

    class Probe:
        calls = 0

        async def check(self, name, lat, lon, radius):
            self.calls += 1
            return Match(status)

    probe = Probe()
    attack = AttackResult(Status.OK, [Guess(LAT + 6, LON)], [ClueFinding("business_name", NAME, None)])
    s = Settings()
    pipe = CheckPipeline(
        settings=s, attacker=ScriptedAttacker(attack), scorer=FakeScorer(0), osm=FakeOsm(), business=probe
    )
    response = post(TestClient(create_app(s, pipe)), make_jpeg(), ocr_texts=json.dumps([NAME, NAME]))
    body = response.json()
    assert probe.calls == 1
    assert body["band"] == band and body["passed"] is (reason is None)
    if reason:
        assert reason in body["reasons"]
    assert NAME not in response.text + caplog.text


def test_no_guess_and_a_single_digit_at_the_end_cannot_pass():
    s = Settings()
    for guesses, ocr in [([], []), ([Guess(LAT + 6, LON)], ["word"] * 10 + ["8"])]:
        pipe = CheckPipeline(
            settings=s,
            attacker=ScriptedAttacker(AttackResult(Status.OK, guesses)),
            scorer=FakeScorer(0),
            osm=FakeOsm(),
        )
        body = post(TestClient(create_app(s, pipe)), make_jpeg(), ocr_texts=json.dumps(ocr)).json()
        assert not body["passed"]


def test_missing_street_or_embedded_address_fails_closed():
    class NoStreet(FakeOsm):
        async def nearby_streets(self, *args):
            return [], None

    s = Settings()
    far = AttackResult(Status.OK, [Guess(LAT + 6, LON)])
    for osm, txt, band in [
        (NoStreet(), [], "unknown"),
        (FakeOsm(), ["DOOR 123 QZX STREET STE 1"], "town"),
        (FakeOsm(), ["# 1"], "town"),
    ]:
        pipe = CheckPipeline(settings=s, attacker=ScriptedAttacker(far), scorer=FakeScorer(0), osm=osm)
        body = post(TestClient(create_app(s, pipe)), make_jpeg(), ocr_texts=json.dumps(txt)).json()
        assert body["band"] == band and not body["passed"]
    # Screenshots deliberately have no street question.
    body = post(TestClient(create_app(s)), make_jpeg((25, 12, 233)), mode="screenshot").json()
    assert body["passed"]


def test_bad_or_unscored_choices_do_not_count_as_chance():
    from byp.providers.base import ChoiceScore

    for value, n in [
        (-1, 3),
        (2, 3),
        (0.1, 1),
        (float("nan"), 5),
        (0.1, None),
        (0.1, 3.5),
        ("0.1", 3),
        (False, 3),
    ]:
        assert ChoiceScore(Status.OK, value, n).near_chance(2) is None


async def test_address_mislabelled_as_a_business_still_fails():
    attack = AttackResult(Status.OK, [Guess(LAT + 6, LON)], [ClueFinding("business_name", "QZX RD #4", None)])
    pipe = CheckPipeline(
        settings=Settings(), attacker=ScriptedAttacker(attack), scorer=FakeScorer(0), osm=FakeOsm(set())
    )
    result = await pipe.run(make_jpeg(), lat=LAT, lon=LON)
    assert not result.verdict.passed and "readable_location_text" in result.verdict.reasons


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), 95])
async def test_invalid_guess_cannot_pass_as_far(invalid):
    attack = AttackResult(Status.OK, [Guess(invalid, LON)])
    pipe = CheckPipeline(
        settings=Settings(), attacker=ScriptedAttacker(attack), scorer=FakeScorer(0), osm=FakeOsm(set())
    )
    result = await pipe.run(make_jpeg(), lat=LAT, lon=LON)
    assert not result.verdict.passed and result.verdict.band.value == "unknown"


@pytest.mark.parametrize(
    "text",
    [
        "St.",
        "TEST RD #4",
        "RÉSERVE AVENUE",
        "２９Ａ",
        "Apt 7, TEST LANE (N)",
        "Teststraat",
        "Teststraße",
        "Rue de Test",
        "Calle Test",
        "123 示例路",
        "测试街",
    ],
)
def test_unicode_and_partial_address_cannot_be_downgraded_to_an_unmatched_business(text):
    from byp.pipeline import classify_ocr
    from byp.providers.base import HARD_TEXT_CLUES

    assert classify_ocr(text) in HARD_TEXT_CLUES


async def test_a_search_does_not_probe_the_same_name_twice_or_double_the_paid_limit():
    from byp.business import Match

    class Probe:
        def __init__(self):
            self.calls = 0

        async def check(self, *args):
            self.calls += 1
            return Match.MISS

    probe = Probe()
    findings = [ClueFinding("business_name", NAME + suffix, None) for suffix in ("A", "B", "C", "D")]
    far = [Guess(LAT + 6, LON)]
    pipe = CheckPipeline(
        settings=Settings(),
        attacker=ScriptedAttacker(AttackResult(Status.OK, far, findings[:2])),
        scorer=FakeScorer(0),
        osm=FakeOsm(),
        business=probe,
        searcher=ScriptedAttacker(AttackResult(Status.OK, far, findings[1:])),
    )
    result = await pipe.run(make_jpeg(), lat=LAT, lon=LON, mode="photo", deep=True)
    assert not result.verdict.passed
    assert "business_lookup_unknown" in result.verdict.reasons
    assert probe.calls == 3


async def test_missing_overture_coverage_still_uses_independent_positive_map_evidence():
    from byp.business import BusinessChecks, Match

    def handler(request):
        assert request.url.host != "places.googleapis.com"
        return httpx.Response(200, json=cited(NAME))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        s = Settings(gemini_api_key="fake", places_key="", paid_providers=True)
        calls = CallBudget(1)
        check = BusinessChecks(s, calls, SpendGuard(1), client)
        assert await check.check(NAME, LAT, LON, 500) is Match.SEARCHABLE
        assert calls.left() == 0
        assert await check.check(NAME, LAT, LON, 500) is Match.UNKNOWN


async def test_deep_search_without_a_guess_is_unknown_even_when_the_prescreen_guessed():
    far = AttackResult(Status.OK, [Guess(LAT + 6, LON)])
    pipe = CheckPipeline(
        settings=Settings(),
        attacker=ScriptedAttacker(far),
        scorer=FakeScorer(0),
        osm=FakeOsm(),
        searcher=ScriptedAttacker(AttackResult(Status.OK, [])),
    )
    result = await pipe.run(make_jpeg(), lat=LAT, lon=LON, mode="photo", deep=True)
    assert not result.verdict.passed and result.verdict.band.value == "unknown"


async def test_server_fix_reuses_name_checks_across_all_editor_rounds():
    from byp.business import Match

    from .test_edit_loop import NEAR, SIGN, loop

    class Count:
        calls = 0

        async def check(self, *args):
            self.calls += 1
            return Match.NEAR

    finder = Count()
    attack = AttackResult(Status.OK, NEAR, [ClueFinding("business_name", NAME, SIGN)])
    editor, _ = loop([attack])
    editor.check.business = finder
    result = await editor.run(make_jpeg(seed=26), lat=LAT, lon=LON)
    assert result.rounds > 1 and not result.after.verdict.passed
    assert finder.calls == 1


async def test_fill_finder_uses_merchant_probes_when_osm_misses():
    from byp.business import Match

    from .test_fix import NUMBER, Region, busy_photo, fixer

    class Merchant:
        async def check(self, *args):
            return Match.SEARCHABLE

    editor = fixer(
        [Region("business_name", NUMBER, NAME)],
        [AttackResult(Status.OK, [Guess(LAT + 6, LON)])],
        osm=FakeOsm(set()),
    )
    editor.check.business = Merchant()
    result = await editor.run(busy_photo([NUMBER]), lat=LAT, lon=LON)
    assert [fix.kind for fix in result.fixes] == ["business_name"]
