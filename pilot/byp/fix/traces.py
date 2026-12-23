"""Old words that a fix left standing, taken off by our own code.

The image model letters a sign anew or takes a name off a wall, and now and then some of the old letters stay: their
tops look out over the new sign, the end of the line goes on beside it, or the name still shows faintly in the stone
(7 of 15 photos, Dec 23). Another picture costs 4 to 6 cents and may leave them again. This costs nothing.

Our own reader says where the lines of writing were in the original. Whatever is different there from the wall beside
it are the letters. Where the new picture still has the same shapes in the same places, they are covered with a piece
of the wall from nearby, the one whose surroundings fit best: bricks go on as bricks. Where no old letter shows,
nothing is touched.

Off (``BYP_EDIT_TRACES``). It worked on drawings, but on 15 real photos it helped one a little and made two worse.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass

import cv2
import numpy as np

from ..images import Box
from .regions import Region, area, corners, part_in, shared
from .seams import carried

Lines = Callable[[np.ndarray], list[Region]]  # every line of writing in a small picture, with its corners

LEAST = 7  # pixels: nobody reads letters smaller than this
FINE = 40  # pixels: letters are looked for at this height, however large they are
AROUND = 0.16  # of a letter's height: its shadow and soft edge reach this far past the line
SAME = 0.5  # how alike the shapes in the old and the new picture have to be, 0 to 1
FAINT = 4.0  # levels of 255: nobody sees letters fainter than this
MOST = 0.7  # of the line: if more than this would count as letters, they weren't told from the wall
CUT = 0.15  # a box that takes in this much of a line cuts through it
HALF = 0.5  # and with this much of it, the line is what the box is for


@dataclass(frozen=True)
class Old:
    """A line of writing in the original, at the size it is looked at."""

    at: tuple[int, int, int, int]  # the part of the photo around it, in pixels
    corners: np.ndarray  # in that part
    ink: np.ndarray  # which pixels are letters
    relief: np.ndarray  # how they differ from what they are on
    size: float  # how high they are
    of: tuple[Box, ...] = ()  # the boxes that hold it or cut through it
    meant: bool = True  # one of them holds it. Otherwise it only runs into something that changed


def find(
    photo: np.ndarray, boxes: Iterable[Box], lines: Lines, read: Iterable[Region] = (), stay: Collection[Box] = ()
) -> list[Old]:
    """The lines of writing that some boxes of the original hold or cut through. ``read``: those that were found in the
    photo as a whole. A closer look finds smaller ones. ``stay``: signs that don't change."""
    h, w = photo.shape[:2]
    boxes, seen = list(boxes), [r for r in read if r.text]
    for b in boxes:
        x0, y0, x1, y1 = b.to_pixels(w, h)
        rim = 12 + min(max(x1 - x0, y1 - y0) // 2, 3 * min(x1 - x0, y1 - y0))
        left, top = max(0, x0 - rim), max(0, y0 - rim)
        part = photo[top : y1 + rim, left : x1 + rim]
        for r in lines(part):
            at = tuple(((left + x * part.shape[1]) / w, (top + y * part.shape[0]) / h) for x, y in corners(r))
            seen.append(Region(r.kind, Box(*map(min, zip(*at)), *map(max, zip(*at))), None, at))
    out: list[Region] = []
    for r in sorted(seen, key=lambda r: -area(r.box)):  # the end of a line is part of that line
        if not any(shared(r, x) > 0.6 for x in out):
            out.append(r)
    olds = []
    for r in out:
        of = {b: much for b in boxes if (much := part_in(r, b)) >= CUT}
        if of and not any(part_in(r, s) > HALF for s in stay):
            olds.append(_letters(photo, r, of))
    return [old for old in olds if old is not None]


def _letters(photo: np.ndarray, line: Region, of: Mapping[Box, float]) -> Old | None:
    """What is written on a line, told from the wall by what the wall is like beside it."""
    h, w = photo.shape[:2]
    q = np.float32(corners(line)) * np.float32([w, h])
    size = _height(q)
    if size < LEAST:
        return None
    x0, y0 = np.maximum(0, np.floor(q.min(axis=0) - 3 * size)).astype(int).tolist()
    x1, y1 = np.minimum([w, h], np.ceil(q.max(axis=0) + 3 * size)).astype(int).tolist()
    part, small = _shrunk(photo[y0:y1, x0:x1], size)
    q = (q - np.float32([x0, y0])) * small
    size *= small
    band = _inside(part.shape[:2], q, size, AROUND)
    off = _soft(part - bare_wall(part, q, size), size)
    much = np.abs(off).max(axis=2)
    core = much[_inside(part.shape[:2], q, size, 0.0)]
    if not core.size:
        return None
    ink = band & (much > max(6.0, 1.6 * float(np.median(much[band])), 0.3 * float(np.percentile(core, 92))))
    # The edge of a board above or below the letters is none of them: all of those come through the middle of the line.
    _, piece = cv2.connectedComponents(ink.astype(np.uint8), connectivity=8)
    middle = np.unique(piece[_inside(part.shape[:2], q, size, -0.25)])
    ink &= np.isin(piece, middle[middle > 0])
    if not ink.any() or ink.sum() > MOST * band.sum():
        return None
    return Old((x0, y0, x1, y1), q, ink, off * ink[..., None], size, tuple(of), max(of.values()) > HALF)


def wipe(
    photo: np.ndarray, old: Old, covered: Collection[Box] = (), new: bool = False
) -> tuple[np.ndarray, np.ndarray] | None:
    """The part of the photo around an old line without what still shows of it, and how much to take of each pixel.
    None if nothing does. ``covered``: where a sign of ours is, or, if the picture is a ``new`` one with that sign on
    it, where it can be seen."""
    h, w = photo.shape[:2]
    x0, y0, x1, y1 = old.at
    hidden = np.zeros((y1 - y0, x1 - x0), bool)
    for box in covered:
        a, b, c, d = box.to_pixels(w, h)
        hidden[max(0, b - y0) : max(0, d - y0), max(0, a - x0) : max(0, c - x0)] = True
    small = old.ink.shape[::-1]
    open_ = cv2.resize(hidden.astype(np.uint8), small, interpolation=cv2.INTER_NEAREST) == 0
    if not (old.ink & open_).any():
        return None
    full = photo[y0:y1, x0:x1]
    shows = _showing(cv2.resize(full, small, interpolation=cv2.INTER_AREA).astype(np.float32), old, open_)
    if shows is None:
        return None
    k = full.shape[1] / small[0]
    corners_, size = old.corners * k, old.size * k
    big = lambda x: cv2.resize(x.astype(np.float32), full.shape[1::-1], interpolation=cv2.INTER_LINEAR)  # noqa: E731
    was = full.astype(np.float32)
    foreign = hidden if new else np.zeros_like(hidden)
    wall = bare_wall(was, corners_, size, foreign)
    # In the light that there is between the letters.
    between = _inside(full.shape[:2], corners_, size, 0.4) & (big(_wider(old.ink, 0.10 * old.size)) < 0.01) & ~foreign
    wall += carried(was - wall, between.astype(np.float32))
    weight = cv2.GaussianBlur(big(_wider(shows, 0.08 * old.size)), (0, 0), max(0.8, 0.02 * size))
    weight[hidden] = 0.0
    return np.clip(np.rint(wall), 0, 255).astype(np.uint8), weight


def _showing(part: np.ndarray, old: Old, open_: np.ndarray) -> np.ndarray | None:
    """Which of the old letters' pixels can still be told from what lies between them, as they could before."""
    near = (_wider(old.ink, 0.25 * old.size) & open_).astype(np.float32)[..., None]
    mean = lambda x: cv2.GaussianBlur(x, (0, 0), 0.3 * old.size)  # noqa: E731
    n = np.maximum(mean(near), 1e-3)[..., None]

    def common(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        each = mean(x * y * near) / n - (mean(x * near) / n) * (mean(y * near) / n)
        return each.sum(axis=2)

    was, now = old.relief, _soft(part, old.size)
    both, own = common(was, now), np.maximum(common(was, was), 1.0)
    alike, left = both / np.sqrt(own * np.maximum(common(now, now), 1.0)), both / own
    seen = left * float(np.percentile(np.abs(was).max(axis=2)[old.ink], 80)) > FAINT
    letters = old.ink & open_
    if not old.meant and (letters & (alike > SAME) & (left > 0.7)).sum() > (1 - CUT) * old.ink.sum():
        return None  # a line of something else, and all of it is as it was
    share = lambda x: cv2.GaussianBlur(x.astype(np.float32), (0, 0), 0.5 * old.size)  # noqa: E731
    # Most of what was written there shows, and it's not a spot that happens to be alike.
    sure = letters & (share(letters & (alike > SAME) & seen) > 0.5 * share(letters))
    if not sure.any():
        return None
    # With it goes the rest of a letter that fades out.
    _, piece = cv2.connectedComponents((sure | (letters & (alike > SAME / 2) & seen)).astype(np.uint8))
    return np.isin(piece, np.unique(piece[sure]))


def bare_wall(picture: np.ndarray, q: np.ndarray, size: float, foreign: np.ndarray | None = None) -> np.ndarray:
    """``picture`` as if nothing had ever been written on a line of it. ``foreign``: pixels that aren't of the wall."""
    # A rim of nothing around it: a place at the edge of the picture may be the only one that fits.
    rim = _rim(size)
    out = cv2.copyMakeBorder(picture, rim, rim, rim, rim, cv2.BORDER_REPLICATE)
    shape, q = out.shape[:2], q + rim
    line = _inside(shape, q, size, AROUND)
    known = ~line
    known[:rim] = known[-rim:] = known[:, :rim] = known[:, -rim:] = False
    if foreign is not None:
        known[rim:-rim, rim:-rim] &= ~foreign
    long = (q[1] + q[2] - q[0] - q[3]) / 2
    length = float(np.linalg.norm(long))
    pieces = max(1, round(length / (2 * size)))
    y, x = np.mgrid[0 : shape[0], 0 : shape[1]].astype(np.float32)
    along = ((x - q[:, 0].mean()) * long[0] + (y - q[:, 1].mean()) * long[1]) / max(1.0, length**2) + 0.5
    piece = np.clip((along * pieces).astype(int), 0, pieces - 1)
    for i in range(pieces):  # one after the other, so that each goes on where the one before it stopped
        _fill(out, line & (piece == i), known, size)
    return out[rim:-rim, rim:-rim]


def _rim(size: float) -> int:
    """How much around a hole has to fit."""
    return max(2, round(0.35 * size))


def _fill(picture: np.ndarray, hole: np.ndarray, known: np.ndarray, size: float) -> None:
    """Fill a hole from the place nearby that fits, or in halves if there is none as large as it."""
    rows, cols = (np.flatnonzero(hole.any(axis=i)) for i in (1, 0))
    if not rows.size:
        return
    top, left, high, wide = int(rows[0]), int(cols[0]), int(np.ptp(rows)) + 1, int(np.ptp(cols)) + 1
    rim = _rim(size)
    here = slice(max(0, top - rim), top + high + rim), slice(max(0, left - rim), left + wide + rim)
    spot = hole[here]
    around = _wider(spot, rim) & ~spot & known[here]
    found = None
    if around.sum() >= 0.15 * rim * (high + wide):
        found = _twin_of(picture, here, spot, around, known, size, max(high, wide) > 1.2 * size)
    if found:
        dy, dx = found
        there = tuple(slice(s.start + d, s.start + d + n) for s, d, n in zip(here, (dy, dx), spot.shape))
        there_is = around & known[there]
        new = picture[there] + carried(picture[here] - picture[there], there_is.astype(np.float32))
    elif max(high, wide) > max(4, 0.3 * size):
        half = np.zeros_like(hole)
        if 1.5 * high >= wide:
            half[: top + high // 2] = True
        else:
            half[:, : left + wide // 2] = True
        _fill(picture, hole & half, known, size)
        _fill(picture, hole & ~half, known, size)
        return
    else:
        more = round(size)
        here = slice(max(0, top - more), top + high + more), slice(max(0, left - more), left + wide + more)
        spot = hole[here]
        new = carried(picture[here], known[here].astype(np.float32))
    picture[here][spot] = new[spot]
    known |= hole


def _twin_of(
    picture: np.ndarray,
    here: tuple[slice, slice],
    spot: np.ndarray,
    around: np.ndarray,
    known: np.ndarray,
    size: float,
    picky: bool,
) -> tuple[int, int] | None:
    """How far away the place is whose surroundings are most like those of a hole, up to a change of light. ``picky``:
    none is better than one that doesn't fit."""
    far = round(3 * size)
    top, left = max(0, here[0].start - far), max(0, here[1].start - far)
    there = slice(top, here[0].start + spot.shape[0] + far), slice(left, here[1].start + spot.shape[1] + far)
    has = known[there].astype(np.float32)
    mask = around.astype(np.float32)
    grey = lambda x: x @ np.float32([0.3, 0.59, 0.11])  # noqa: E731
    own = grey(picture[here])
    middle = float(own[around].mean())
    own, others = (own - middle) * mask, (grey(picture[there]) - middle) * has

    def over(big: np.ndarray, small: np.ndarray) -> np.ndarray:
        return cv2.matchTemplate(big, small, cv2.TM_CCORR)

    n = np.maximum(over(has, mask), 1e-3)
    off = over(has, own * own) + over(others * others, mask) - 2 * over(others, own)
    lighter = (over(has, own) - over(others, mask)) / n
    off = np.maximum(off / n - 0.8 * lighter**2, 0)
    y, x = np.mgrid[0 : off.shape[0], 0 : off.shape[1]].astype(np.float32)
    away = np.hypot(y + top - here[0].start, x + left - here[1].start) / size
    off = (off + 10) * (1 + 0.04 * away)
    off[(n < 0.6 * mask.sum()) | (over(1 - has, spot.astype(np.float32)) > 0.5)] = np.inf
    best = np.unravel_index(int(off.argmin()), off.shape)
    if not np.isfinite(off[best]) or (picky and off[best] > 20 + 0.8 * float((own * own).sum() / mask.sum())):
        return None
    return int(best[0]) + top - here[0].start, int(best[1]) + left - here[1].start


def _shrunk(part: np.ndarray, size: float) -> tuple[np.ndarray, float]:
    k = min(1.0, FINE / size)
    if k < 1:
        part = cv2.resize(part, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    return part.astype(np.float32), k


def _soft(x: np.ndarray, size: float) -> np.ndarray:
    """Without the grain of the wall, which is finer than a letter."""
    return cv2.GaussianBlur(x, (0, 0), max(0.8, 0.04 * size))


def _height(q: np.ndarray) -> float:
    return float(min(np.linalg.norm(q[3] - q[0]), np.linalg.norm(q[1] - q[0])))


def _inside(shape: tuple[int, int], q: np.ndarray, size: float, more: float) -> np.ndarray:
    """The pixels of a line, and of ``more`` times the height of its letters around it."""
    mid = q.mean(axis=0)
    u, v = (q[1] + q[2] - q[0] - q[3]) / 4, (q[2] + q[3] - q[0] - q[1]) / 4
    u, v = (x * max(0.0, 1 + more * size / max(1.0, float(np.linalg.norm(x)))) for x in (u, v))
    out = np.zeros(shape, np.uint8)
    corners = np.clip([mid - u - v, mid + u - v, mid + u + v, mid - u + v], -4000, 4000)
    cv2.fillConvexPoly(out, np.rint(corners * 16).astype(np.int32), 1, shift=4)
    return out > 0


def _wider(x: np.ndarray, by: float) -> np.ndarray:
    r = max(1, round(by))
    return cv2.dilate(x.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
