import base64
import io
import json

import httpx
import numpy as np
import pytest
from byp.app import create_app
from byp.config import Settings
from byp.images import Box, encode_jpeg
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from .test_app import post
from .test_trap import synthetic


@pytest.fixture(autouse=True)
def _guess_mode(monkeypatch):
    # These cover the eval's guess-attack rules (BYP_ATTACK_MODE=flash); the app's default mode,
    # where Decisions is the attack, is covered in test_searchable.py.
    monkeypatch.setenv("BYP_ATTACK_MODE", "flash")

BOX = [0.32, 0.26, 0.51, 0.34]


def copy_with_mark():
    photo = synthetic()
    ImageDraw.Draw(photo).rectangle((295, 147, 410, 162), fill="#fbe1da")
    return photo


def request(client, photo=None, **overrides):
    form = {
        "consent": "true",
        "consent_edit": "true",
        "age_18_plus": "true",
        "box": json.dumps(BOX),
        "nano": "true",
    }
    return client.post(
        "/v1/enhance",
        files={"image": ("copy.jpg", photo or encode_jpeg(copy_with_mark()), "image/jpeg")},
        data={**form, **overrides},
    )


def test_validation_cannot_echo_private_form_data():
    client = TestClient(create_app(Settings()))
    marker = "NOT-A-COORDINATE-FIXTURE"
    r = post(client, encode_jpeg(synthetic()), lat=marker)
    assert r.status_code == 422 and marker not in r.text


def test_api_responses_are_never_cached_even_on_errors():
    from .test_edit_loop import post as fix

    client = TestClient(create_app(Settings(providers="fake")))
    photo = encode_jpeg(synthetic())
    checks = [post(client, photo), fix(client, photo), post(client, photo, lat="no"), request(client)]
    assert [r.status_code for r in checks] == [200, 200, 422, 404]
    assert all("no-store" in r.headers.get("cache-control", "") for r in checks)
    assert "no-store" in client.get("/healthz").headers["cache-control"]


def test_editor_requires_separate_consent_and_is_disabled_by_default():
    assert request(TestClient(create_app(Settings()))).status_code == 404
    client = TestClient(create_app(Settings(nano_edit=True, checks_per_client_per_hour=1)))
    for overrides, status in [
        ({"age_18_plus": "false"}, 403),
        ({"consent": "false"}, 400),
        ({"consent_edit": "false"}, 400),
        ({"box": "[0,0,1,1]"}, 400),
        ({"box": "[0.1,NaN,0.2,1]"}, 400),
        ({"box": "[1,1,0,0]"}, 400),
        ({"box": "[false,0.2,0.1,0.3]"}, 400),
        ({"nano": "false"}, 400),
    ]:
        assert request(client, **overrides).status_code == status
    r = request(client)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert "no-store" in r.headers["cache-control"]
    assert Image.open(io.BytesIO(r.content)).size == synthetic().size
    assert request(client).status_code == 429


def test_provider_not_configured_is_not_a_silent_fallback():
    c = TestClient(
        create_app(Settings(nano_edit=True, providers="live", gemini_api_key="fake", paid_providers=False))
    )
    assert request(c).status_code == 503
    assert request(c, geo="true", nano="false", box="").status_code == 404


def test_editor_rejects_files_still_carrying_private_metadata():
    original = copy_with_mark()
    raw = io.BytesIO()
    meta = Image.Exif()
    meta[315] = "NO-PRIVATE-NAME"
    original.save(raw, format="JPEG", exif=meta)
    r = request(TestClient(create_app(Settings(nano_edit=True))), photo=raw.getvalue())
    assert r.status_code == 400 and "NO-PRIVATE-NAME" not in r.text


@pytest.mark.parametrize("reply", ["ok", "safety", "bad_image", "shift", "empty", "timeout"])
async def test_nano_banana_receives_only_a_filled_crop_and_cannot_change_the_rest(reply):
    from byp.fix.enhance import NanoBanana, Unavailable, edit_region

    photo = copy_with_mark()
    seen = []

    def provider(req):
        seen.append(req)
        body = json.loads(req.content)
        assert req.url.path == "/v1beta/interactions" and req.headers["api-revision"] == "2026-05-20"
        assert body["model"] == "gemini-nano-banana-3" and body["store"] is False
        assert body["response_format"]["type"] == "image"
        assert len(body["input"]) == 2
        pic = next(p for p in body["input"] if p["type"] == "image")
        crop = Image.open(io.BytesIO(base64.b64decode(pic["data"])))
        assert crop.width == crop.height and crop.width < photo.width
        assert np.asarray(crop)[:, :, 0].mean() < 130
        if reply == "timeout":
            raise httpx.ReadTimeout("provider message must stay private")
        if reply == "safety":
            return httpx.Response(400, json={"error": {"message": "provider message must stay private"}})
        if reply == "shift":
            crop = Image.new("RGB", crop.size, "orange")
        elif reply == "ok":
            # Small change in the context, which the editor must never paste outside the hole.
            crop = Image.fromarray((np.asarray(crop).astype(int) + 3).clip(0, 255).astype("uint8"))
        data = b"invalid" if reply == "bad_image" else encode_jpeg(crop)
        return httpx.Response(
            200,
            json={
                "status": "completed",
                "steps": []
                if reply == "empty"
                else [
                    {
                        "type": "model_output",
                        "content": [
                            {
                                "type": "image",
                                "mime_type": "image/jpeg",
                                "data": base64.b64encode(data).decode(),
                            }
                        ],
                    }
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as client:
        editor = NanoBanana(Settings(gemini_api_key="fake", paid_providers=True), client)
        if reply == "ok":
            result = await edit_region(photo, Box(*BOX), editor)
            assert result.size == photo.size
            assert not np.array_equal(np.asarray(result)[152, 330], np.asarray(photo)[152, 330])
            assert np.array_equal(np.asarray(result)[:110], np.asarray(photo)[:110])
            assert np.array_equal(np.asarray(result)[:, 480:], np.asarray(photo)[:, 480:])
        else:
            with pytest.raises(Unavailable) as exc:
                await edit_region(photo, Box(*BOX), editor)
            assert "provider message" not in str(exc.value)
        assert len(seen) == 1


def test_no_geo_guess_or_failure_can_pass_when_trap_validation_requested():
    from byp.providers.base import AttackResult, Guess, Status

    from .test_app import LAT, LON

    class Trap:
        async def attack(self, jpeg, *, ocr_texts):
            assert jpeg.startswith(b"\xff\xd8") and not ocr_texts
            return self.result

    trap = Trap()
    img = encode_jpeg(Image.new("RGB", (300, 240), "blue"))
    for status, guesses, band in [
        (Status.ERROR, [], "unknown"),
        (Status.OK, [], "unknown"),
        (Status.OK, [Guess(LAT, LON)], "block"),
        (Status.OK, [Guess(LAT + 10, LON)], "far"),
    ]:
        trap.result = AttackResult(status, guesses)
        c = TestClient(create_app(Settings(), trap=trap))
        r = post(c, img, geo="true")
        assert r.json()["band"] == band
        assert r.json()["passed"] is (band == "far")
        assert str(LAT) not in r.text
    assert post(TestClient(create_app(Settings())), img, geo="true").status_code == 503


def test_daily_spend_is_reserved_while_a_check_is_in_flight():
    from byp.limits import SpendGuard

    now = [90000]
    guard = SpendGuard(0.10, clock=lambda: now[0])
    pending = guard.reserve(0.08)
    assert pending is not None and not guard.can_spend(0.03) and guard.reserve(0.03) is None
    pending.settle(0.01)
    assert guard.spent_today == pytest.approx(0.01) and guard.can_spend(0.08)
    other = guard.reserve(0.08)
    now[0] += 86400
    guard.record(0.05)
    other.settle(0.02)
    assert guard.spent_today == pytest.approx(0.05)


def test_geo_only_receives_the_exact_exported_bytes_and_abstains_on_failure():
    class Trap:
        def __init__(self):
            self.result = None
            self.seen = []

        def protect(self, jpeg):
            self.seen.append(jpeg)
            return self.result

    trap = Trap()
    settings = Settings(providers="fake", daily_spend_limit_usd=0.09, trap_cost_usd=0.04)
    client = TestClient(create_app(settings, trap=trap))
    original = encode_jpeg(synthetic(), quality=88)
    result = request(client, original, geo="true", nano="false")
    assert result.status_code == 503
    assert trap.seen == [original]
    trap.result = encode_jpeg(copy_with_mark(), quality=95)
    result = request(client, original, geo="true", nano="false")
    assert result.status_code == 200 and result.content == trap.result
    assert "no-store" in result.headers["cache-control"]
    assert request(client, original, geo="true", nano="false").status_code == 503
    assert len(trap.seen) == 2


def test_invalid_geo_spend_cannot_discount_the_checker():
    class Trap:
        async def attack(self, *args, **kwargs):
            pytest.fail("should not start")

    client = TestClient(create_app(Settings(providers="fake", trap_cost_usd=-0.01), trap=Trap()))
    assert post(client, encode_jpeg(synthetic()), geo="true").status_code == 503


def test_access_check_happens_before_decoding_and_edits_only_need_one_decode(monkeypatch):
    import importlib

    module = importlib.import_module("byp.app")
    original = module.decode_safely
    turns = []

    def watch(*args, **kwargs):
        turns.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(module, "decode_safely", watch)
    guarded = TestClient(create_app(Settings(turnstile_secret="test-only", nano_edit=True)))
    assert request(guarded).status_code == 403
    assert not turns
    allowed = TestClient(create_app(Settings(nano_edit=True)))
    assert request(allowed).status_code == 200
    assert len(turns) == 1


def test_health_reports_whether_original_upload_route_is_available():
    for enabled in (False, True):
        app = create_app(Settings(server_fix=enabled))
        assert TestClient(app).get("/healthz").json()["server_fix"] is enabled


def test_two_geoclip_roles_share_one_loaded_network(monkeypatch):
    import importlib

    module = importlib.import_module("byp.app")
    trap = object()
    monkeypatch.setattr(module, "build_local_attacker", lambda settings: pytest.fail("loaded twice"))
    app = create_app(Settings(local_attacker="geoclip", geoclip_trap=True), trap=trap)
    assert app.state.pipeline.local is trap


def test_malformed_spend_never_discounts_an_accepted_request():
    from byp.limits import SpendGuard

    guard = SpendGuard(0.5)
    for value in (float("inf"), float("nan"), -1.0):
        assert guard.reserve(value) is None
        assert not guard.can_spend(value)
        pending = guard.reserve(0.10)
        held = guard.spent_today
        pending.settle(value)
        assert guard.spent_today == held
        pending.settle(0.0)
        assert guard.spent_today == held


def test_server_rejects_localised_scene_drift_and_unverifiable_output():
    # The edit loop's misaligned() only guards against a reframed crop (it pastes back the boxes
    # alone), so its local-drift checks live in test_edit_loop.py; this covers /v1/enhance.
    from byp.fix.edit_loop import misaligned
    from byp.fix.enhance import consistent_context
    from byp.fix.fill import box_mask

    base = np.full((256, 256, 3), 125, np.uint8)
    _, xx = np.indices((256, 256))
    base[xx % 11 > 5] += 36
    box = Box(0.08, 0.12, 0.24, 0.28)
    mask = box_mask(256, 256, box)
    changed = base.copy()
    changed[mask] = 145
    assert consistent_context(base, changed, mask)
    shifted = changed.copy()
    shifted[180:216, 133:174] = 213
    assert not consistent_context(base, shifted, mask)
    assert misaligned(base, changed[:-1], [box], 18)
    assert not consistent_context(base, changed[:-1], mask)
    assert misaligned(base, np.full_like(base, np.nan, dtype=float), [box], 18)
    assert not consistent_context(base, changed, ~mask)


def test_static_copy_and_recheck_preserve_unmasked_structure():
    # The edit loop's misaligned() only guards against a reframed crop (it pastes back the boxes
    # alone), so its local-drift checks live in test_edit_loop.py; this covers /v1/enhance.
    from byp.fix.edit_loop import misaligned

    base = np.full((256, 256, 3), 145, np.uint8)
    base[:, ::5] = 160
    changed = base.copy()
    changed[60:100, 50:115] = 30
    recompressed = np.asarray(Image.open(io.BytesIO(encode_jpeg(Image.fromarray(changed), quality=88))))
    assert not misaligned(base, recompressed, [Box(0.19, 0.23, 0.46, 0.40)], 18)


def test_avoids_overwriting_global_pillow_limits(monkeypatch):
    from byp.images import decode_safely

    original = Image.open
    cap = Image.MAX_IMAGE_PIXELS

    def watch(*args, **kwargs):
        assert Image.MAX_IMAGE_PIXELS == cap
        return original(*args, **kwargs)

    monkeypatch.setattr(Image, "open", watch)
    decode_safely(encode_jpeg(synthetic()), max_bytes=1024**2, max_pixels=2048**2)
