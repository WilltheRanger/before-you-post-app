"""Fill a clue so the wall, sign or plate looks blank.

Only pixels inside the clue change. The original pixels there are thrown
away, not softened, so nothing can be recovered from the result.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

import numpy as np

from ..images import Box


class Filler(Protocol):
    name: str

    def fill(self, rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
        """``rgb`` is HxWx3 uint8, ``mask`` is HxW bool; returns a filled copy."""
        ...


def box_mask(h: int, w: int, box: Box, pad: float = 0.12) -> np.ndarray:
    """The box plus a margin, so no edge of a letter is left to read."""
    x0, y0, x1, y1 = box.to_pixels(w, h)
    m = max(2, round(pad * min(x1 - x0, y1 - y0)))
    mask = np.zeros((h, w), bool)
    mask[max(0, y0 - m) : min(h, y1 + m), max(0, x0 - m) : min(w, x1 + m)] = True
    return mask


def _window(mask: np.ndarray, context: float, min_px: int) -> tuple[slice, slice]:
    """The masked area with some surroundings."""
    ys, xs = np.where(mask)
    h, w = mask.shape
    m = max(min_px, round(context * max(np.ptp(ys) + 1, np.ptp(xs) + 1)))
    return (
        slice(max(0, int(ys.min()) - m), min(h, int(ys.max()) + 1 + m)),
        slice(max(0, int(xs.min()) - m), min(w, int(xs.max()) + 1 + m)),
    )


def add_grain(filled: np.ndarray, original: np.ndarray, mask: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Give the fill the same fine noise as its surroundings; a too-clean patch stands out."""
    around = ~mask
    if around.sum() < 64:
        return filled

    def noise(img: np.ndarray, where: np.ndarray) -> float:
        luma = img.astype(np.float32).mean(axis=2)
        d = (luma[:, 1:] - luma[:, :-1])[where[:, 1:] & where[:, :-1]]
        # Median, so real edges don't count as noise.
        return float(np.median(np.abs(d)) / (0.6745 * np.sqrt(2))) if d.size else 0.0

    extra = noise(original, around) ** 2 - noise(filled, mask) ** 2
    if extra <= 0.05:
        return filled
    sigma = min(float(np.sqrt(extra)), 12.0)
    out = filled.astype(np.float32)
    grain = rng.normal(0.0, sigma, mask.shape).astype(np.float32)
    out[mask] += grain[mask][:, None]
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


class PlainFiller:
    """NumPy only: a smooth surface stretched across the hole from its edges.

    Good enough for flat signs and walls, and needs nothing installed.
    """

    name = "plain"

    def fill(self, rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
        if not mask.any() or mask.all():
            return rgb.copy()
        win = _window(mask, 0.0, 1)
        img, hole = rgb[win].astype(np.float32), mask[win]
        if hole.all():
            return rgb.copy()
        # Solve small first, then refine: far fewer steps than starting at full size.
        values = np.where(hole[..., None], img[~hole].mean(axis=0), img)
        sizes = [1]
        while min(hole.shape) // (sizes[-1] * 2) >= 8:
            sizes.append(sizes[-1] * 2)
        for step in reversed(sizes):
            known, small = values[::step, ::step].copy(), hole[::step, ::step]
            for _ in range(60):
                p = np.pad(known, ((1, 1), (1, 1), (0, 0)), mode="edge")
                mean = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4
                known = np.where(small[..., None], mean, known)
            up = np.repeat(np.repeat(known, step, 0), step, 1)[: hole.shape[0], : hole.shape[1]]
            values = np.where(hole[..., None], up, img)
        out = rgb.copy()
        out[win] = np.clip(np.rint(values), 0, 255).astype(np.uint8)
        return out


class OpenCvFiller:
    """OpenCV inpainting: fast, no model, fine on plain surfaces."""

    name = "opencv"

    def __init__(self) -> None:
        import cv2  # noqa: F401  fail at start-up, not on the first photo

    def fill(self, rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
        import cv2

        if not mask.any():
            return rgb.copy()
        win = _window(mask, 0.25, 12)
        out = rgb.copy()
        crop = np.ascontiguousarray(rgb[win])
        filled = cv2.inpaint(crop, mask[win].astype(np.uint8) * 255, 5, cv2.INPAINT_TELEA)
        out[win] = np.where(mask[win][..., None], filled, crop)
        return out


class AutoFiller:
    """OpenCV on flat surfaces, a learned model on textured ones.

    On a plain sign a model can shift the colour slightly; on brick or siding
    OpenCV smears the pattern. Each is used where it looks right.
    """

    def __init__(self, flat: Filler, textured: Filler, flat_std: float = 10.0) -> None:
        self.name = textured.name
        self._flat, self._textured, self._flat_std = flat, textured, flat_std

    def fill(self, rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
        if not mask.any():
            return rgb.copy()
        win = _window(mask, 0.0, 6)
        edge = rgb[win][~mask[win]].astype(np.float32).mean(axis=1)
        flat = edge.size > 0 and float(edge.std()) < self._flat_std
        return (self._flat if flat else self._textured).fill(rgb, mask)


def default_filler(model_path: str) -> str:
    """The best tool we have installed."""
    name = Path(model_path).name.lower()
    return next((n for n in ("lama", "migan") if n in name), "opencv")


def make_filler(name: str, model_path: str = "") -> Filler:
    if name == "plain":
        return PlainFiller()
    if name == "opencv":
        return OpenCvFiller()
    if name in ("migan", "lama"):
        from .onnx_fill import LamaFiller, MiganFiller

        model = MiganFiller if name == "migan" else LamaFiller
        return AutoFiller(OpenCvFiller(), model(model_path))
    raise ValueError(f"unknown BYP_FILLER={name!r}")
