"""The signs we made up, without their writing: for the copy of the photo that only the check sees.

The check must not read the names we made up, or it calls them a street to look for. One colour over the whole
sign (``Patch.flat``) hid them, but it left a rectangle, and the check takes rectangles for something that was
covered up. So our own reader finds our writing on the sign, and only that comes off: to a sign's plate its letters
are holes, and they are filled with the plate's own colour.

Only what reads as ours is taken off. Anything else on the sign may be left of the real one, so the check sees it.
"""

from __future__ import annotations

from collections.abc import Callable
from difflib import SequenceMatcher

import cv2
import numpy as np

from ..images import Box
from .regions import Region, area
from .seams import carried

# How a sign is looked at: how many pixels it gets, and how much wider it is made. At the first size our reader
# takes a tenth of a second. It can't read a sign seen from the side unless its letters get their width back, and
# a very small one takes a closer look.
LOOKS = ((320, 1.0), (320, 1.6), (640, 1.0))

Lines = Callable[[np.ndarray], list[Region]]  # every line of writing in a small picture, with its corners


def bare(picture: np.ndarray, signs: dict[Box, tuple[str, ...]], lines: Lines) -> tuple[np.ndarray, set[Box]]:
    """``picture`` with our writing taken off the ``signs``, and the signs on which none is left. For each sign
    it takes what we wrote on it and what may be there as well (a cross street). If the image model chose the
    words, that is empty."""
    out, done = picture.copy(), set()
    # The smallest first: where two blades on a post cross, clearing the big one takes letters off the small one in
    # front of it, and what is left of those can't be read any more.
    for box, (text, *also) in sorted(signs.items(), key=lambda sign: area(sign[0])):
        if any(_wipe(out, box, _letters(text), list(map(_letters, also)), lines, *look) for look in LOOKS):
            done.add(box)
    return out, done


def _wipe(
    picture: np.ndarray, box: Box, text: str, also: list[str], lines: Lines, size: int, wider: float
) -> bool:
    h, w = picture.shape[:2]
    x0, y0, x1, y1 = box.to_pixels(w, h)
    more = round(0.1 * max(x1 - x0, y1 - y0)) + 3
    part = picture[max(0, y0 - more) : y1 + more, max(0, x0 - more) : x1 + more]
    ph, pw = part.shape[:2]
    k = size / max(ph, pw * wider)
    small = (max(1, round(pw * wider * k)), max(1, round(ph * k)))
    way = cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC
    left, top = x0 - max(0, x0 - more), y0 - max(0, y0 - more)
    here = Box(left / pw, top / ph, (left + x1 - x0) / pw, (top + y1 - y0) / ph)

    def look(rgb: np.ndarray) -> tuple[list[np.ndarray], list[np.ndarray], int]:
        """The corners of our lines and of the others on this sign, and how many letters of the text were read."""
        mine, others, read = [], [], 0
        for r in lines(rgb):
            corners = np.float32(r.quad) * small
            x, y = (corners.mean(axis=0) / small).tolist()
            line = _letters(r.text or "")
            same = _alike(line, text)
            if here.x0 <= x <= here.x1 and here.y0 <= y <= here.y1 and (same or any(_alike(line, a) for a in also if a)):
                mine.append(corners)
                read += same
            else:
                others.append(corners)
        return mine, others, read

    seen = cv2.resize(part, small, interpolation=way)
    mine, others, read = look(seen)
    if not mine or read < 0.5 * len(text):
        return False
    wiped = without(seen.astype(np.float32), mine, others)
    if wiped is None:
        return False
    fill, ink = (cv2.resize(x, (pw, ph), interpolation=cv2.INTER_LINEAR) for x in wiped)
    share = np.clip(1.4 * ink - 0.1, 0, 1)[..., None]
    clean = np.clip(np.rint(part * (1 - share) + fill * share), 0, 255).astype(np.uint8)
    if look(cv2.resize(clean, small, interpolation=way))[0]:
        return False
    part[:] = clean
    return True


def _letters(text: str) -> str:
    return "".join(c for c in text.casefold() if c.isalnum())


def _alike(read: str, ours: str) -> int:
    """How many letters of a line are ours, if it is one of ours. The reader gets a few of them wrong."""
    if not ours:
        return len(read)  # the image model's own words
    same = sum(m.size for m in SequenceMatcher(None, read, ours, autojunk=False).get_matching_blocks())
    return same if read and same >= 0.5 * len(read) else 0


def without(
    picture: np.ndarray, mine: list[np.ndarray], others: list[np.ndarray]
) -> tuple[np.ndarray, np.ndarray] | None:
    """The bare plate under some lines of writing, and how much of it to take at each pixel. None if there is no
    telling the letters from what they are on. ``others``: lines that stay."""
    shape = picture.shape[:2]
    gone, fill = np.zeros(shape, bool), picture.copy()
    stays = np.zeros(shape, bool)
    for q in others:
        stays |= _inside(shape, q)
    for q in sorted(mine, key=_height, reverse=True):
        if gone[_inside(shape, q, 0.65, 0.34)].mean() > 0.3:
            continue  # went with the line beside it
        found = _holes(picture, q) or _raised(picture, q)
        if found is None:
            return None
        ink, plate, contrast = found
        ink &= ~stays
        r = max(1, round(0.025 * _height(q)))
        for _ in range(2):
            ink = cv2.dilate(ink.astype(np.uint8), _disc(r)) > 0
            known = plate & ~ink
            if known.sum() < 20:
                return None
            under = carried(picture, known.astype(np.float32))
            # The soft edge of a letter still has some of its colour.
            off = cv2.GaussianBlur(np.abs(picture - under).max(axis=2), (0, 0), 0.6)
            edge = off > max(5.0, 0.08 * contrast, 3 * float(np.median(off[known])))
            ink |= edge & plate & (cv2.dilate(ink.astype(np.uint8), _disc(2 * r + 1)) > 0)
        fill[ink] = under[ink]
        gone |= ink
    return fill, cv2.GaussianBlur(gone.astype(np.float32), (0, 0), 0.8)


def _height(q: np.ndarray) -> float:
    return float(min(np.linalg.norm(q[3] - q[0]), np.linalg.norm(q[1] - q[0])))


def _disc(r: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def _inside(shape: tuple[int, int], q: np.ndarray, along: float = 1.0, across: float = 1.0) -> np.ndarray:
    """The pixels of a line of writing, or of a part of it around its middle."""
    mid = q.mean(axis=0)
    u, v = (q[1] + q[2] - q[0] - q[3]) / 4 * along, (q[2] + q[3] - q[0] - q[1]) / 4 * across
    corners = np.clip([mid - u - v, mid + u - v, mid + u + v, mid - u + v], -4000, 4000)
    out = np.zeros(shape, np.uint8)
    cv2.fillConvexPoly(out, np.rint(corners * 16).astype(np.int32), 1, shift=4)
    return out > 0


def _two_colours(pixels: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """What some pixels fall into when they are parted where they differ most."""
    apart = pixels - pixels.mean(axis=0)
    _, _, axis = cv2.SVDecomp(apart.T @ apart / len(apart))
    s = apart @ axis[0]
    low, high = np.percentile(s, [1, 99])
    if high - low < 6:
        return None
    level = np.clip((s - low) / (high - low) * 255, 0, 255).astype(np.uint8)
    cut, _ = cv2.threshold(level.reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    upper = level > cut
    if upper.all() or not upper.any():
        return None
    return np.median(pixels[~upper], axis=0), np.median(pixels[upper], axis=0)


Found = tuple[np.ndarray, np.ndarray, float]  # the letters, the bare plate around them, how far they are apart


def _holes(picture: np.ndarray, q: np.ndarray) -> Found | None:
    """Letters in another colour than their plate: whatever the plate goes round."""
    shape = picture.shape[:2]
    core = _inside(shape, q, 0.65, 0.34)
    rim = _inside(shape, q, 0.80, 0.75) & ~_inside(shape, q, 0.70, 0.60)
    if core.sum() < 12 or (two := _two_colours(picture[core])) is None:
        return None
    contrast = float(np.abs(two[0] - two[1]).max())
    if contrast < 12:
        return None
    best, known = None, 0.0
    for near, other in (two, two[::-1]):
        like = (np.abs(picture - near).max(axis=2) < max(8.0, 0.38 * contrast)).astype(np.uint8)
        n, piece = cv2.connectedComponents(like, connectivity=4)
        parts = np.bincount(piece[core], minlength=n)
        parts[0] = 0
        known += parts.sum() / core.sum()
        # The plate is one piece that goes round the letters. The letters are many.
        k = int(parts.argmax())
        score = parts[k] / max(1, parts.sum()) + float((piece[rim] == k).mean())
        if best is None or score > best[0]:
            best = score, piece == k, near, other
    score, plate, near, other = best
    if score < 0.85 or known < 0.5:
        return None
    outline, _ = cv2.findContours(plate.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    full = np.zeros(shape, np.uint8)
    cv2.drawContours(full, outline, -1, 1, cv2.FILLED)
    n, piece = cv2.connectedComponents(((full > 0) & ~plate).astype(np.uint8), connectivity=8)
    row = np.zeros(n, bool)  # with what else is written beside the line on the same plate
    row[np.unique(piece[_inside(shape, q, 20.0, 1.0)])] = True
    row[0] = False
    # A letter that touches the border, or something in front of the sign, is no hole.
    hull = np.zeros(shape, np.uint8)
    points = np.argwhere(plate & _inside(shape, q, 1.05, 1.05))[:, ::-1]
    if len(points) > 3:
        cv2.fillConvexPoly(hull, cv2.convexHull(points.astype(np.int32)), 1)
    like_ink = np.abs(picture - other).max(axis=2) < np.abs(picture - near).max(axis=2)
    return row[piece] | (like_ink & _inside(shape, q, 0.97, 0.62) & (hull > 0)), plate, contrast


def _raised(picture: np.ndarray, q: np.ndarray) -> Found | None:
    """Letters in the plate's own colour. Only the light on their edges shows them."""
    zone = _inside(picture.shape[:2], q, 0.80, 0.62)
    if zone.sum() < 20:
        return None
    size = int(min(99, max(3, 0.5 * _height(q)))) | 1
    level = cv2.medianBlur(np.clip(picture, 0, 255).astype(np.uint8), size).astype(np.float32)
    off = cv2.GaussianBlur(np.abs(picture - level).max(axis=2), (0, 0), 0.8)
    contrast = float(np.percentile(off[zone], 95))
    ink = zone & (off > max(6.0, 0.25 * contrast))
    return ink, zone & ~ink, contrast
