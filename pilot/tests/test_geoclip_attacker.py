"""GeoCLIP attacker with a stub model, so PyTorch isn't needed."""

import sys

import pytest
from PIL import Image

from byp.providers.base import Guess, Status
from eval.geoclip_attacker import GeoClipAttacker
from eval.report import accuracy_at_km, per_photo_error_m
from eval.run_attack import make_attacker

from .conftest import make_jpeg


class StubTensor(list):
    def tolist(self):
        return list(self)


class StubModel:
    def predict(self, image, top_k):
        with Image.open(image) as img:  # what the real package does with its argument
            assert img.size == (640, 480)
        return StubTensor([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]][:top_k]), StubTensor([0.5, 0.3, 0.2][:top_k])


async def test_returns_three_guesses():
    res = await GeoClipAttacker(StubModel()).attack(make_jpeg(), ocr_texts=[])
    assert res.status is Status.OK and res.cost_usd == 0
    assert res.guesses == [Guess(1.0, 2.0), Guess(3.0, 4.0), Guess(5.0, 6.0)]


async def test_model_failure_is_an_error_not_a_miss():
    res = await GeoClipAttacker(StubModel()).attack(b"not an image", ocr_texts=[])
    assert res.status is Status.ERROR and not res.guesses


def test_missing_package_says_how_to_install(monkeypatch):
    monkeypatch.setitem(sys.modules, "geoclip", None)
    with pytest.raises(SystemExit, match="geoclip"):
        make_attacker("geoclip")


def test_accuracy_by_distance():
    def row(pid, run, closest_m, status="ok"):
        return {"photo_id": pid, "version": "v", "attacker": "a", "run": run, "status": status, "closest_m": closest_m}

    rows = [row("p1", 0, 900_000), row("p1", 1, 500), row("p2", 0, 100_000), row("p3", 0, None, "refused"),
            row("p4", 0, None, "error")]
    errors = per_photo_error_m(rows)[("a", "v")]
    assert errors == {"p1": 500, "p2": 100_000, "p3": None}
    assert accuracy_at_km(list(errors.values())) == pytest.approx([1 / 3, 1 / 3, 2 / 3, 2 / 3, 2 / 3])
