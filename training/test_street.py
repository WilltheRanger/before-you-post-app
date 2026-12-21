"""Exercise the public training subset without network access."""

import numpy as np
import pytest


def test_glare_only_uses_unlabelled_development_photos_and_is_repeatable(monkeypatch):
    import street
    import weak

    source = np.full((256, 256, 3), 40, np.uint8)
    blank = np.zeros((256, 256), np.uint8)
    known = blank.copy()
    known[30:65, 35:99] = 4

    def examples(split):
        assert split == "dev"
        return [(source, known), (source, blank)]

    def controls(split, *, household):
        assert split == "dev"
        return ["box" if household else "clock"]

    monkeypatch.setattr(street, "load", examples)
    monkeypatch.setattr(street, "load_more", examples)
    monkeypatch.setattr(weak, "comparisons", controls)
    monkeypatch.setattr(weak, "rgb_only", lambda _: source)
    first = list(street.glare_controls())
    assert len(first) == 4
    assert len({rgb.tobytes() for rgb, _ in first}) == 4
    for (x, y), (again, _) in zip(first, street.glare_controls(), strict=True):
        assert x.dtype == np.uint8 and x.shape == source.shape
        assert not y.any() and y.shape == blank.shape and x.max() > 150
        np.testing.assert_array_equal(x, again)
    assert np.all(source == 40)


def test_messaging_stress_mirrors_rgb_without_changing_the_scoring_grid(monkeypatch):
    import street

    x = np.zeros((256, 256, 3), np.uint8)
    x[:, :80, 0] = 255
    x[:, 80:, 2] = 255
    y = np.zeros((256, 256), np.uint8)
    # Offset boundary deliberately changes parity on flipping. Sample the
    # unmodified truth first, as on the regular development set.
    y[60:132, 18:46] = 1
    expected = y[2::4, 2::4]
    monkeypatch.setattr(street, "load", lambda _: [(x, y)])

    def fake(path, images, **kwargs):
        [image] = images
        assert image.shape == x.shape and image.dtype == np.uint8
        assert image[64, -15, 0] > 240 and image[64, 15, 2] > 240
        assert x[64, 15, 0] == 255 and x[64, -15, 2] == 255
        pred = np.array([expected[:, ::-1]])
        return pred, pred

    def scores(truth, pred):
        np.testing.assert_array_equal(truth[0], expected)
        np.testing.assert_array_equal(pred, truth)

    monkeypatch.setattr(street, "phone", fake)
    monkeypatch.setattr(street, "measure", scores)
    street.compare(None, "dev", messaging=True)
    for split in ("review", "audit"):
        with pytest.raises(ValueError):
            street.compare(None, split, messaging=True)


def test_open_images_groups_by_image_and_ignores_people_and_small_objects():
    from fetch_streets import select

    def row(i, cls, width="0.1"):
        iid = f"{i:016x}"
        return {
            "ImageID": iid,
            "LabelName": cls,
            "MaskPath": iid + "_1.png",
            "BoxXMin": "0",
            "BoxXMax": width,
            "BoxYMin": "0",
            "BoxYMax": "0.7",
            "PredictedIoU": ".9",
        }

    rows = [row(i, "/m/01mqdt") for i in range(40)]
    rows.extend(
        [
            row(39, "/m/01g317"),
            row(38, "/m/015qff", "0.2"),
            row(42, "/m/0k4j"),
            row(57, "/m/01mqdt", "0.001"),
            row(57, "/m/0k4j"),
        ]
    )
    chosen = select(rows)
    assert len(chosen) == 40
    assert {split for split, _, _ in chosen.values()} == {"train", "dev", "review"}
    assert chosen[f"{38:016x}"][1] == "signal" and len(chosen[f"{38:016x}"][-1]) == 2
    assert chosen[f"{42:016x}"][1] == "other"
    assert chosen == select(list(reversed(rows)))
    with pytest.raises(ValueError):
        select([dict(row(1, "/m/01mqdt"), ImageID="../../secret")])


def test_mask_archive_reads_selected_entries_without_downloading_the_entire_zip():
    import io
    from zipfile import ZipFile

    import httpx
    from fetch_streets import Archive

    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("first.png", b"1" * 500000)
        z.writestr("last.png", b"target")
    data = buf.getvalue()
    transferred = []

    def reply(request):
        assert str(request.url).endswith("train-masks-0.zip")
        start, end = map(int, request.headers["Range"][6:].split("-"))
        chunk = data[start : end + 1]
        transferred.append(len(chunk))
        return httpx.Response(
            206, content=chunk, headers={"Content-Range": f"bytes {start}-{end}/{len(data)}"}
        )

    with httpx.Client(transport=httpx.MockTransport(reply)) as client, ZipFile(Archive(client, "0")) as z:
        assert z.read("last.png") == b"target"
    assert sum(transferred) < len(data) / 2


def test_additional_scenes_exclude_all_original_candidates_and_hold_out_comparisons():
    from fetch_streets import select, select_more

    def row(i, label="/m/015qff"):
        return {
            "ImageID": f"{i:016x}",
            "LabelName": label,
            "MaskPath": f"{i:016x}_1.png",
            "BoxXMin": "0",
            "BoxXMax": ".1",
            "BoxYMin": "0",
            "BoxYMax": ".1",
            "PredictedIoU": ".9",
        }

    first = [row(i) for i in range(25)]
    original = select(first)
    rows = first + [row(25), row(25, "/m/01g317")]
    rows += [row(i) for i in range(26, 76)]
    rows += [row(i, "/m/0k4j") for i in range(76, 176)]
    extra = select_more(rows, original)
    assert not original.keys() & extra.keys()
    assert extra == select_more(reversed(rows), original)
    assert len(extra) == 150 and f"{25:016x}" not in extra
    for kind, count in (("signal", 5), ("other", 20)):
        for split in ("audit", "dev"):
            assert sum(s == split and c == kind for s, c, _ in extra.values()) == count
    with pytest.raises(ValueError):
        select_more(rows, {})


def test_additional_bytes_keep_row_boundaries_and_check_both_digests(monkeypatch):
    from hashlib import sha256

    import fetch_streets as source
    import httpx

    raw = b"a,b\n1,2\n3,4\n5,6"
    monkeypatch.setattr(source, "CHUNK", 5)
    monkeypatch.setattr(source, "PREFIX_SIZE", 10)
    monkeypatch.setattr(source, "PREFIX", sha256(raw[:10]).hexdigest())
    monkeypatch.setattr(source, "FULL", sha256(raw).hexdigest())

    def serve(request):
        start, end = map(int, request.headers["Range"][6:].split("-"))
        return httpx.Response(
            206, content=raw[start : end + 1], headers={"Content-Range": f"bytes {start}-{end}/{len(raw)}"}
        )

    with httpx.Client(transport=httpx.MockTransport(serve)) as client:
        assert list(source.annotations(client)) == ["a,b", "1,2"]
        assert list(source.annotations(client, full=True)) == ["a,b", "1,2", "3,4", "5,6"]
        monkeypatch.setattr(source, "FULL", "bad")
        with pytest.raises(ValueError):
            list(source.annotations(client, full=True))
        monkeypatch.setattr(source, "PREFIX", "bad")
        with pytest.raises(ValueError):
            list(source.annotations(client))


def test_public_samples_require_the_dedicated_split_and_no_location_fields(tmp_path):
    from street import load

    data = tmp_path / "open-images-train"
    root = data / "train"
    for name, label in [("bin", 1), ("sign", 4), ("signal", 5), ("other", 0)]:
        group = root / name
        group.mkdir(parents=True)
        x = np.zeros((256, 256, 3), np.uint8)
        y = np.zeros((256, 256), np.uint8)
        y[30:130, 80:120] = label
        np.savez(group / f"{label:016x}.npz", rgb=x, labels=y)
    assert len(load("train", data)) == 4
    with pytest.raises(ValueError):
        load("validation", data)
    with pytest.raises(ValueError):
        load("train", tmp_path / "private")
    np.savez(group / "000000000000000f.npz", rgb=x, labels=y, metadata=[1])
    with pytest.raises(ValueError):
        load("train", data)


def test_extension_uses_its_own_splits_and_rejects_duplicate_pixels(tmp_path):
    from street import load_more, verify_partitions

    data = tmp_path / "open-images-more"
    original = tmp_path / "open-images-train"
    rng = np.random.default_rng(2)
    with pytest.raises(ValueError):
        verify_partitions(original, data)
    for root, split in [
        (data, "train"),
        (data, "dev"),
        (data, "audit"),
        (original, "train"),
        (original, "dev"),
        (original, "review"),
    ]:
        for name, code in [("bin", 1), ("sign", 4), ("signal", 5), ("other", 0)]:
            path = root / split / name
            path.mkdir(parents=True)
            x = rng.integers(0, 255, (256, 256, 3), dtype=np.uint8)
            y = np.zeros((256, 256), np.uint8)
            y[10:40, 60:80] = code
            np.savez(path / f"{int(rng.integers(10**9)):016x}.npz", rgb=x, labels=y)
    assert len(load_more("audit", data)) == 4
    with pytest.raises(ValueError):
        load_more("review", data)
    with pytest.raises(ValueError):
        load_more("train", original)
    assert verify_partitions(original, data) == 24
    unrelated = rng.integers(0, 255, x.shape, dtype=np.uint8)
    assert verify_partitions(original, data, supplements=[[("new", unrelated)]]) == 25
    for collision in (x, x[:, ::-1]):
        with pytest.raises(ValueError, match="duplicate"):
            verify_partitions(original, data, supplements=[[("different", collision)]])
    with pytest.raises(ValueError, match="duplicate"):
        verify_partitions(original, data, supplements=[[("new", unrelated)], [("new", 255 - unrelated)]])
    np.savez(data / "train/other/0000000000000000.npz", rgb=x, labels=y)
    with pytest.raises(ValueError, match="duplicate"):
        verify_partitions(original, data)


def test_a_mask_must_meet_both_coverage_rules_and_the_original_size_limits():
    from street import measure

    masks = np.zeros((7, 64, 64), np.uint8)
    guesses = np.zeros_like(masks)
    for i, (area, matched) in enumerate(
        [(10, 10), (11, 4), (11, 5), (24, 5), (24, 6), (573, 144), (574, 574)]
    ):
        masks[i].flat[:area] = 4
        guesses[i].flat[:matched] = 4
    result = measure(masks, guesses)
    assert (result["found"], result["targets"]) == (3, 5)
    assert result["comparison"] == result["flagged"] == 0


@pytest.mark.parametrize("dice", [False, True])
def test_every_colour_and_geometry_change_keeps_class_ids_discrete(dice):
    from street import augment

    labels = np.zeros((256, 256), np.uint8)
    labels[64:192, 96:176] = 4
    rgb = np.zeros((256, 256, 3), np.uint8)
    rgb[labels > 0] = 255
    rng = np.random.default_rng(24)
    for _ in range(20):
        image, mask = augment((rgb, labels), rng, dice)
        assert image.shape == rgb.shape and image.dtype == np.uint8
        assert mask.shape == (64, 64) and mask.dtype == np.uint8
        assert set(np.unique(mask)) == {0, 4}
        sampled = image[2::4, 2::4].mean(axis=-1)
        assert np.mean((sampled > 127) == (mask > 0)) > 0.975
    assert np.all(rgb[labels > 0] == 255)


def test_two_recipes_blend_into_one_graph_and_keep_integral_counters():
    import torch
    from street import blend

    a = {"weight": torch.tensor([2.0, 3.0]), "counter": torch.tensor(41)}
    b = {"weight": torch.tensor([4.0, 1.0]), "counter": torch.tensor(55)}
    combined = blend(a, b)
    torch.testing.assert_close(combined["weight"], torch.tensor([3.0, 2.0]))
    assert combined["counter"].dtype == torch.int64
    torch.testing.assert_close(combined["counter"], a["counter"])
    torch.testing.assert_close(a["weight"], torch.tensor([2.0, 3.0]))


def test_pixel_overlap_and_comparison_rates_do_not_reward_wrong_classes():
    from street import measure

    masks = np.zeros((4, 64, 64), np.uint8)
    masks[:2, 2:10, 4:12] = 1
    pred = masks.copy()
    pred[0, 2:10, 4:12] = 2
    pred[2, 4:12, 4:12] = 2
    result = measure(masks, pred)
    assert result["targets"] == 2 and result["found"] == 1
    assert result["comparison"] == 2 and result["flagged"] == 1
    assert result["iou"][0] == pytest.approx(0.5)
    assert result["by_class"] == {"bin": (1, 2)}
    assert result["pixel_precision"] == pytest.approx(1 / 3)
