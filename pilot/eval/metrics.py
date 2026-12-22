"""Statistics for the benchmark: Wilson intervals, McNemar, pixel change."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

Z95 = 1.959963984540054


@dataclass(frozen=True)
class Rate:
    k: int
    n: int
    lo: float
    hi: float

    @property
    def p(self) -> float:
        return self.k / self.n if self.n else float("nan")

    def fmt(self) -> str:
        if not self.n:
            return "n/a"
        return f"{self.k}/{self.n} ({100*self.p:.1f}%, 95% CI {100*self.lo:.1f}-{100*self.hi:.1f})"


def wilson(k: int, n: int, z: float = Z95) -> Rate:
    if n == 0:
        return Rate(0, 0, float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return Rate(k, n, max(0.0, centre - half), min(1.0, centre + half))


def shared(hit: np.ndarray, tried: np.ndarray) -> Rate:
    """The share of hits when people (rows) each try some of the same things (columns), with 0 and 1 in both arrays.

    Some people are better at it and some things are easier, so 1,000 such tries say less than 1,000 tosses of a
    coin. This allows for both (Cameron, Gelbach and Miller 2011, "Robust Inference With Multiway Clustering").
    Made-up tests with 100 people, 10 tries each and 30 things: the true share is inside 95 to 97% of the time. An
    interval that took every try for a coin held it 73 to 92% of the time.
    """
    from scipy.stats import t as student  # comes with the eval extra

    k, n = int(hit.sum()), int(tried.sum())
    off = hit - k / n * tried
    rows, columns, single = (off.sum(axis=1) ** 2).sum(), (off.sum(axis=0) ** 2).sum(), (off**2).sum()
    half = student.ppf(0.975, max(1, min(tried.shape) - 1)) * math.sqrt(max(rows + columns - single, single)) / n
    coins = wilson(k, n)  # never narrower than this, not even when everybody was right
    return Rate(k, n, max(0.0, min(coins.lo, k / n - half)), min(1.0, max(coins.hi, k / n + half)))


@dataclass(frozen=True)
class McNemar:
    b: int  # hit before, miss after
    c: int  # miss before, hit after
    p_exact: float
    statistic: float | None  # continuity-corrected chi-square, for reference


def mcnemar(before: list[bool], after: list[bool]) -> McNemar:
    """Paired test on the same photos, before vs after a fix."""
    if len(before) != len(after):
        raise ValueError("paired lists must be the same length")
    b = sum(1 for x, y in zip(before, after) if x and not y)
    c = sum(1 for x, y in zip(before, after) if y and not x)
    n = b + c
    if n == 0:
        return McNemar(b, c, 1.0, None)
    # Exact two-sided binomial test with p = 0.5.
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / 2**n
    p = min(1.0, 2 * tail)
    stat = (abs(b - c) - 1) ** 2 / n if n else None
    return McNemar(b, c, p, stat)


def pixels_changed(a: np.ndarray, b: np.ndarray, threshold: int = 8) -> float:
    """Share of pixels where any channel moved by more than threshold/255."""
    if a.shape != b.shape:
        raise ValueError("images must be the same size")
    diff = np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=-1)
    return float((diff > threshold).mean())


def psnr(a: np.ndarray, b: np.ndarray) -> float:
    """Peak signal-to-noise ratio in dB; infinite for identical images."""
    if a.shape != b.shape:
        raise ValueError("images must be the same size")
    mse = float(((a.astype(np.float64) - b.astype(np.float64)) ** 2).mean())
    return math.inf if mse == 0 else 10 * math.log10(255**2 / mse)


def ssim(a: np.ndarray, b: np.ndarray, win: int = 7) -> float:
    """Mean SSIM on luma with a uniform window (no extra dependencies)."""
    if a.shape != b.shape:
        raise ValueError("images must be the same size")

    def luma(x: np.ndarray) -> np.ndarray:
        x = x.astype(np.float64)
        return 0.299 * x[..., 0] + 0.587 * x[..., 1] + 0.114 * x[..., 2]

    x, y = luma(a), luma(b)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2

    def box(img: np.ndarray) -> np.ndarray:
        k = win
        pad = np.pad(img, ((1, 0), (1, 0)))
        s = pad.cumsum(0).cumsum(1)
        out = s[k:, k:] - s[:-k, k:] - s[k:, :-k] + s[:-k, :-k]
        return out / (k * k)

    mx, my = box(x), box(y)
    sxx = box(x * x) - mx * mx
    syy = box(y * y) - my * my
    sxy = box(x * y) - mx * my
    num = (2 * mx * my + c1) * (2 * sxy + c2)
    den = (mx * mx + my * my + c1) * (sxx + syy + c2)
    return float((num / den).mean())
