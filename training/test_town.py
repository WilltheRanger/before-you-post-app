"""Offline checks for the training split, scene generator, and mobile graph."""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image


def test_split_is_disjoint_and_empty_masks_are_excluded(tmp_path):
    from town import CLASSES, masks

    tmp_path = tmp_path / "sam3-train"
    tmp_path.mkdir()
    for code in CLASSES:
        directory = tmp_path / code
        directory.mkdir()
        for i in range(25):
            mask = Image.new("L", (80, 80))
            if i:
                mask.paste(255, (10, 10, 70, 30 + i))
            mask.save(directory / f"{i:02}.png")
        (directory / "duplicate.png").write_bytes((directory / "03.png").read_bytes())
    train, dev, audit = masks(tmp_path)
    assert len(train) == len(dev) == len(audit) == len(CLASSES)
    for a, b, c in zip(train, dev, audit):
        assert a and b and c and len(a) + len(b) + len(c) == 24
        assert len({x.shape for x in a + b + c}) == 24


def test_trainer_refuses_non_training_sources(tmp_path):
    from town import masks

    with pytest.raises(ValueError):
        masks(tmp_path / "sealed")


def test_model_consumes_phone_rgb_and_exports_probabilities(tmp_path):
    import onnxruntime
    import torch
    from town import CLASSES, SIZE, Detector, export

    model = Detector(pretrained=False).eval()
    path = tmp_path / "town.onnx"
    export(model, path)
    assert path.stat().st_size < 5_000_000
    session = onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    x = torch.rand(1, 3, SIZE, SIZE)
    with torch.no_grad():
        expected = torch.softmax(model(x), dim=1).numpy()
    (result,) = session.run(["masks"], {"image": x.numpy()})
    assert result.shape == (1, 1 + len(CLASSES), SIZE // 4, SIZE // 4)
    np.testing.assert_allclose(result, expected, atol=1e-5)


def test_illustrations_do_not_cross_the_training_split():
    from town import illustration_crops

    train = illustration_crops("train")
    dev = illustration_crops("dev")
    audit = illustration_crops("audit")
    assert len(train) > 4 and len(dev) >= 2
    assert len({im.tobytes() for im in train + dev + audit}) == len(train) + len(dev) + len(audit)
    with pytest.raises(ValueError):
        illustration_crops("anything-else")


def test_synthetic_examples_are_seeded_and_preserve_semantic_channels():
    from town import CLASSES, SIZE, illustration_crops, scene

    objects = [[np.full((75, 50), 255, np.uint8)] for _ in CLASSES]
    backgrounds = illustration_crops("dev")
    found = set()

    def sample():
        rng = np.random.default_rng(78109)
        for _ in range(24):
            im, labels = scene(objects, backgrounds, rng)
            assert im.shape == (SIZE, SIZE, 3) and im.dtype == np.uint8
            assert labels.shape == (SIZE // 4, SIZE // 4)
            found.update(np.unique(labels))
            yield im.tobytes(), labels.tobytes()

    assert list(sample()) == list(sample())
    assert found == set(range(1 + len(CLASSES)))


def test_metric_is_class_balanced_and_does_not_count_empty_background_as_success():
    from evaluate import report

    matrix = np.array([[12000, 2, 1], [5, 8, 4], [3, 1, 7]], np.int64)
    scores = report(matrix)
    np.testing.assert_allclose(scores["iou"], [8 / 20, 7 / 16])
    np.testing.assert_allclose(scores["precision"], [8 / 11, 7 / 12])
    np.testing.assert_allclose(scores["recall"], [8 / 17, 7 / 11])
    assert scores["mean_iou"] == pytest.approx((8 / 20 + 7 / 16) / 2)
