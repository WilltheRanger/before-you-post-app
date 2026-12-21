"""Looks at a photo the way an attacker does: once as a whole, then closer at each part of it.

An image model spends the same small number of tokens on every picture, however sharp it is (Gemini:
1,120 by default, https://ai.google.dev/gemini-api/docs/media-resolution). On a 2,048 px photo that is
one for every 53 x 53 pixels, so the street sign across the road shares a token with the tree behind
it, and a check that looks once can pass a photo with a sign anyone can read by zooming in. So the
parts are sent as close-ups of their own, and what can be read there joins the list.

Every look has to answer. A close-up that failed may be the one with the sign in it, so the result is
then "couldn't look", never "nothing there"; what the other looks found is still worth fixing.

All of them can also go in one request (``together``). That costs about half, because the questions and the
model's thinking are paid for once, but a model may read less off five pictures than off one at a time.
"""

from __future__ import annotations

import asyncio

import numpy as np

from ..fix.regions import area, overlap
from ..images import Box
from ..names import close, words
from .base import HARD_TEXT_CLUES, WARNING_ONLY, ClueFinding, Status
from .spotter import SCENERY, Spotted, Spotter

# Each close-up shares this much of its side with the next, so a sign on the seam is whole in one of them.
SHARED = 0.2
# In a photo smaller than this, one look already has a token for every 30 x 30 pixels.
MIN_PIXELS = 1_000_000
# Clues without letters that a closer look can still find.
_NO_LETTERS = {"qr_code", "boarding_pass", "reflection"}


def parts(n: int) -> list[Box]:
    """The photo as n x n overlapping parts."""
    side = 1 / (n - (n - 1) * SHARED)
    starts = [i * side * (1 - SHARED) for i in range(n)]
    return [Box(x, y, x + side, y + side) for y in starts for x in starts]


def _letters(c: ClueFinding) -> str:
    return "".join(words(c.text or ""))


def same_sign(a: ClueFinding, b: ClueFinding) -> bool:
    """Whether two looks saw one sign. Two names on one corner post stay two."""
    x, y = _letters(a), _letters(b)
    if a.box is None or b.box is None:
        return bool(x) and x == y
    if overlap(a.box, b.box) < 0.5:
        return False
    if x and y:
        return x in y or y in x or close(x, y)
    # One look couldn't read it. A sign in front of a hedge is not the hedge.
    blank = b if x else a
    if blank.kind in SCENERY | WARNING_ONLY | {"other"}:
        return a.kind == b.kind
    return a.kind == b.kind or 2 * min(area(a.box), area(b.box)) >= max(area(a.box), area(b.box))


def _joined(far: ClueFinding, near: ClueFinding) -> ClueFinding:
    """One sign from two looks: whichever read more of it, and the box that holds all of it."""
    best, rest = (far, near) if len(_letters(far)) > len(_letters(near)) else (near, far)
    kind = rest.kind if rest.text and rest.kind in HARD_TEXT_CLUES and best.kind not in HARD_TEXT_CLUES else best.kind
    boxes = [c.box for c in (best, rest) if c.box is not None]
    return ClueFinding(kind, best.text or rest.text, max(boxes, key=area) if boxes else None)


class ZoomSpotter:
    """``whole`` looks at the photo, ``near`` at n x n close-ups of it, all at the same time.
    ``together``: ``whole`` gets all the pictures in one request instead."""

    def __init__(self, whole: Spotter, near: Spotter, n: int = 2, together: bool = False) -> None:
        self.name = whole.name
        self.whole, self.near, self.n, self.together = whole, near, n, together

    async def spot(self, rgb: np.ndarray) -> Spotted:
        h, w = rgb.shape[:2]
        if self.n < 2 or h * w < MIN_PIXELS:
            return await self.whole.spot(rgb)
        crops = [p.to_pixels(w, h) for p in parts(self.n)]
        near = [np.ascontiguousarray(rgb[y0:y1, x0:x1]) for x0, y0, x1, y1 in crops]
        if self.together:
            all_looks = await self.whole.spot_together([rgb, *near])
            first, *closer = all_looks.each
            cost = all_looks.cost_usd
        else:
            first, *closer = await asyncio.gather(self.whole.spot(rgb), *map(self.near.spot, near))
            cost = sum(look.cost_usd for look in (first, *closer))
        clues = list(first.clues)
        for (x0, y0, x1, y1), look in zip(crops, closer):
            for c in look.clues:
                # A close-up holds only pieces of the trees and hills, which the first look lists whole.
                if c.text is None and c.kind not in _NO_LETTERS:
                    continue
                if c.box is not None:
                    b, dx, dy = c.box, x1 - x0, y1 - y0
                    c = ClueFinding(
                        c.kind,
                        c.text,
                        Box((x0 + b.x0 * dx) / w, (y0 + b.y0 * dy) / h, (x0 + b.x1 * dx) / w, (y0 + b.y1 * dy) / h),
                    )
                same = next((i for i, seen in enumerate(clues) if same_sign(seen, c)), None)
                if same is None:
                    clues.append(c)
                else:
                    clues[same] = _joined(clues[same], c)
        failed = next((look for look in (first, *closer) if look.status is not Status.OK), None)
        return Spotted(
            failed.status if failed else Status.OK,
            clues=clues,
            cost_usd=cost,
            detail=failed.detail if failed else "",
        )
