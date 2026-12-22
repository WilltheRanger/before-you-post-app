"""Barcodes and QR codes in a photo: where they are, never what they say.

ZXing finds a square code however it lies. The long ones, on most boarding passes and parcels, it only finds
within 3 degrees of level, and nobody holds a pass that straight. So we also look for whatever looks like a code,
a dense block of light and dark with four sides on quiet paper, and turn each one straight before ZXing reads it.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import cv2
import numpy as np
import zxingcpp

from ..images import Box
from .regions import overlap

log = logging.getLogger("byp")

Point = tuple[float, float]

LOOK_PX = 1200  # the long edge a photo is searched at. Smaller print than this shows can't be read anyway
MOST_BLOCKS = 8
QUIET = 8  # light around a straightened code, in 1/100 of its longer side


@dataclass(frozen=True)
class Code:
    """A barcode in a photo: where it is and what kind it is. What it says is never kept."""

    corners: tuple[Point, ...]  # 0..1, clockwise from the code's own top left
    format: str  # as ZXing calls it: "PDF417", "QRCode", "Code128"...

    @property
    def box(self) -> Box:
        xs, ys = zip(*self.corners)
        return Box(min(xs), min(ys), max(xs), max(ys)).clamp()


def find_codes(rgb: np.ndarray) -> list[Code]:
    """Every code that can be read, by its corners."""
    h, w = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

    def code(kind: str, corners) -> Code:
        return Code(tuple((float(x) / w, float(y) / h) for x, y in corners), kind)

    out = [code(kind, corners) for kind, corners in _read(gray)]
    for block in blocks(gray):
        straight, turn = _straight(gray, block)
        for kind, corners in _read(straight) or _read(_sharper(straight)):
            # Back to where it is in the photo: the block may be the whole ticket, and the code a part of it.
            there = cv2.perspectiveTransform(np.array([corners], np.float32), np.linalg.inv(turn))[0]
            new = code(kind, there)
            if not any(overlap(new.box, c.box) > 0.5 for c in out):
                out.append(new)
    return out


def _read(gray: np.ndarray) -> list[tuple[str, list[Point]]]:
    """What ZXing reads: each code's kind and corners. When something that only looks like a PDF417 breaks its
    arithmetic it gives up on the whole photo, so then it gets each family of codes on its own."""
    try:
        found = zxingcpp.read_barcodes(gray)
    except ValueError:
        found = []
        for family in (zxingcpp.AllMatrix, zxingcpp.AllLinear, zxingcpp.PDF417):
            try:
                found += zxingcpp.read_barcodes(gray, formats=[family])
            except ValueError as exc:
                log.info("barcode reader skipped a family=%s", type(exc).__name__)
    sides = lambda p: [(c.x, c.y) for c in (p.top_left, p.top_right, p.bottom_right, p.bottom_left)]  # noqa: E731
    return [(c.format.name, sides(c.position)) for c in found]


def _straight(gray: np.ndarray, corners: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The part of a photo between four corners, seen from straight above, with some of the paper around it, and the
    matrix that turned it."""
    a, b, c, d = corners
    w = max(np.linalg.norm(b - a), np.linalg.norm(c - d))
    h = max(np.linalg.norm(d - a), np.linalg.norm(c - b))
    edge = 0.01 * QUIET * max(w, h) + 4
    k = min(3.0, max(1.0, 600 / max(w, h)))  # ZXing wants two pixels or so for the thinnest bar
    to = np.array([(edge, edge), (edge + w, edge), (edge + w, edge + h), (edge, edge + h)], np.float32) * k
    turn = cv2.getPerspectiveTransform(corners.astype(np.float32), to)
    size = (round((w + 2 * edge) * k), round((h + 2 * edge) * k))
    return cv2.warpPerspective(gray, turn, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), turn


def _sharper(gray: np.ndarray) -> np.ndarray:
    """For the thin bars of a parcel label, which a phone's lens washes out first."""
    return cv2.addWeighted(gray, 2.5, cv2.GaussianBlur(gray, (0, 0), 3), -1.5, 0)


def _ink(gray: np.ndarray) -> np.ndarray:
    """1 where something dark is printed on lighter paper, whatever the light."""
    h, w = gray.shape
    small = cv2.resize(gray, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
    n = max(3, round(0.1 * max(small.shape))) | 1
    around = np.ones((n, n), np.uint8)

    def smooth(a: np.ndarray) -> np.ndarray:
        a = cv2.GaussianBlur(a, (0, 0), n / 2)
        return cv2.resize(a, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32)

    paper, ink = smooth(cv2.dilate(small, around)), smooth(cv2.erode(small, around))
    return ((gray < paper - 0.45 * (paper - ink)) & (paper - ink > 45)).astype(np.uint8)


def blocks(gray: np.ndarray, look_px: int = LOOK_PX) -> list[np.ndarray]:
    """Whatever looks like a code, by its four corners, the clearest first: a solid four-sided block once the
    small gaps in it are closed, a third to three quarters of it ink, with many edges in it."""
    h, w = gray.shape
    k = min(1.0, look_px / max(h, w))
    small = cv2.resize(gray, (max(1, round(w * k)), max(1, round(h * k))), interpolation=cv2.INTER_AREA)
    H, W = small.shape
    ink = _ink(small)
    across = np.abs(np.diff(ink.astype(np.int8), axis=1))
    down = np.abs(np.diff(ink.astype(np.int8), axis=0))
    found: list[tuple[float, np.ndarray]] = []
    for part in (0.004, 0.007, 0.011, 0.016, 0.022, 0.03, 0.04):  # the gaps to close, as a share of the long edge
        n = max(3, round(part * max(H, W))) | 1
        closed = cv2.morphologyEx(
            cv2.copyMakeBorder(ink, n, n, n, n, cv2.BORDER_CONSTANT), cv2.MORPH_CLOSE, np.ones((n, n), np.uint8)
        )[n:-n, n:-n]
        count, labels, stats, _ = cv2.connectedComponentsWithStats(closed)
        for i in range(1, count):
            x, y, bw, bh, size = stats[i]
            if size < 0.0015 * H * W or x == 0 or y == 0 or x + bw == W or y + bh == H:
                continue
            here = (labels[y : y + bh, x : x + bw] == i).astype(np.uint8)
            outline = max(cv2.findContours(here, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0], key=cv2.contourArea)
            hull = cv2.convexHull(outline)
            if len(hull) < 4:
                continue
            quad = cv2.approxPolyN(hull, 4, ensure_convex=True).reshape(-1, 2).astype(np.float32)
            full = max(1.0, cv2.contourArea(quad))
            solid = cv2.contourArea(outline) / full
            sides = np.linalg.norm(quad - np.roll(quad, -1, 0), axis=1)
            if solid < 0.86 or max(sides) > 16 * max(1.0, min(sides)):
                continue
            inside = np.zeros((bh, bw), np.uint8)
            cv2.fillConvexPoly(inside, quad.astype(np.int32), 1)
            dark = ink[y : y + bh, x : x + bw][inside > 0].mean()
            edges = across[y : y + bh, x : x + bw - 1][inside[:, 1:] > 0].sum()
            edges += down[y : y + bh - 1, x : x + bw][inside[1:] > 0].sum()
            if 0.28 < dark < 0.8 and edges / np.sqrt(full) >= 14:  # as many as one meets crossing it once
                found.append((full * solid**8, _clockwise((quad + (x, y)) / k)))
    found.sort(key=lambda f: -f[0])
    kept: list[np.ndarray] = []
    for _, quad in found:
        middle = tuple(map(float, quad.mean(0)))
        if len(kept) < MOST_BLOCKS and all(cv2.pointPolygonTest(q, middle, False) < 0 for q in kept):
            kept.append(quad)
    return kept


def _clockwise(quad: np.ndarray) -> np.ndarray:
    """The corners from the top left on, clockwise, the longer side of the two first."""
    middle = quad.mean(0)
    quad = quad[np.argsort(np.arctan2(quad[:, 1] - middle[1], quad[:, 0] - middle[0]))]
    side = np.linalg.norm(quad - np.roll(quad, -1, 0), axis=1)
    if side[0] + side[2] < side[1] + side[3]:
        quad = np.roll(quad, -1, 0)
    if quad[1][0] < quad[0][0]:  # never upside down
        quad = np.roll(quad, 2, 0)
    return quad.astype(np.float32)
