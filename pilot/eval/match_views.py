"""An attack without any AI: line the photo up with another picture of the same place.

A fix can hide every sign and still leave the house, the roofline and the pavement as they were. If
somebody has a second picture of the place (an old listing, a street view, a friend's post), ordinary
picture matching (SIFT points, then one viewpoint that explains them) says whether the two show the
same spot. This counts how many points each version of a photo still has in common with such a
picture. It is free, runs offline and gives the same answer every time.

The second pictures come from --second DIR (DIR/<photo_id>*.jpg, taken a few steps away) or, without
one, are made from the original: another angle, light and compression. Made-up ones flatter the
attacker, because nothing in them moved, so compare versions with each other and quote the share.

Usage:
    python -m eval.match_views --manifest data/splits.csv --versions out/versions/versions.csv \
        --split tune [--second data/second] [-o out/match.csv]
"""

from __future__ import annotations

import argparse
import csv
import statistics
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .make_versions import load_rgb
from .run_attack import load_versions

LONG_EDGE = 1600
VIEWS = 6
# Matching points that say "same place". Unrelated photos have about five in common by chance.
SAME_PLACE = 30


def load(path: str | Path) -> np.ndarray:
    img = load_rgb(str(path))
    img.thumbnail((LONG_EDGE, LONG_EDGE), Image.LANCZOS)
    return np.asarray(img)


def another_view(rgb: np.ndarray, seed: int, tilt: float = 0.10) -> np.ndarray:
    """The same scene from a few steps away, in other light, saved once more."""
    rng = np.random.default_rng(seed)
    h, w = rgb.shape[:2]
    corners = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32)
    moved = corners + rng.uniform(-tilt, tilt, (4, 2)).astype(np.float32) * (w, h)
    out = cv2.warpPerspective(
        rgb, cv2.getPerspectiveTransform(corners, moved.astype(np.float32)), (w, h), borderMode=cv2.BORDER_REFLECT
    )
    out = np.clip(255 * (out / 255.0) ** rng.uniform(0.7, 1.4) * rng.uniform(0.85, 1.15), 0, 255).astype(np.uint8)
    ok, jpeg = cv2.imencode(".jpg", cv2.GaussianBlur(out, (0, 0), 0.8), [cv2.IMWRITE_JPEG_QUALITY, 80])
    return cv2.imdecode(jpeg, cv2.IMREAD_COLOR)


def keypoints(rgb: np.ndarray):
    points, looks = cv2.SIFT_create(4000).detectAndCompute(cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2GRAY), None)
    return np.array([p.pt for p in points], np.float32).reshape(-1, 2), looks


def shared_points(a, b, real: bool = False) -> int:
    """How many points of ``a`` and ``b`` (from ``keypoints``) one move of the camera explains."""
    if a[1] is None or b[1] is None or len(b[1]) < 2:
        return 0
    pairs = [
        m[0] for m in cv2.BFMatcher().knnMatch(a[1], b[1], k=2) if len(m) == 2 and m[0].distance < 0.75 * m[1].distance
    ]
    if len(pairs) < 8:
        return 0
    pa, pb = a[0][[m.queryIdx for m in pairs]], b[0][[m.trainIdx for m in pairs]]
    # A made-up view is one flat picture tilted. A real one has depth.
    fit = cv2.findFundamentalMat(pa, pb, cv2.USAC_MAGSAC, 2.0) if real else cv2.findHomography(pa, pb, cv2.USAC_MAGSAC, 4.0)
    return 0 if fit[1] is None else int(fit[1].sum())


def second_pictures(photo_id: str, original: np.ndarray, folder: str | None) -> tuple[list, bool]:
    if folder:
        files = sorted(p for p in Path(folder).glob(f"{photo_id}*") if p.stem == photo_id or p.stem[len(photo_id)] in "_-.")
        if files:
            return [keypoints(load(p)) for p in files], True
    return [keypoints(another_view(original, seed)) for seed in range(VIEWS)], False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True, help="splits.csv from make_splits")
    ap.add_argument("--versions", required=True, help="versions.csv from make_versions; each photo needs its 'original'")
    ap.add_argument("--only-versions", help="comma-separated version names, 'original' among them")
    ap.add_argument("--split", help="only photos in this split (e.g. tune)")
    ap.add_argument("--lock-run", action="store_true", help="open the test split during the authorized lock run")
    ap.add_argument("--second", help="folder of real second pictures, named <photo_id>*.jpg")
    ap.add_argument("-o", "--out", help="also write one line per photo and version to this csv")
    args = ap.parse_args(argv)
    photos: dict[str, dict[str, str]] = defaultdict(dict)
    for r in load_versions(args)[0]:
        photos[r["photo_id"]][r["version"]] = r["path"]

    rows, floor, real_ones = [], [], 0
    before = None  # the last photo: what two unrelated places have in common
    for n, (photo_id, paths) in enumerate(sorted(photos.items()), 1):
        if "original" not in paths:
            print(f"{photo_id}: no original, skipped")
            continue
        original = load(paths["original"])
        views, real = second_pictures(photo_id, original, args.second)
        real_ones += real
        seen = {v: keypoints(original if v == "original" else load(p)) for v, p in paths.items()}
        points = {v: statistics.median(shared_points(mine, s, real) for s in views) for v, mine in seen.items()}
        rows += [{"photo_id": photo_id, "version": v, "points": n, "of": points["original"]} for v, n in points.items()]
        if before is not None:
            floor.append(statistics.median(shared_points(before, s, real) for s in views))
        before = seen["original"]
        if n % 10 == 0:
            print(f"{n} of {len(photos)} photos", flush=True)

    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        with open(args.out, "w", newline="") as f:
            w = csv.DictWriter(f, ["photo_id", "version", "points", "of"])
            w.writeheader()
            w.writerows(rows)
    print(f"{len({r['photo_id'] for r in rows})} photos, {real_ones} with a real second picture\n")
    print("| Version | Photos | Matching points (median) | Left of the original's | Still the same place |")
    print("|---|---|---|---|---|")
    for v in dict.fromkeys(r["version"] for r in rows):
        mine = [r for r in rows if r["version"] == v]
        shares = [r["points"] / r["of"] for r in mine if r["of"]]
        print(
            f"| {v} | {len(mine)} | {statistics.median(r['points'] for r in mine):.0f} | "
            f"{f'{statistics.median(shares):.0%}' if shares else 'n/a'} | "
            f"{sum(r['points'] >= SAME_PLACE for r in mine)} of {len(mine)} |"
        )
    if floor:
        print(f"| (another photo) | {len(floor)} | {statistics.median(floor):.0f} | | {sum(n >= SAME_PLACE for n in floor)} of {len(floor)} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
