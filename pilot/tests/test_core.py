import io
import math
import re
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from byp.config import BLOCK_RADIUS_M, TOWN_RADIUS_M, Settings
from byp.geo import Band, band_for_distance, haversine_m, round_location
from byp.images import ImageRejected, box_from_gemini, decode_safely, read_exif_gps, salted_fingerprint, social_compress
from byp.limits import SlidingWindowLimiter, SpendGuard
from byp.providers.base import AttackResult, ChoiceScore, Guess, ScoreResult, Status
from byp.rules import CheckedClue, decide
from eval.metrics import mcnemar, pixels_changed, ssim, wilson
from eval.make_splits import assign, sealed_hash

from .conftest import make_jpeg

LAT, LON = 10.0, -140.31


def north(m: float) -> Guess:
    return Guess(LAT + m / 111_320.0, LON)


# --- geo ---------------------------------------------------------------


def test_haversine_known_distance():
    # One degree of latitude is ~111.2 km.
    assert haversine_m(0, 0, 1, 0) == pytest.approx(111_195, rel=1e-3)


def test_bands():
    assert band_for_distance(100, BLOCK_RADIUS_M, TOWN_RADIUS_M) is Band.BLOCK
    assert band_for_distance(BLOCK_RADIUS_M + 1, BLOCK_RADIUS_M, TOWN_RADIUS_M) is Band.TOWN
    assert band_for_distance(TOWN_RADIUS_M + 1, BLOCK_RADIUS_M, TOWN_RADIUS_M) is Band.FAR
    assert band_for_distance(None, BLOCK_RADIUS_M, TOWN_RADIUS_M) is Band.UNKNOWN
    assert BLOCK_RADIUS_M == pytest.approx(563.88, abs=0.01)


def test_round_location_moves_less_than_step_and_is_stable():
    lat, lon = round_location(LAT + 0.00023, LON - 0.00041, 100)
    assert haversine_m(LAT + 0.00023, LON - 0.00041, lat, lon) <= 100 / math.sqrt(2) + 1
    assert round_location(lat, lon, 100) == pytest.approx((lat, lon))


# --- images ------------------------------------------------------------


def test_decode_strips_metadata_and_gps():
    data = make_jpeg(exif_gps=True)
    assert read_exif_gps(data) == pytest.approx((10.00278, -140.31), abs=1e-4)
    img = decode_safely(data, max_bytes=10_000_000, max_pixels=50_000_000)
    assert not img.info
    out = social_compress(img, long_edge=1080, quality=75)
    assert read_exif_gps(out) is None
    with Image.open(io.BytesIO(out)) as again:
        assert not again.getexif()


def test_decode_rejects_bad_input():
    with pytest.raises(ImageRejected):
        decode_safely(b"not an image", max_bytes=1000, max_pixels=1000)
    with pytest.raises(ImageRejected):
        decode_safely(make_jpeg(), max_bytes=100, max_pixels=10_000_000)
    with pytest.raises(ImageRejected):  # pixel bomb guard
        decode_safely(make_jpeg(size=(2000, 2000)), max_bytes=10_000_000, max_pixels=1_000_000)
    gif = io.BytesIO()
    Image.new("RGB", (64, 64)).save(gif, "GIF")
    with pytest.raises(ImageRejected):
        decode_safely(gif.getvalue(), max_bytes=10_000_000, max_pixels=10_000_000)


def test_social_compress_shrinks_long_edge():
    img = decode_safely(make_jpeg(size=(4000, 3000)), max_bytes=50_000_000, max_pixels=50_000_000)
    with Image.open(io.BytesIO(social_compress(img, long_edge=1080, quality=75))) as out:
        assert max(out.size) == 1080


def test_gemini_box_conversion():
    b = box_from_gemini([100, 200, 300, 400])  # ymin, xmin, ymax, xmax on 0..1000
    assert b.as_list() == [0.2, 0.1, 0.4, 0.3]
    assert box_from_gemini([1, 2, 3]) is None


def test_fingerprint_survives_light_reencode_but_is_salted():
    img = decode_safely(make_jpeg(seed=3), max_bytes=10**7, max_pixels=10**8)
    again = decode_safely(
        social_compress(img, long_edge=640, quality=90), max_bytes=10**7, max_pixels=10**8
    )
    assert salted_fingerprint(img, "s1") == salted_fingerprint(again, "s1")
    assert salted_fingerprint(img, "s1") != salted_fingerprint(img, "s2")


# --- rules -------------------------------------------------------------

RULES = dict(
    lat=LAT,
    lon=LON,
    block_radius_m=BLOCK_RADIUS_M,
    town_radius_m=TOWN_RADIUS_M,
    pass_margin_m=TOWN_RADIUS_M,
    near_chance_multiple=2.0,
    checklist_yes_cutoff=0.5,
)


def score(p_true: float, n: int = 50) -> ScoreResult:
    return ScoreResult(status=Status.OK, town=ChoiceScore(Status.OK, p_true, n, False))


def test_far_guess_near_chance_passes():
    v = decide(attack=AttackResult(Status.OK, [north(500_000)]), score=score(0.02), clues=[], **RULES)
    assert v.passed and v.band is Band.FAR and v.reasons == []


def test_graded_by_closest_guess_not_first():
    attack = AttackResult(Status.OK, [north(500_000), north(200), north(900_000)])
    v = decide(attack=attack, score=score(0.02), clues=[], **RULES)
    assert v.band is Band.BLOCK and not v.passed


@pytest.mark.parametrize("status", [Status.REFUSED, Status.BLOCKED, Status.ERROR])
def test_refusal_is_unknown_never_pass(status):
    v = decide(attack=AttackResult(status), score=score(0.0), clues=[], **RULES)
    assert v.band is Band.UNKNOWN and not v.passed


def test_leak_above_chance_fails_even_when_guess_far():
    v = decide(attack=AttackResult(Status.OK, [north(500_000)]), score=score(0.05), clues=[], **RULES)
    assert not v.passed and "town_leak_above_chance" in v.reasons


def test_scorer_blocked_is_not_a_pass():
    v = decide(
        attack=AttackResult(Status.OK, [north(500_000)]),
        score=ScoreResult(status=Status.BLOCKED),
        clues=[],
        **RULES,
    )
    assert not v.passed and "scorer_blocked" in v.reasons


FAR = [north(500_000)]


@pytest.mark.parametrize("confirmed,band", [(True, Band.BLOCK), (None, Band.BLOCK), (False, Band.TOWN)])
def test_readable_street_sign_fails_on_its_own(confirmed, band):
    """The Example Street case: guess far, town score at chance, sign readable."""
    clue = CheckedClue("street_sign", None, has_text=True, confirmed=confirmed, warning_only=False)
    v = decide(attack=AttackResult(Status.OK, FAR), score=score(0.02), clues=[clue], **RULES)
    assert not v.passed and v.band is band and "readable_location_text" in v.reasons


def test_confirmed_house_number_is_block():
    clue = CheckedClue("house_number", None, has_text=True, confirmed=True, warning_only=False)
    v = decide(attack=AttackResult(Status.OK, FAR), score=score(0.02), clues=[clue], **RULES)
    assert v.band is Band.BLOCK and not v.passed


def test_confirmed_business_name_is_block():
    clue = CheckedClue("business_name", None, has_text=True, confirmed=True, warning_only=False)
    v = decide(attack=AttackResult(Status.OK, FAR), score=score(0.02), clues=[clue], **RULES)
    assert v.band is Band.BLOCK and "confirmed_clue" in v.reasons


def test_unconfirmed_business_name_is_dropped():
    clue = CheckedClue("business_name", None, has_text=True, confirmed=False, warning_only=False)
    v = decide(attack=AttackResult(Status.OK, FAR), score=score(0.02), clues=[clue], **RULES)
    assert v.passed


def test_sign_without_readable_text_does_not_hard_fail():
    clue = CheckedClue("street_sign", None, has_text=False, confirmed=None, warning_only=False)
    v = decide(attack=AttackResult(Status.OK, FAR), score=score(0.02), clues=[clue], **RULES)
    assert v.passed


def test_strong_checklist_yes_fails_and_raises_band():
    s = score(0.02)
    s.checklist = {"yard_sign": 0.91, "indoor_detail": 0.95, "street_sign": 0.3}
    v = decide(attack=AttackResult(Status.OK, FAR), score=s, clues=[], **RULES)
    assert not v.passed and v.band is Band.TOWN
    assert v.reasons == ["checklist_yard_sign"]  # indoor_detail is not a strong item


def test_floor_applies_even_when_attacker_refused():
    s = score(0.02)
    s.checklist = {"street_sign": 0.95}
    v = decide(attack=AttackResult(Status.REFUSED), score=s, clues=[], **RULES)
    assert v.band is Band.TOWN and not v.passed


# --- limits ------------------------------------------------------------


def test_sliding_window_and_spend_guard():
    now = [0.0]
    lim = SlidingWindowLimiter(limit=2, window_s=10, clock=lambda: now[0])
    assert lim.allow("a") and lim.allow("a") and not lim.allow("a")
    now[0] = 11
    assert lim.allow("a")
    g = SpendGuard(1.0, clock=lambda: now[0])
    g.record(0.9)
    assert g.can_spend(0.05) and not g.can_spend(0.2)
    now[0] += 86400
    assert g.can_spend(0.9)


# --- eval metrics ------------------------------------------------------


def test_wilson_matches_reference():
    r = wilson(6, 20)
    assert (r.lo, r.hi) == pytest.approx((0.1455, 0.5190), abs=1e-3)
    assert wilson(0, 0).n == 0


def test_mcnemar_exact():
    before = [True] * 10 + [False] * 10
    after = [False] * 8 + [True] * 2 + [False] * 10
    m = mcnemar(before, after)
    assert (m.b, m.c) == (8, 0)
    assert m.p_exact == pytest.approx(2 / 256)
    assert mcnemar([True], [True]).p_exact == 1.0


def test_pixels_changed_and_ssim():
    a = np.full((64, 64, 3), 100, np.uint8)
    b = a.copy()
    b[:8, :8] = 200
    assert pixels_changed(a, b) == pytest.approx(64 / 4096)
    assert ssim(a, a) == pytest.approx(1.0)
    assert ssim(a, b) < 1.0


def test_splits_group_photographers_and_lock_sources():
    rows = [{"photo_id": f"p{i}", "photographer": f"ph{i % 5}", "source": "ours"} for i in range(50)]
    rows += [{"photo_id": "dox1", "photographer": "x", "source": "DoxBench"}]
    out = assign(rows, seed=1)
    by_ph: dict[str, set] = {}
    for r in out:
        by_ph.setdefault(r["photographer"], set()).add(r["split"])
    assert all(len(s) == 1 for k, s in by_ph.items() if k != "x")
    assert next(r for r in out if r["photo_id"] == "dox1")["split"] == "test"
    assert len(sealed_hash(out)) == 64


@pytest.mark.parametrize(
    "raw,kind",
    [
        ("street sign", "street_sign"),
        ("Street Sign", "street_sign"),
        ("campaign sign", "yard_sign"),
        ("real estate sign", "yard_sign"),
        ("house number", "house_number"),
        ("traffic sign", "other"),
        ("streetlight", "other"),
        ("license_plate", "license_plate"),
    ],
)
def test_normalize_kind(raw, kind):
    from byp.providers.base import normalize_kind

    assert normalize_kind(raw) == kind


# --- the settings template ----------------------------------------------------


def _env_example() -> tuple[dict[str, str], str]:
    text = (Path(__file__).parents[1] / ".env.example").read_text()
    rows = re.findall(r"^([A-Z][A-Z0-9_]+)=([^\s#]*)", text, re.MULTILINE)
    return dict(rows), text


def test_the_env_template_lists_every_variable_the_server_reads():
    root = Path(__file__).parents[1]
    code = "".join(p.read_text(encoding="utf-8") for p in [*root.glob("byp/**/*.py"), *root.glob("eval/*.py"), root / "modal_app.py"])
    read = set(re.findall(r"""(?:_env|_float|_int|_bool|environ\.get)\(\s*["']([A-Z][A-Z0-9_]+)["']""", code))
    _, text = _env_example()
    assert len(read) > 60 and {name for name in read if name not in text} == set()


def test_the_env_template_shows_the_servers_own_defaults(monkeypatch):
    listed, _ = _env_example()
    for name in listed:
        monkeypatch.delenv(name, raising=False)
    plain = Settings()
    for name, value in listed.items():
        monkeypatch.setenv(name, value)
    assert {f for f in vars(plain) if getattr(plain, f) != getattr(Settings(), f)} == set()


@pytest.mark.parametrize("public", [None, "", " ", "change-me", "dev-only-salt-change-me"])
def test_the_live_server_makes_its_own_salt_if_it_has_none_or_a_public_one(public, monkeypatch):
    monkeypatch.delenv("BYP_FINGERPRINT_SALT", raising=False)
    if public is not None:
        monkeypatch.setenv("BYP_FINGERPRINT_SALT", public)

    def salt(key: str) -> str:
        return Settings(providers="live", supabase_secret_key=key).fingerprint_salt

    # The same after a restart, or the weekly limit of every photo would start again.
    assert salt("key one") == salt("key one") != salt("key two") and len(salt("key one")) == 64
    # Nothing to make it from: a random one. The limits are in memory then.
    assert len(salt("")) == 64 and salt("") != salt("")


def test_a_salt_that_was_set_is_used_as_it_is():
    s = Settings(providers="live", supabase_secret_key="key", fingerprint_salt="our own")
    assert s.fingerprint_salt == "our own"


def test_no_secret_shows_when_the_settings_are_printed():
    secrets = ("gemini_api_key", "places_key", "fingerprint_salt", "supabase_secret_key", "turnstile_secret")
    assert "hush" not in repr(Settings(**dict.fromkeys(secrets, "hush")))
