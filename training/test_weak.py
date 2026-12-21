"""Keep public box supervision distinct from measured masks and review photos."""

import numpy as np
import pytest
from fetch_boxes import boxes, candidate
from train_context import transfer
from weak import annotate, read


def test_clutter_excludes_all_existing_candidates_people_and_possible_clues():
    from fetch_boxes import distractors, observe

    def entry(n, category="/m/050k8"):
        return {
            "LabelName": category,
            "ImageID": f"{n:016x}",
            "BoxXMin": "0.1",
            "BoxYMin": "0.1",
            "BoxXMax": "0.4",
            "BoxYMax": "0.4",
            "PredictedIoU": "0.9",
        }

    rows = [entry(i) for i in range(22)]
    rows.extend([entry(0, "/m/01g317"), entry(1, "/m/015qff"), entry(2, "/m/015qbp")])
    candidates, excluded = {}, set()
    assert list(observe(rows, candidates, excluded)) == rows
    reserved = {entry(3)["ImageID"], entry(4)["ImageID"]}
    picks = distractors(candidates, excluded | reserved)
    assert set(picks) == {entry(i)["ImageID"] for i in range(5, 22)}
    assert list(picks.values()).count(("dev", "phone")) == 3
    assert list(picks.values()).count(("train", "phone")) == 14

    # One photo can be a container and a phone. Adding new comparisons
    # must keep the phone split stable and cannot select a photo twice.
    from fetch_boxes import HOUSEHOLD

    more = [entry(i, "/m/025dyy") for i in range(30)]
    first, second, excluded = {}, {}, set()
    stream = observe(iter(rows + more), first, excluded)
    list(observe(stream, second, excluded, categories=HOUSEHOLD))
    original = distractors(first, excluded | reserved)
    assert original == picks
    household = distractors(second, excluded | reserved | original.keys(), household=True)
    assert set(household) == {entry(i)["ImageID"] for i in range(22, 30)}
    assert list(household.values()).count(("dev", "box")) == 2


def test_neither_metadata_nor_development_photos_can_be_selected_for_backgrounds(tmp_path, monkeypatch):
    import weak

    source = tmp_path / "open-images-clutter"
    monkeypatch.setattr(weak, "CLUTTER", source)
    other = tmp_path / "open-images-household"
    monkeypatch.setattr(weak, "HOUSEHOLD", other)
    for split in ("train", "dev"):
        parent = source / split / "camera"
        parent.mkdir(parents=True)
        np.savez(parent / "a.npz", rgb=np.zeros((256, 256, 3), np.uint8))
    p = source / "train/camera/a.npz"
    assert weak.comparisons("train") == [p]
    assert weak.comparisons("dev") == [source / "dev/camera/a.npz"]
    with pytest.raises(ValueError):
        weak.comparisons("dev", household=True)
    case = other / "dev/flowerpot/b.npz"
    case.parent.mkdir(parents=True)
    np.savez(case, rgb=np.zeros((256, 256, 3), np.uint8))
    assert weak.comparisons("dev", household=True) == [case]
    assert weak.comparisons("dev") == [source / "dev/camera/a.npz"]
    with pytest.raises(ValueError):
        weak.comparisons("review")
    with pytest.raises(ValueError):
        weak.read(source / "dev/camera/a.npz")
    assert weak.rgb_only(p).shape == (256, 256, 3)
    np.savez(p, rgb=np.zeros((256, 256, 3), np.uint8), metadata=[1])
    with pytest.raises(ValueError):
        weak.rgb_only(p)


def row(sample, label=b"/m/015qff", *, grouped=0):
    return b",".join(
        [
            sample,
            b"source",
            label,
            b"1",
            b"0.21",
            b"0.45",
            b"0.14",
            b"0.61",
            b"0",
            b"0",
            str(grouped).encode(),
            b"0",
            b"0",
        ]
    )


def test_only_new_unreserved_people_free_figures_and_existing_training_ids():
    a, b, c, d, e, f = [bytes([ch]) * 16 for ch in b"abcdef"]
    rows = [
        row(a),
        row(b),
        row(c),
        row(d),
        row(d, b"/m/01g317"),
        row(e, grouped=1),
        row(f, b"/m/015qbp"),
    ]
    original = {a.decode(): ("train",), b.decode(): ("dev",), c.decode(): ("audit",)}
    linked, extra = boxes(rows, original)
    assert set(linked) == {a.decode()}
    assert set(extra) == {f.decode()}
    assert candidate(extra[f.decode()]) == 3
    with pytest.raises(ValueError):
        boxes([row(b"malformed")], original)
    assert boxes([row(e).replace(b"0.45", b"0.21")], {}) == ({}, {})
    for invalid in (b"nan", b"0.1", b"1.1"):
        with pytest.raises(ValueError):
            boxes([row(e).replace(b"0.45", invalid)], {})


def test_uncertain_pixels_never_replace_a_measured_foreground():
    x = np.zeros((256, 256, 3), np.uint8)
    x[48:170, 60:158] = 240
    y = np.zeros((256, 256), np.uint8)
    y[12:70, 30:200] = 1
    items = [(4, (0.2, 0.16, 0.65, 0.7), 0.24)]
    result = annotate(x, y, items)
    assert np.all(result[y == 1] == 1)
    assert np.all(result[:12] == 0)
    assert result[110, 110] == 8 + 4
    assert 8 in result
    assert set(np.unique(y)) == {0, 1}
    np.testing.assert_array_equal(annotate(x, y, [(1, (0.15, 0.05, 0.55, 0.21), 0.06)]), y)


def test_weak_loader_rejects_an_evaluation_file(tmp_path):
    source = tmp_path / "open-images-more/dev/other/a.npz"
    source.parent.mkdir(parents=True)
    np.savez(source, rgb=np.zeros((256, 256, 3), np.uint8), labels=np.zeros((256, 256), np.uint8))
    with pytest.raises(ValueError):
        read(source)


def test_resized_training_object_follows_its_foreground():
    x = np.zeros((256, 256, 3), np.uint8)
    mask = np.zeros((256, 256), np.uint8)
    scene = x.copy(), mask.copy()
    mask[12:182, 80:168] = 11
    x[mask == 11] = 255
    rng = np.random.default_rng(8)
    for _ in range(12):
        rgb, labels = transfer(x, mask, scene, rng)
        assert np.mean((rgb[2::4, 2::4, 0] > 127) == (labels == 11)) > 0.95
        assert set(np.unique(labels)) <= {0, 11}
    assert not scene[0].any()
    assert not scene[1].any()


def test_display_augmentation_is_reproducible_and_preserves_the_source():
    from train_context import insert_screen

    x = np.full((256, 256, 3), 172, np.uint8)
    first = insert_screen(x, np.random.default_rng(679))
    assert first.shape == x.shape and first.dtype == x.dtype
    assert (x == 172).all() and 100 < np.any(x != first, axis=2).sum() < 256**2 / 2
    np.testing.assert_array_equal(first, insert_screen(x, np.random.default_rng(679)))
    assert not np.array_equal(first, insert_screen(x, np.random.default_rng(772)))


def test_peak_penalty_rewards_a_true_object_and_discourages_a_lone_false_cluster():
    import torch
    from context import margin

    y = torch.zeros(2, 64, 64, dtype=torch.long)
    y[0, 21:27, 10:14] = 5
    y[1, 12:20, 8:40] = 8
    scores = torch.zeros(2, 6, 64, 64)
    scores[:, 5, 21:27, 10:14] = 3.5
    scores[1, 5, 12:20, 8:40] = 5
    scores.requires_grad_()
    predictions = (scores, torch.zeros(2, 5), scores, scores)
    penalty = margin(predictions, y, torch.arange(1, 6))
    penalty.backward()
    assert scores.grad[0, 5, 21:27, 10:14].sum() < 0
    assert scores.grad[1, 5, 21:27, 10:14].sum() > 0
    assert not scores.grad[1, 5, 12:20, 8:40].any()


def test_box_loss_ignores_ambiguous_edges_and_trusts_annotated_pixels_more():
    import torch
    from context import objective

    y = torch.zeros(2, 64, 64, dtype=torch.long)
    y[0, 10:20, 10:20] = 8
    y[0, 10:15, 10:15] = 4
    y[0, 10:15, 15:20] = 12
    y[1] = 8
    pred = [torch.zeros(2, 6, 64, 64, requires_grad=True) for _ in range(3)]
    pred.insert(1, torch.zeros(2, 5, requires_grad=True))
    loss = objective(pred, y, torch.arange(1, 6), torch.ones(6), weak=True)
    loss.backward()
    assert torch.isfinite(loss)
    for tensor in (pred[0], pred[2], pred[3]):
        assert tensor.grad[0, 4, 11, 12] < tensor.grad[0, 4, 11, 17] < 0
        assert not tensor.grad[0, :, 17, 17].any()
        assert not tensor.grad[1].any()
