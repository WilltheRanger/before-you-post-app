"""End-to-end through the HTTP API with fake providers, plus the
"server writes nothing" test the plan asks to run in CI."""

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from byp.app import create_app
from byp.config import Settings
from byp.providers.base import AttackResult, Guess, Status
from byp.providers.fake import FakeOsm, FakeScorer, ScriptedAttacker
from byp.pipeline import CheckPipeline

from .conftest import make_jpeg

LAT, LON = 10.0001, -140.3102
FORM = {"lat": str(LAT), "lon": str(LON), "consent": "true", "age_18_plus": "true"}


def client(**overrides) -> TestClient:
    return TestClient(create_app(Settings(providers="fake", **overrides)))


def post(c, img: bytes, **form):
    data = {**FORM, **form}
    return c.post("/v1/check", files={"image": ("p.jpg", img, "image/jpeg")}, data=data)


def test_block_band_for_red_scene():
    r = post(client(), make_jpeg((220, 30, 30), seed=1), ocr_texts=json.dumps(["Test Street"]))
    assert r.status_code == 200
    body = r.json()
    assert body["band"] == "block" and body["passed"] is False
    assert "readable_location_text" in body["reasons"]
    assert {c["kind"] for c in body["clues"]} == {"house_number", "street_sign"}


def test_far_band_passes_for_blue_scene():
    body = post(client(), make_jpeg((30, 30, 220), seed=2)).json()
    assert body["band"] == "far" and body["passed"] is True


def test_response_never_contains_guess_location_or_clue_text():
    body = post(client(), make_jpeg((220, 30, 30), seed=3)).json()
    blob = json.dumps(body)
    assert "Test Street" not in blob and "1234" not in blob
    assert set(body) == {
        "request_id", "band", "passed", "reasons", "clues", "checklist_hits", "near_chance",
        "tested_against", "timings_ms", "hidden_data",
    }
    assert all(set(c) == {"kind", "box", "confirmed", "warning_only"} for c in body["clues"])
    for needle in ("10.0", "-140.3", "closest"):
        assert needle not in blob


@pytest.mark.parametrize(
    "form,code",
    [
        ({"consent": "false"}, 400),
        ({"age_18_plus": "false"}, 403),
        ({"mode": "video"}, 400),
        ({"lat": "123"}, 400),
        ({"ocr_texts": "not json"}, 400),
        ({"ocr_texts": '{"a": "b"}'}, 400),
        ({"ocr_texts": '["a", 1]'}, 400),
        ({"ocr_texts": '["Sample \\ud800 St"]'}, 400),  # half a character: no request to a model can hold it
    ],
)
def test_input_validation(form, code):
    assert post(client(), make_jpeg(seed=4), **form).status_code == code


def test_bad_image_rejected():
    r = post(client(), b"GIF89a....")
    assert r.status_code == 400


def test_weekly_photo_limit_and_hourly_client_limit():
    c = client()
    img = make_jpeg(seed=5)
    assert post(c, img).status_code == 200
    assert post(c, img).status_code == 200
    assert post(c, img).status_code == 429  # third scored check of the same photo this week
    c2 = client(checks_per_client_per_hour=2)
    assert post(c2, make_jpeg(seed=6)).status_code == 200
    assert post(c2, make_jpeg(seed=7)).status_code == 200
    assert post(c2, make_jpeg(seed=8)).status_code == 429


def test_spend_kill_switch():
    c = client(daily_spend_limit_usd=0.0)
    assert post(c, make_jpeg(seed=9)).status_code == 503


def test_refusal_returns_unknown_not_pass():
    s = Settings(providers="fake")
    pipe = CheckPipeline(
        settings=s, attacker=ScriptedAttacker(AttackResult(Status.REFUSED)), scorer=FakeScorer(0.0), osm=FakeOsm()
    )
    body = post(TestClient(create_app(s, pipe)), make_jpeg(seed=10)).json()
    assert body["band"] == "unknown" and body["passed"] is False


def test_ocr_street_name_blocks_even_when_attacker_misses_it():
    """On-device OCR read a street sign the attacker didn't mention."""
    s = Settings(providers="fake")
    far = AttackResult(Status.OK, guesses=[Guess(LAT + 5, LON)], clues=[])
    pipe = CheckPipeline(settings=s, attacker=ScriptedAttacker(far), scorer=FakeScorer(0.0), osm=FakeOsm({"example street"}))
    body = post(TestClient(create_app(s, pipe)), make_jpeg(seed=13), ocr_texts=json.dumps(["Example Street"])).json()
    assert body["passed"] is False and body["band"] == "block"
    assert body["clues"] == [{"kind": "street_sign", "box": None, "confirmed": True, "warning_only": False}]


def test_score_endpoint():
    c = client(score_endpoint=True)
    r = c.post(
        "/v1/score", files={"image": ("p.jpg", make_jpeg((30, 30, 220), seed=11), "image/jpeg")}, data=FORM
    )
    assert r.status_code == 200
    assert r.json()["near_chance"] == {"town": True, "street": True}


def test_score_alone_is_off_unless_the_server_turns_it_on():
    """It has no weekly limit per photo, so it would let anyone try one photo against many places."""
    files = {"image": ("p.jpg", make_jpeg((30, 30, 220), seed=11), "image/jpeg")}
    assert client().post("/v1/score", files=files, data=FORM).status_code == 404


def test_server_writes_nothing(tmp_path: Path, monkeypatch, caplog):
    """A check leaves no file, and no log line holds image bytes or coordinates."""
    import tempfile

    tmp = tmp_path / "tmp"
    tmp.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TMPDIR", str(tmp))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp))
    caplog.set_level(logging.DEBUG)
    before = set(_all_files(tmp_path))
    c = client()
    img = make_jpeg((220, 30, 30), seed=12)
    assert post(c, img, ocr_texts=json.dumps(["Test Street"])).status_code == 200
    after = set(_all_files(tmp_path))
    assert after - before == set()
    logs = caplog.text
    for needle in (f"{LAT}", f"{LON}", "10.000", "-140.31", "Test Street"):
        assert needle not in logs
    assert "check rid=" in logs  # the one line we do log


def _all_files(root: Path):
    try:
        return [p for p in root.rglob("*") if p.is_file()]
    except (PermissionError, OSError):
        return []


def test_deep_check_is_off_by_default_and_refused_when_not_enabled():
    from byp.config import Settings

    assert Settings().search_attack is False
    s = Settings(providers="fake")
    c = TestClient(create_app(s))
    form = {"lat": "10.0", "lon": "-140.3", "consent": "true", "age_18_plus": "true", "deep": "true"}
    r = c.post("/v1/check", files={"image": ("p.jpg", make_jpeg(seed=31), "image/jpeg")}, data=form)
    assert r.status_code == 400 and "deep" in r.json()["detail"]
