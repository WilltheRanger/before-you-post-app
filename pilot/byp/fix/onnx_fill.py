"""Learned fills through ONNX Runtime, for walls with a pattern.

- MI-GAN: 28 MB and quick.
- LaMa: 208 MB and slower, but it kept brick lines straighter in our test.

Get either with ``python scripts/fetch_models.py``, then set BYP_FILL_MODEL to
the file. Each clue is filled in a square crop with its surroundings, and only
the clue's own pixels are copied back.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from .fill import PlainFiller

LAMA_SIZE = 512


def _session(path: str):
    if not path or not Path(path).is_file():
        raise ValueError("BYP_FILL_MODEL must point to the model file; run scripts/fetch_models.py")
    import onnxruntime as ort

    return ort.InferenceSession(path, providers=["CPUExecutionProvider"])


class _CropFiller:
    """Cuts out a square around the clue and puts the filled pixels back."""

    def __init__(self, path: str = "", session=None) -> None:
        self._session = session or _session(path)

    def _fill_square(self, square: np.ndarray, hole: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    def fill(self, rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
        if not mask.any():
            return rgb.copy()
        h, w = mask.shape
        ys, xs = np.where(mask)
        cy, cx = (int(ys.min()) + int(ys.max())) // 2, (int(xs.min()) + int(xs.max())) // 2
        # Three times the clue's size, so the model sees what surrounds it.
        side = max(256, 3 * max(int(np.ptp(ys)), int(np.ptp(xs))) + 3)
        y0, x0 = max(0, min(cy - side // 2, h - side)), max(0, min(cx - side // 2, w - side))
        y1, x1 = min(h, y0 + side), min(w, x0 + side)
        crop, hole = rgb[y0:y1, x0:x1], mask[y0:y1, x0:x1]
        ch, cw = hole.shape
        # Mirror the edges where the photo is smaller than the square.
        pad = ((0, side - ch), (0, side - cw))
        square, sq_hole = np.pad(crop, (*pad, (0, 0)), mode="symmetric"), np.pad(hole, pad, mode="symmetric")
        # Nothing of the clue goes into the model. Surrounding colours stand in for
        # it, because a black hole would bleed dark edges into the result.
        square = PlainFiller().fill(square, sq_hole)
        back = self._fill_square(square, sq_hole)[:ch, :cw]
        result = rgb.copy()
        result[y0:y1, x0:x1] = np.where(hole[..., None], back, crop)
        return result


class MiganFiller(_CropFiller):
    name = "migan"

    def _fill_square(self, square: np.ndarray, hole: np.ndarray) -> np.ndarray:
        # This model's mask is the other way round: 255 keeps, 0 fills.
        keep = np.where(hole, 0, 255).astype(np.uint8)
        out = self._session.run(
            None, {"image": square.transpose(2, 0, 1)[None], "mask": keep[None, None]}
        )[0][0]
        return out.transpose(1, 2, 0)


class LamaFiller(_CropFiller):
    name = "lama"

    def _fill_square(self, square: np.ndarray, hole: np.ndarray) -> np.ndarray:
        size = (LAMA_SIZE, LAMA_SIZE)
        img = np.asarray(Image.fromarray(square).resize(size, Image.LANCZOS), np.float32) / 255
        m = np.asarray(Image.fromarray(hole.astype(np.uint8) * 255).resize(size, Image.BILINEAR)) > 0
        img = np.where(m[..., None], 0, img).astype(np.float32)
        out = self._session.run(
            None, {"image": img.transpose(2, 0, 1)[None], "mask": m.astype(np.float32)[None, None]}
        )[0][0]
        filled = np.clip(np.rint(out.transpose(1, 2, 0)), 0, 255).astype(np.uint8)
        return np.asarray(Image.fromarray(filled).resize(hole.shape[::-1], Image.LANCZOS))
