"""Exercise the public training subset without network access."""

import numpy as np
import pytest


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
