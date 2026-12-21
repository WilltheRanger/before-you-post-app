"""Run the real GeoCLIP adjustment locally on the app's fictional illustrations.

Uses only an installed backbone and bundled fixtures. No location inputs,
model guesses, photo storage, network calls or private evaluation splits.
"""

from __future__ import annotations

import io
import json
import os
from collections.abc import Iterable
from pathlib import Path

import numpy as np
from byp.fix.trap import GeoClipTrap, encodings, improves
from byp.images import encode_jpeg
from PIL import Image

PHOTOS = Path(__file__).resolve().parents[2] / "web/src/assets/photos"


def compare(trap: GeoClipTrap, files: Iterable[bytes]) -> dict:
    attempts, held_out = 0, 0
    ratios: list[float] = []
    errors: list[float] = []
    for raw in files:
        attempts += 1
        result = trap.protect(raw)
        if result is None:
            continue
        before, after = (
            trap.measure(encodings(raw, verify=True)),
            trap.measure(encodings(result, verify=True)),
        )
        if not improves(before[:2], after[:2]):
            raise ValueError("The accepted JPEG did not meet the two-view criterion")
        ratios.append(max(after[i][0] / before[i][0] for i in (0, 1)))
        held_out += int(improves(before[2:], after[2:]))
        with Image.open(io.BytesIO(raw)) as a, Image.open(io.BytesIO(result)) as b:
            errors.append(
                float(np.abs(np.asarray(a, dtype=np.float32) - np.asarray(b, dtype=np.float32)).mean())
            )
    return {
        "attempts": attempts,
        "accepted": len(ratios),
        "held_out": held_out,
        "worst_ratio": round(max(ratios), 4) if ratios else None,
        "median_ratio": round(float(np.median(ratios)), 4) if ratios else None,
        "mean_pixel_change": round(float(np.mean(errors)), 3) if errors else None,
        "worst_mean_pixel_change": round(max(errors), 3) if errors else None,
    }


def illustrations() -> Iterable[bytes]:
    for path in sorted(PHOTOS.rglob("*.webp")):
        with Image.open(path) as image:
            yield encode_jpeg(image.convert("RGB"))


if __name__ == "__main__":
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch

    torch.set_num_threads(3)
    print(json.dumps(compare(GeoClipTrap(), illustrations()), indent=2))
