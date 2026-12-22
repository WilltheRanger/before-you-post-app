"""Make the versions of each photo that the benchmark attacks.

Versions written to OUT/<version>/<photo_id>.jpg:
    original   metadata stripped, pixels unchanged
    blur       clue boxes blurred (the usual approach; a baseline we never ship)
    <name>     any folder passed with --extra name=DIR, e.g. what fix_photos.py
               fixed (--extra fix=data/fixed). A photo that isn't there yet has
               no such version
    erase      only with --erase: clue boxes filled with OpenCV inpainting

Boxes JSON: {"<photo_id>": [{"kind": "street_sign", "box": [x0, y0, x1, y1]}]}
with coordinates normalised 0..1, as fix_photos.py writes it. An empty list says
that there was nothing to blur and nothing to fix. Every version of such a photo
is the original itself, so versions.csv names the same file for all of them.

Also writes OUT/versions.csv with pixels changed (>8/255), SSIM and PSNR against
the original, which the report uses for the "<5% of pixels" go/no-go rule.

Usage:
    python -m eval.make_versions data/splits.csv --split tune \
        --boxes data/fixed/boxes.json --extra fix=data/fixed -o out/versions
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from byp.images import decode_safely

from .metrics import pixels_changed, psnr, ssim
from .screen import manifest, require_open

COMPARED_AT = 2048  # what the app sends, and gets back


def load_rgb(path: str) -> Image.Image:
    """Upright, no metadata, and in the colours the server works in.

    iPhones save wide-gamut colours with a profile. Read without it, an untouched photo looks a
    quarter changed next to the copy the server hands back.
    """
    return decode_safely(Path(path).read_bytes(), max_bytes=50 * 1024 * 1024, max_pixels=100_000_000)


def _px(box: list[float], w: int, h: int, pad: float = 0.01) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    x0, y0 = max(0.0, x0 - pad), max(0.0, y0 - pad)
    x1, y1 = min(1.0, x1 + pad), min(1.0, y1 + pad)
    return int(x0 * w), int(y0 * h), max(int(x0 * w) + 1, int(x1 * w)), max(int(y0 * h) + 1, int(y1 * h))


def blur_boxes(img: Image.Image, boxes: list[list[float]]) -> Image.Image:
    out = img.copy()
    w, h = img.size
    for b in boxes:
        x0, y0, x1, y1 = _px(b, w, h)
        region = out.crop((x0, y0, x1, y1))
        radius = max(6, (x1 - x0 + y1 - y0) // 12)
        out.paste(region.filter(ImageFilter.GaussianBlur(radius)), (x0, y0))
    return out


def erase_boxes(img: Image.Image, boxes: list[list[float]]) -> Image.Image:
    import cv2  # comes with the eval extra

    arr = np.asarray(img)[:, :, ::-1].copy()
    mask = np.zeros(arr.shape[:2], np.uint8)
    h, w = mask.shape
    for b in boxes:
        x0, y0, x1, y1 = _px(b, w, h)
        mask[y0:y1, x0:x1] = 255
    filled = cv2.inpaint(arr, mask, 7, cv2.INPAINT_TELEA)
    return Image.fromarray(filled[:, :, ::-1].copy())


def same_size(orig: Image.Image, img: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Both at the smaller one's size, to compare them. A fixed photo comes back at 2,048 px at most. Enlarge it
    again, and up to a fifth of a phone photo looks changed that nobody has touched: that is its grain. The blurred
    copy is as large as the photo, so it is compared at 2,048 px as well: like with like, at a quarter of the work."""
    size = min(orig.size, img.size)
    if max(size) > COMPARED_AT:
        size = tuple(round(n * COMPARED_AT / max(size)) for n in size)
    a, b = (i if i.size == size else i.resize(size, Image.LANCZOS) for i in (orig, img))
    return np.asarray(a), np.asarray(b)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("manifest")
    ap.add_argument("--boxes", help="clue boxes JSON")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--extra", action="append", default=[], help="name=DIR of ready-made versions")
    ap.add_argument("--split", help="only photos in this split")
    ap.add_argument("--lock-run", action="store_true", help="open the test split during the authorized lock run")
    ap.add_argument("--erase", action="store_true", help="a version with the clues painted over by OpenCV as well")
    args = ap.parse_args(argv)
    if args.split == "test" and not args.lock_run:
        ap.error("test is sealed until the lock run. If this is it, add --lock-run")

    out = Path(args.out)
    boxes_by_id = json.loads(Path(args.boxes).read_text()) if args.boxes else {}
    extras = dict(e.split("=", 1) for e in args.extra)
    rows = [r for r in manifest(args.manifest).values() if not args.split or r.get("split") == args.split]
    require_open(rows, args.split, args.lock_run)

    records = []
    for n, row in enumerate(rows, 1):
        pid = row["photo_id"]
        orig = load_rgb(row["path"])
        looked_at = pid in boxes_by_id
        boxes = [c["box"] for c in boxes_by_id.get(pid, [])]
        versions: dict[str, Image.Image] = {"original": orig}
        if looked_at:
            versions["blur"] = blur_boxes(orig, boxes) if boxes else orig
            if args.erase:
                versions["erase"] = erase_boxes(orig, boxes) if boxes else orig
        for name, folder in extras.items():
            for ext in (".jpg", ".jpeg", ".png"):
                p = Path(folder) / f"{pid}{ext}"
                if p.exists():
                    v = load_rgb(str(p))
                    if v.size != orig.size and v.width >= orig.width:
                        v = v.resize(orig.size, Image.LANCZOS)
                    versions[name] = v if boxes or not looked_at else orig
                    break
        for name, img in versions.items():
            dest = out / ("original" if img is orig else name) / f"{pid}.jpg"
            if name == "original" or img is not orig:
                dest.parent.mkdir(parents=True, exist_ok=True)
                img.save(dest, format="JPEG", quality=95)
            changed, alike, noise = 0.0, 1.0, math.inf
            if img is not orig:
                a, b = same_size(orig, img)
                changed, alike, noise = pixels_changed(a, b), ssim(a, b), psnr(a, b)
            records.append(
                {
                    "photo_id": pid,
                    "version": name,
                    "path": str(dest),
                    "pixels_changed": f"{changed:.5f}",
                    "ssim": f"{alike:.4f}",
                    "psnr": f"{noise:.2f}",
                }
            )
        if n % 10 == 0:
            print(f"{n} of {len(rows)} photos", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "versions.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["photo_id", "version", "path", "pixels_changed", "ssim", "psnr"])
        w.writeheader()
        w.writerows(records)
    print(f"wrote {len({r['path'] for r in records})} images, {len(records)} versions of {len(rows)} photos, to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
