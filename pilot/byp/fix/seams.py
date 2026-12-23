"""What the image model really changed in a crop, and its picture in the photo's own look.

Nano Banana hands back the whole crop. Nine tenths of it show the same thing as before, only a little softer
and in slightly different colours. Pasting whole boxes threw away the photo's own detail there, and it cut
through everything that reached past the edge of its box: treetops were left floating in the sky (seen on
Dec 22). So we look for what is different, paste just that, and follow it for as far as it goes.
"""

from __future__ import annotations

from collections.abc import Iterable

import cv2
import numpy as np

from ..images import Box

LONG = 640  # the two pictures are compared at this size: the model draws finer detail anew every time
FOLLOW = 0.10  # one change is followed past its box, unless that part is larger than this share of the crop
SPECK = 0.06  # of the box: in a tree, changes smaller than this are no change
GAP = 15  # pixels: a cable or a lamp post in front of a tree doesn't end what happens to the tree


def _spread(x: np.ndarray, sigma: float) -> np.ndarray:
    """A wide blur, made on a small copy: just as smooth, and many times as fast."""
    h, w = x.shape[:2]
    k = max(1, int(sigma / 3))
    small = cv2.resize(x, (max(1, w // k), max(1, h // k)), interpolation=cv2.INTER_AREA)
    return cv2.resize(cv2.GaussianBlur(small, (0, 0), sigma / k), (w, h), interpolation=cv2.INTER_LINEAR)


def carried(values: np.ndarray, known: np.ndarray) -> np.ndarray:
    """``values`` where they are known, and carried on smoothly from there to everywhere else."""
    size = float(np.sqrt(known.size))
    out, have = np.zeros_like(values), np.zeros(known.shape, np.float32)
    for sigma in (size / 60, size / 20, size / 6):
        n = _spread(known, sigma)
        w = np.clip(n / 0.15, 0, 1) * (1 - have)  # what the closer pixels leave open
        out += _spread(values * known[..., None], sigma) / np.maximum(n, 1e-6)[..., None] * w[..., None]
        have += w
    return out / np.maximum(have, 1e-3)[..., None]


def _around(part: np.ndarray) -> np.ndarray:
    """``part``, and everything within ``GAP`` of it."""
    return cv2.dilate(part.astype(np.uint8), np.ones((2 * GAP + 1, 2 * GAP + 1), np.uint8)) > 0


def _busy(x: np.ndarray) -> np.ndarray:
    """How much goes on around each pixel: about 0 in a clear sky, 10 and more in a tree."""
    across, down = (np.abs(cv2.Sobel(x, cv2.CV_32F, *way, ksize=3)) for way in ((1, 0), (0, 1)))
    return cv2.GaussianBlur(np.maximum(across, down).max(axis=2) / 8, (0, 0), 1.5)


def _grain(fine: np.ndarray, where: np.ndarray) -> float:
    """The noise in the calm parts of a picture. (Leaves and gravel are not noise.)"""
    h, w = (v // 8 * 8 for v in fine.shape)
    if not h or not w:
        return 0.0
    level = fine[:h, :w].reshape(h // 8, 8, w // 8, 8).std(axis=(1, 3))[where[4:h:8, 4:w:8]]
    return float(np.percentile(level, 20)) if level.size else 0.0


class Compared:
    """A crop, and what the model made of it. Both have the same size."""

    def __init__(self, sent: np.ndarray, back: np.ndarray) -> None:
        self._sent, self._back = sent, back
        h, w = sent.shape[:2]
        k = min(1.0, LONG / max(h, w))
        self.w, self.h = size = max(1, round(w * k)), max(1, round(h * k))
        a, b = (cv2.resize(x, size, interpolation=cv2.INTER_AREA).astype(np.float32) for x in (sent, back))
        diff = a - b
        # The model draws a tree less exactly than a clear sky, so a difference means less there. On nine paid
        # pictures, 99 of 100 pixels that nobody had asked it to change stayed below this, most below half of it.
        self._busy = np.minimum(_busy(a), _busy(b))
        usual = 5 + 1.2 * np.minimum(self._busy, 12)
        # Its colours are off by a little everywhere. Where both show the same thing we can see by how much.
        close = np.abs(diff).max(axis=2) < 40
        tint = np.median(diff[close], axis=0) if close.mean() > 0.05 else np.zeros(3, np.float32)
        for _ in range(2):
            off = cv2.GaussianBlur(np.abs(diff - tint).max(axis=2), (0, 0), 1.0)
            tint = carried(diff, (off < usual).astype(np.float32))
        self._tint = tint
        off = cv2.GaussianBlur(np.abs(diff - tint).max(axis=2), (0, 0), 0.8) / usual
        # What surely changed, and with it the fainter pixels it runs on in: a thin wire, the edge of a shadow.
        sure = (off > 1).astype(np.uint8)
        n, piece = cv2.connectedComponents((off > 0.5).astype(np.uint8), connectivity=8)
        real = np.zeros(n, bool)
        real[piece[sure > 0]] = True
        real[0] = False
        self._changed = real[piece]
        self._sure = cv2.morphologyEx(sure, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))

    def picture(self) -> np.ndarray:
        """The model's crop with the colours, the sharpness and the grain that the photo has there."""
        h, w = self._sent.shape[:2]
        spread = cv2.dilate(self._changed.astype(np.uint8), np.ones((5, 5), np.uint8))
        same = cv2.resize(spread, (w, h), interpolation=cv2.INTER_NEAREST) == 0
        new = self._back.astype(np.float32) + cv2.resize(self._tint, (w, h), interpolation=cv2.INTER_LINEAR)
        if same.mean() > 0.05:
            # Compared only where both show the same thing, so a smooth new sky isn't made rough like the
            # tree that stood there.
            old, own = (self._fine(x) for x in (self._sent, self._back))
            noise, less = _grain(old, same), _grain(own, same)
            detail = (float(x[same].var()) - g * g for x, g in ((old, noise), (own, less)))
            sharper = float(np.sqrt(np.divide(*(max(v, 0.01) for v in detail))))
            if sharper > 1.05:
                new += (min(sharper, 2.0) - 1) * own[..., None]
            if noise > max(0.5, 1.2 * less):
                grain = np.random.default_rng(0).standard_normal((h, w), np.float32)
                missing = float(np.sqrt(noise**2 - less**2)) / 0.8  # a fifth of it is too coarse for _fine
                new += (min(5.0, missing) * grain)[..., None]
        return np.clip(np.rint(new), 0, 255).astype(np.uint8)

    @staticmethod
    def _fine(x: np.ndarray) -> np.ndarray:
        grey = cv2.cvtColor(np.ascontiguousarray(x), cv2.COLOR_RGB2GRAY).astype(np.float32)
        return grey - cv2.GaussianBlur(grey, (0, 0), 0.8)

    def masks(self, boxes: list[Box]) -> dict[Box, np.ndarray]:
        """For each box, what to take of the model's picture (0 to 255, at the size it was compared at): what
        changed inside the box, and every change that goes on from there past its edge."""
        inside = np.zeros((self.h, self.w), np.uint8)
        at = {b: b.to_pixels(self.w, self.h) for b in boxes}
        for x0, y0, x1, y1 in at.values():
            inside[y0:y1, x0:x1] = 1
        n, piece, stats, _ = cv2.connectedComponentsWithStats(self._sure * (1 - inside), connectivity=8)
        large = stats[:, cv2.CC_STAT_AREA] > FOLLOW * self.w * self.h
        out: dict[Box, np.ndarray] = {}
        for b, (x0, y0, x1, y1) in at.items():
            mine = np.zeros((self.h, self.w), np.uint8)
            mine[y0:y1, x0:x1] = self._changed[y0:y1, x0:x1]
            rim = piece[max(0, y0 - 2) : y1 + 2, max(0, x0 - 2) : x1 + 2]
            joined = np.bincount(rim.ravel(), minlength=n) >= 2
            joined[0] = False
            for _ in range(3):  # and on, behind whatever thin thing hangs or stands in front
                near = _around((mine > 0) | (joined & ~large)[piece])
                joined |= (np.bincount(piece[near], minlength=n) >= GAP) & ~large
                joined[0] = False
            mine |= (joined & ~large)[piece]
            mine = self._without_specks(mine, max(x1 - x0, y1 - y0))
            # A little more, so that nothing of the old outline stays, and no holes.
            mine = cv2.morphologyEx(cv2.dilate(mine, np.ones((5, 5), np.uint8)), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
            mine *= 255
            if (cut := joined & large).any():
                # Half the crop is different. It has to end somewhere: at this box, and gradually.
                soft = np.zeros((self.h, self.w), np.uint8)
                soft[y0:y1, x0:x1] = 255
                fade = max(3.0, 0.05 * max(x1 - x0, y1 - y0))
                soft = cv2.GaussianBlur(cv2.dilate(soft, np.ones((3, 3), np.uint8), iterations=round(fade)), (0, 0), fade)
                mine = np.maximum(mine, soft * cv2.dilate(cut[piece].astype(np.uint8), np.ones((3, 3), np.uint8)))
            out[b] = mine
        return out

    def _without_specks(self, mine: np.ndarray, across: int) -> np.ndarray:
        """Without the bits of a tree that merely came back drawn a little differently. In among the old leaves
        a few new ones show. One beside a real change is part of it: the tip of a palm above the cable."""
        n, piece, stats, _ = cv2.connectedComponentsWithStats(mine, connectivity=8)
        busy = np.bincount(piece.ravel(), self._busy.ravel(), minlength=n) / np.maximum(stats[:, cv2.CC_STAT_AREA], 1)
        large = np.maximum(stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT]) >= SPECK * across
        large[0] = False
        beside = np.bincount(piece[_around(large[piece])], minlength=n) > 0
        keep = large | beside | (busy < 8)
        keep[0] = False
        return keep[piece].astype(np.uint8)

    def share(self, box: Box, beside: Iterable[Box] = ()) -> float:
        """How much of the box is different, in percent. What lies under the boxes ``beside`` it doesn't count, unless
        that is nearly all of it."""
        x0, y0, x1, y1 = box.to_pixels(self.w, self.h)
        own = np.ones((self.h, self.w), bool)
        for left, top, right, bottom in (b.to_pixels(self.w, self.h) for b in beside):
            own[top:bottom, left:right] = False
        part, own = self._changed[y0:y1, x0:x1], own[y0:y1, x0:x1]
        if not part.size:
            return 0.0
        return 100.0 * float((part[own] if own.mean() > 0.2 else part).mean())

    def reach(self, box: Box) -> float:
        """How far across the box the longest changed piece goes, in percent. A mean over the box missed a wire
        that was gone (it is only a few pixels) and took a new tint for a change."""
        x0, y0, x1, y1 = box.to_pixels(self.w, self.h)
        part = self._changed[y0:y1, x0:x1].astype(np.uint8)
        if not part.size:
            return 0.0
        _, _, stats, _ = cv2.connectedComponentsWithStats(part, connectivity=8)
        longest = stats[1:, [cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT]].max(initial=0)
        return 100.0 * float(longest) / max(part.shape)


def weights(mask: np.ndarray, height: int, width: int) -> np.ndarray:
    """One of ``Compared.masks`` at the size of its crop, from 0 to 1 and with a soft edge."""
    big = cv2.resize(mask, (width, height), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255
    soft = cv2.GaussianBlur(big, (0, 0), max(0.8, 1.2 * width / mask.shape[1]))
    return np.clip(1.5 * soft - 0.25, 0, 1)


LOOK = 96  # pixels: two small parts are compared at this size, or a tiny shift would count as another picture


def likeness(old: np.ndarray, new: np.ndarray, where: np.ndarray) -> float:
    """How much of what was in a part of the photo is still there, 0 to 1: the same lines in the same places, give or
    take a few pixels, whatever their colours are now. ``where``: the pixels that count.

    On drawn examples, words and numbers on a wall of another colour came to 0.95 or more, and what had gone with
    its wall to less than 0.3. Another sign in the place of the old one was in between."""
    h, w = old.shape[:2]
    k = min(1.0, LOOK / max(h, w))
    size = max(8, round(w * k)), max(8, round(h * k))

    def lines(x: np.ndarray) -> np.ndarray:
        grey = cv2.cvtColor(np.ascontiguousarray(x), cv2.COLOR_RGB2GRAY)
        small = cv2.resize(grey, size, interpolation=cv2.INTER_AREA).astype(np.float32)
        return small - cv2.GaussianBlur(small, (0, 0), max(size) / 8)

    weight = cv2.resize(where.astype(np.float32), size, interpolation=cv2.INTER_AREA)
    total = max(float(weight.sum()), 1e-6)

    def even(x: np.ndarray) -> np.ndarray:
        x = (x - (x * weight).sum() / total) * np.sqrt(weight)
        return x / max(float(np.sqrt((x * x).sum())), 1e-6)

    was, now = even(lines(old)), lines(new)
    reach = range(-round(0.05 * max(size)), round(0.05 * max(size)) + 1)
    return max(abs(float((was * even(np.roll(now, (dy, dx), (0, 1)))).sum())) for dy in reach for dx in reach)
