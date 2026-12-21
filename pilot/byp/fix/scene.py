"""Check both global appearance and local structure outside a proposed edit."""

from __future__ import annotations

import math

import numpy as np


def unchanged(
    before: np.ndarray, after: np.ndarray, outside: np.ndarray, max_mean_diff: float, *, min_context: float
) -> bool:
    if (
        before.shape != after.shape
        or before.ndim != 3
        or before.shape[2] != 3
        or before.dtype != np.uint8
        or after.dtype != np.uint8
        or outside.dtype != bool
        or before.shape[:2] != outside.shape
        or not outside.size
        or not math.isfinite(max_mean_diff)
        or max_mean_diff < 0
    ):
        return False
    # Sample at most 512x512 points even for full-size phone images.
    stride = max(1, math.ceil(max(outside.shape) / 512))
    keep = outside[::stride, ::stride]
    if keep.mean() < min_context:
        return False
    a, b = (frame[::stride, ::stride].astype(np.float32) for frame in (before, after))
    delta = np.abs(a - b).mean(axis=-1)
    if delta[keep].mean() > max_mean_diff:
        return False
    # One displaced object may contribute almost nothing to the mean.
    # Do not penalise small changes in texture from JPEG recompression.
    tile = 16
    h, w = keep.shape
    pad = ((-h) % tile, (-w) % tile)

    def total(image):
        block = np.pad(image, ((0, pad[0]), (0, pad[1])))
        return block.reshape(block.shape[0] // tile, tile, -1, tile).sum(axis=(1, 3))

    n = total(keep)
    valid = n >= 32
    if not valid.any():
        return False

    def mean(value):
        return total(value * keep)[valid] / n[valid]

    error = mean(delta)
    if error.max() > max(36.0, 2 * max_mean_diff):
        return False
    left, right = ((p[:, :, 0] + 2 * p[:, :, 1] + p[:, :, 2]) / 4 for p in (a, b))
    x, y = mean(left), mean(right)
    variance = mean(left * left + right * right) - x * x - y * y
    covariance = mean(left * right) - x * y
    similarity = (2 * covariance + 58.52) / (variance + 58.52)
    return bool(((similarity < 0.65) & (error > 6)).mean() < 0.06)
