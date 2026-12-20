"""Compare the fill tools on made-up surfaces, where the right answer is known.

Text is written on each surface, filled over, and the result compared with the
surface before the text. Higher PSNR is closer to the truth.

    python scripts/bench_fill.py [--migan models/migan_pipeline_v2.onnx] [--lama models/lama_fp32.onnx]
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from byp.fix.fill import OpenCvFiller, PlainFiller, box_mask, make_filler  # noqa: E402
from byp.images import Box  # noqa: E402
from eval.metrics import psnr  # noqa: E402

W, H = 1600, 1200
CLUES = (Box(0.12, 0.2, 0.34, 0.27), Box(0.6, 0.45, 0.7, 0.53), Box(0.3, 0.75, 0.62, 0.83))


def surfaces(rng: np.random.Generator) -> dict[str, np.ndarray]:
    y, x = np.mgrid[0:H, 0:W]

    def rgb(luma: np.ndarray, tint: tuple[float, float, float]) -> np.ndarray:
        grain = rng.normal(0, 3, (H, W))
        return np.clip((luma + grain)[..., None] * np.array(tint), 0, 255).astype(np.uint8)

    row = y // 48
    mortar = (y % 48 < 5) | ((x + (row % 2) * 60) % 120 < 5)
    blobs = np.asarray(
        Image.fromarray(rng.integers(40, 200, (H // 12, W // 12), np.uint8)).resize((W, H), Image.BICUBIC), float
    )
    return {
        "plain wall": rgb(170 - y * 0.03, (1.0, 0.95, 0.85)),
        "siding": rgb(np.where(y % 64 < 5, 110.0, 190 - (y % 64) * 0.4), (0.9, 0.95, 1.0)),
        "brick": rgb(np.where(mortar, 200.0, 120 + (row * 37 + x // 120 * 53) % 25), (1.0, 0.65, 0.55)),
        "foliage": rgb(blobs, (0.6, 0.9, 0.4)),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--migan")
    ap.add_argument("--lama")
    args = ap.parse_args()
    fillers = [PlainFiller(), OpenCvFiller()]
    fillers += [make_filler(n, p) for n, p in (("migan", args.migan), ("lama", args.lama)) if p]
    print("| Surface | " + " | ".join(f"{f.name} dB" for f in fillers) + " |")
    print("|---|" + "---|" * len(fillers))
    times: dict[str, list[float]] = {f.name: [] for f in fillers}
    for name, truth in surfaces(np.random.default_rng(0)).items():
        img = Image.fromarray(truth)
        d = ImageDraw.Draw(img)
        for b in CLUES:
            x0, y0, x1, y1 = b.to_pixels(W, H)
            d.text(((x0 + x1) / 2, (y0 + y1) / 2), "4821", font=ImageFont.load_default((y1 - y0) * 0.8), fill="black", anchor="mm")
        photo = np.asarray(img)
        masks = [box_mask(H, W, b) for b in CLUES]
        cells = []
        for f in fillers:
            out = photo
            for m in masks:
                t = time.perf_counter()
                out = f.fill(out, m)
                times[f.name].append(time.perf_counter() - t)
            cells.append(statistics.mean(psnr(out[m][None], truth[m][None]) for m in masks))
        print(f"| {name} | " + " | ".join(f"{c:.1f}" for c in cells) + " |")
    print("| seconds per clue | " + " | ".join(f"{statistics.mean(t):.2f}" for t in times.values()) + " |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
