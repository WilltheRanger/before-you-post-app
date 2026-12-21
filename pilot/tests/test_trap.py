"""No network, backbone, photos or real locations required for the ordinary tests."""

import io

import numpy as np
import pytest
from byp.images import encode_jpeg, social_compress
from PIL import Image, ImageDraw


@pytest.fixture(autouse=True)
def _guess_mode(monkeypatch):
    # These cover the eval's guess-attack rules (BYP_ATTACK_MODE=flash); the app's default mode,
    # where Decisions is the attack, is covered in test_searchable.py.
    monkeypatch.setenv("BYP_ATTACK_MODE", "flash")


def synthetic():
    image = Image.new("RGB", (864, 512), "#5799b6")
    draw = ImageDraw.Draw(image)
    draw.rectangle((420, 221, 439, 512), fill="#787a7b")
    draw.rectangle((188, 100, 702, 235), fill="#1a6752", outline="#eeeeee", width=5)
    draw.rectangle((64, 319, 263, 405), fill="#ad9052")
    return image


def test_acceptance_requires_both_encodings_and_rejects_missing_scores():
    from byp.fix.trap import improves

    start = [(0.02, 5.0), (0.018, 5.4)]
    assert improves(start, [(0.010, 6.5), (0.011, 5.6)])
    assert not improves(start, [(0.003, 6.5), (0.019, 5.7)])
    assert not improves(start, [(0.013, 4.2), (0.010, 5.6)])
    assert not improves(start, [(0.010, 5.6)])
    assert not improves(start, [(float("nan"), 5.6), (0.011, 5.6)])
    assert not improves([], [])


def test_projected_delta_does_not_move_the_subject_or_paint_the_margins():
    from byp.fix.trap import EPSILON, apply_delta

    for image in (synthetic(), synthetic().transpose(Image.Transpose.ROTATE_90)):
        changed = apply_delta(image, np.full((224, 224), 1.0e4, np.float32))
        diff = np.asarray(changed).astype(float) - np.asarray(image)
        assert np.abs(diff).max() == EPSILON
        assert diff[0, 0, 1] == 0
        assert (diff[:, :, 0] == diff[:, :, 2]).all()
        assert changed.size == image.size


@pytest.mark.parametrize("portrait", [False, True])
def test_trap_respects_smooth_sky_and_leaves_no_straight_edge_at_the_model_crop(portrait):
    from byp.fix.trap import apply_delta

    image = synthetic()
    if portrait:
        image = image.transpose(Image.Transpose.ROTATE_90)
    delta = np.full((224, 224), 7.0, np.float32)
    changed = apply_delta(image, delta)
    diff = np.abs(np.asarray(changed).astype(float) - np.asarray(image))
    if portrait:
        diff = np.rot90(diff, -1)
    margin = (diff.shape[1] - diff.shape[0]) // 2
    assert diff[:50, margin:-margin].max() <= 1
    assert diff[:, margin : margin + 3].max() == 0
    assert diff[:, -margin - 3 : -margin].max() == 0
    assert diff[85:120, 290:375].max() > 1


def test_even_a_textureless_scene_has_no_large_visible_grain():
    from byp.fix.trap import apply_delta

    image = Image.new("RGB", (960, 640), (76, 160, 201))
    delta = np.random.default_rng(763).normal(0, 9, (224, 224)).astype(np.float32)
    diff = np.abs(np.asarray(apply_delta(image, delta)).astype(float) - np.asarray(image))
    assert diff.max() <= 1
    assert diff.mean() <= 0.6


def test_stress_check_counts_abstentions_and_detects_compression_regressions():
    from scripts.bench_trap import compare

    class Unstable:
        def __init__(self):
            self.calls = 0

        def protect(self, raw):
            self.calls += 1
            return raw if self.calls == 1 else None

        def measure(self, views):
            assert len(views) == 4
            if self.calls == 1:
                self.calls += 1
                return [(1, 3)] * 4
            return [(0.1, 4), (0.4, 5), (0.99, 6), (0.8, 2)]

    raw = encode_jpeg(synthetic())
    totals = compare(Unstable(), [raw, raw])
    assert totals["attempts"] == 2 and totals["accepted"] == 1
    assert totals["held_out"] == 0 and totals["worst_ratio"] == pytest.approx(0.4)


def test_constant_model_never_produces_a_certified_edit():
    torch = pytest.importorskip("torch")
    from byp.fix.trap import GeoClipTrap

    class Constant(torch.nn.Module):
        def preprocess_image(self, image):
            return torch.zeros(1, 3, 224, 224)

        def forward(self, tensor):
            return tensor.mean(dim=(2, 3)) * 0 + 1

    model = torch.nn.Module()
    model.register_buffer("gps_gallery", torch.zeros(10, 2))
    model.register_buffer("logit_scale", torch.tensor(0.0))
    model.location_encoder = torch.nn.Linear(2, 3)
    model.image_encoder = Constant()
    trap = GeoClipTrap(model, device="cpu", steps=2)
    assert trap.protect(encode_jpeg(synthetic())) is None


@pytest.mark.parametrize("last", ["near", "far", "error"])
def test_independent_compressions_can_veto_a_pass(last):
    import threading

    from byp.app import create_app
    from byp.config import Settings
    from byp.fix.trap import GeoClipTrap
    from fastapi.testclient import TestClient

    from .test_app import LAT, LON, post

    seen = []

    class Challenge(GeoClipTrap):
        def __init__(self):
            self.long_edge, self.quality = 1080, 75
            self._lock = threading.Lock()

        def top_three(self, raw):
            with Image.open(io.BytesIO(raw)) as image:
                seen.append(image.width)
            if len(seen) == 4 and last == "error":
                raise RuntimeError("missing model result")
            guesses = [[LAT + 5, LON]] * 3
            if len(seen) == 4 and last == "near":
                guesses[-1] = [LAT, LON]
            return np.array(guesses)

    client = TestClient(create_app(Settings(providers="fake"), trap=Challenge()))
    jpeg = encode_jpeg(Image.new("RGB", (1600, 900), (41, 64, 240)))
    response = post(client, jpeg, geo="true").json()
    assert seen == [1600, 1080, 720, 1440]
    assert response["passed"] is (last == "far")
    assert response["band"] == {"near": "block", "far": "far", "error": "unknown"}[last]
    assert "guesses" not in response and "distance" not in response


@pytest.mark.skipif(
    __import__("os").environ.get("BYP_TEST_GEOCLIP") != "1", reason="needs cached CLIP weights"
)
def test_real_gallery_and_all_jpeg_encodings():
    torch = pytest.importorskip("torch")
    from byp.fix.trap import GeoClipTrap, improves

    torch.set_num_threads(3)
    trap = GeoClipTrap()
    original = encode_jpeg(synthetic())
    jpeg = trap.protect(original)
    assert jpeg and jpeg != original

    def encodings(raw):
        return [raw, social_compress(Image.open(io.BytesIO(raw)), long_edge=1080, quality=75)]

    before, after = trap.measure(encodings(original)), trap.measure(encodings(jpeg))
    assert improves(before, after)
    # Check that our cached gallery gives exactly the model's own top guesses.
    views = trap._views(jpeg, verify=True)
    assert len(views) == 4
    for raw in views:
        gps, _ = trap.model.predict(io.BytesIO(raw), top_k=3)
        assert torch.allclose(trap.top_three(raw), gps)
    delta = np.abs(
        np.asarray(Image.open(io.BytesIO(original)), dtype=float)
        - np.asarray(Image.open(io.BytesIO(jpeg)), dtype=float)
    )
    assert delta.mean() < 5
    print(
        "Peak ratios",
        [round(b[0] / a[0], 3) for a, b in zip(before, after)],
        "Mean change",
        round(delta.mean(), 2),
    )
