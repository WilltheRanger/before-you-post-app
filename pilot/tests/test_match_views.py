"""Matching a photo with another picture of the same place: the attack that needs no AI."""

import csv

import numpy as np
import pytest
from PIL import Image, ImageDraw

pytest.importorskip("cv2")

from eval.match_views import SAME_PLACE, another_view, keypoints, main, shared_points  # noqa: E402


def street(seed: int) -> Image.Image:
    """A made-up street: enough corners and edges to recognise it by."""
    rng = np.random.default_rng(seed)
    img = Image.new("RGB", (900, 700), tuple(int(c) for c in rng.integers(60, 200, 3)))
    draw = ImageDraw.Draw(img)
    for _ in range(260):
        x, y, w, h = (int(v) for v in rng.integers((0, 0, 8, 8), (900, 700, 90, 70)))
        draw.rectangle([x, y, x + w, y + h], fill=tuple(int(c) for c in rng.integers(20, 235, 3)))
    return img


def points(a: Image.Image, b: np.ndarray, real: bool = False) -> int:
    return shared_points(keypoints(np.asarray(a)), keypoints(b), real)


@pytest.mark.parametrize("real", [False, True])
def test_the_same_place_is_recognised_and_another_is_not(real):
    view = another_view(np.asarray(street(1)), seed=0)
    assert points(street(1), view, real) > 5 * SAME_PLACE
    assert points(street(2), view, real) < SAME_PLACE


def test_changing_one_sign_barely_helps_and_a_new_background_does():
    photo, view = street(1), another_view(np.asarray(street(1)), seed=0)
    signs = photo.copy()
    ImageDraw.Draw(signs).rectangle([300, 200, 420, 260], fill=(240, 240, 240))
    assert points(signs, view) > 0.8 * points(photo, view)
    keep = (380, 300, 480, 420)
    new = Image.new("RGB", photo.size, (225, 220, 210))
    new.paste(photo.crop(keep), keep)
    assert points(new, view) < 0.1 * points(photo, view)


def test_a_picture_without_anything_in_it_matches_nothing():
    assert points(Image.new("RGB", (400, 300), (90, 90, 90)), np.asarray(street(1))) == 0


def test_the_table(tmp_path, capsys):
    rows = []
    for name, seed in (("a", 1), ("b", 2)):
        for version, img in (("original", street(seed)), ("wall", Image.new("RGB", (900, 700), (200, 200, 190)))):
            path = tmp_path / f"{name}_{version}.png"
            img.save(path)
            rows.append([name, version, path])
    rows.append(["c", "wall", path])  # no original to compare with
    with open(tmp_path / "versions.csv", "w", newline="") as f:
        csv.writer(f).writerows([["photo_id", "version", "path"], *rows, ["sealed", "original", "not/even/opened.png"]])
    with open(tmp_path / "splits.csv", "w", newline="") as f:
        csv.writer(f).writerows([["photo_id", "split"], ["a", "tune"], ["b", "tune"], ["c", "tune"], ["sealed", "test"]])
    second = tmp_path / "second"
    second.mkdir()
    Image.fromarray(another_view(np.asarray(street(1)), seed=9)).save(second / "a_2.png")
    Image.fromarray(another_view(np.asarray(street(2)), seed=9)).save(second / "ab.png")  # another photo's

    out = tmp_path / "out" / "match.csv"
    files = ["--manifest", str(tmp_path / "splits.csv"), "--versions", str(tmp_path / "versions.csv")]
    assert main([*files, "--split", "tune", "--second", str(second), "-o", str(out)]) == 0
    said = capsys.readouterr().out
    assert "c: no original, skipped" in said and "2 photos, 1 with a real second picture" in said
    assert "| original | 2 |" in said and "| 2 of 2 |" in said
    assert "| wall | 2 | 0 | 0% | 0 of 2 |" in said and "(another photo)" in said
    with open(out, newline="") as f:
        lines = list(csv.DictReader(f))
    assert [(r["photo_id"], r["version"]) for r in lines] == [("a", "original"), ("a", "wall"), ("b", "original"), ("b", "wall")]
