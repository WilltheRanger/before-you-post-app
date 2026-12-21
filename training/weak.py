"""Optional training-only supervision for objects with a box but no measured mask."""

from __future__ import annotations

import cv2
import numpy as np
from fetch_streets import DATA, MORE
from street import example, verify_partitions

EXTRA = DATA.parent / "open-images-boxes"
LABELS = EXTRA / "labels"
CLUTTER = DATA.parent / "open-images-clutter"
HOUSEHOLD = DATA.parent / "open-images-household"
# 0..5 measured, 8 unclassified, 9..13 lower confidence foreground.
UNKNOWN = 8
KINDS = (1, 4, 5, 3)


def shape(x, box):
    """Fit foreground only inside the marked box. Trust a central area for very small boxes."""
    l, t, r, b = box
    h, w = b - t, r - l
    yy, xx = np.mgrid[:h, :w]
    radius = (2 * (xx + 0.5) / w - 1) ** 2 + (2 * (yy + 0.5) / h - 1) ** 2
    centre = radius < 0.64
    if min(h, w) < 10:
        return centre
    pad = max(3, int(0.15 * max(w, h)))
    u, v = max(0, l - pad), max(0, t - pad)
    crop = np.ascontiguousarray(x[v : b + pad, u : r + pad])
    if crop.shape[0] * crop.shape[1] < h * w + 30:
        return centre
    mask = np.zeros(crop.shape[:2], dtype=np.uint8)
    box_mask = mask[t - v : b - v, l - u : r - u]
    box_mask[:] = cv2.GC_PR_BGD
    box_mask[radius < 1.15] = cv2.GC_PR_FGD
    box_mask[radius < 0.08] = cv2.GC_FGD
    cv2.setRNGSeed(923671)
    cv2.grabCut(crop, mask, None, None, None, 2, cv2.GC_INIT_WITH_MASK)
    pixels = box_mask % 2 == 1
    rows, cols = np.where(pixels)
    if pixels.mean() < 0.24 or (np.ptp(rows) + 1) * (np.ptp(cols) + 1) < 0.65 * h * w:
        return centre
    return pixels


def annotate(x, y, items):
    """Only supplement missing instances. Keep existing foreground unchanged."""
    result = y.copy()
    for kind, extent, _ in sorted(items, key=lambda row: -row[2]):
        l, t, r, b = np.clip(np.rint(np.asarray(extent) * 256).astype(int), 0, 256)
        if min(b - t, r - l) < 3 or np.mean(y[t:b, l:r] == kind) > 0.15:
            continue
        region = result[t:b, l:r]
        mask = shape(x, (l, t, r, b))
        empty = region == 0
        region[empty & mask] = kind + UNKNOWN
        region[empty & ~mask] = UNKNOWN
    return result


def rgb_only(path):
    if path.is_symlink() or path.parent.is_symlink() or path.parent.parent.is_symlink():
        raise ValueError("Unexpected training link")
    with np.load(path, allow_pickle=False) as data:
        if data.files != ["rgb"]:
            raise ValueError("Expected only reduced RGB")
        x = data["rgb"]
        if x.shape != (256, 256, 3) or x.dtype != np.uint8:
            raise ValueError("Expected only reduced RGB")
        return x


def comparisons(split, *, household=False):
    root = HOUSEHOLD if household else CLUTTER
    if split not in ("train", "dev") or root.is_symlink():
        raise ValueError("Unexpected public comparison split")
    paths = sorted((root / split).glob("*/*.npz"))
    if not paths:
        raise ValueError("Run fetch_boxes.py first")
    return paths


def read(path):
    labels = LABELS / path.name
    if (
        path.is_symlink()
        or path.parent.is_symlink()
        or EXTRA.is_symlink()
        or LABELS.is_symlink()
        or labels.is_symlink()
    ):
        raise ValueError("Unexpected training link")
    if path.parent.parent in (DATA / "train", MORE / "train"):
        x, y = example(path)
        if not labels.is_file():
            return x, y
    elif path.parent.parent == EXTRA and path.parent.name in {str(k) for k in KINDS}:
        x = rgb_only(path)
        y = np.zeros((256, 256), np.uint8)
    else:
        raise ValueError("Expected a public training example")
    with np.load(labels, allow_pickle=False) as data:
        z = data["labels"]
        if (
            data.files != ["labels"]
            or z.shape != y.shape
            or z.dtype != y.dtype
            or not np.all((z == y) | ((y == 0) & np.isin(z, [8, 9, 11, 12, 13])))
        ):
            raise ValueError("Invalid weak labels")
    return x, z


def extras():
    groups = [sorted(p for p in (EXTRA / str(k)).glob("*.npz") if (LABELS / p.name).is_file()) for k in KINDS]
    if not all(groups):
        raise ValueError("Run fetch_boxes.py first")
    return groups


def verify(*, verified=False, points=False):
    """An explicit preflight, separate from training, that checks all public splits."""
    supplements = [
        ((p.stem, read(p)[0]) for group in extras() for p in group),
        ((p.stem, rgb_only(p)) for p in comparisons("train")),
        ((p.stem, rgb_only(p)) for p in comparisons("dev")),
        ((p.stem, rgb_only(p)) for p in comparisons("train", household=True)),
        ((p.stem, rgb_only(p)) for p in comparisons("dev", household=True)),
    ]
    if verified or points:
        from verified import paths

        for split in ("dev", "audit"):
            supplements.append((p.stem, rgb_only(p)) for p in paths(split))
    if points:
        from points import paths

        supplements.append((p.stem, rgb_only(p)) for p in paths())
    return verify_partitions(supplements=supplements)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--verified", action="store_true", help="Include the human label checks")
    parser.add_argument("--points", action="store_true", help="Include both human checks and point coverage")
    print("Unique public examples", verify(**vars(parser.parse_args())))
