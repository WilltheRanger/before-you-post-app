"""Several signs on one sheet, so that one picture pays for all of them.

The image model charges by the picture that comes back: 1,120 tokens for one of about 1,000 x 1,000 pixels,
whether it holds one house number or four. The part of a photo cut out around a sign is rarely more than 600
pixels wide, so four of them fit on one such picture at their own size. Larger ones go on a sheet of twice the
size, which costs half as much again.

Every part gets a cell of its own with grey around it, and comes back as an edit of its own: what the model did
to one sign is judged without the others.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from PIL import Image

from ..images import Box

MAX_CELLS = 4
SMALL, LARGE = 1024, 2048  # the sides of a sheet, in pixels: Google's 1K and 2K
GREY = 128
GAP = 0.02  # grey between a part and the edge of its cell, as a share of the sheet
# A part may be shrunk by this much to fit on the small sheet. It goes back into the photo at its own size.
SHRUNK = 0.85

Rect = tuple[int, int, int, int]

SHEET_NOTE = (
    "The picture is a sheet with {n} separate photos on a plain grey background. They have nothing to do with "
    "each other. Edit each one on its own, and give back the same sheet: every photo in the same place at the "
    "same size, with the same grey between them."
)


def _cells(sizes: Sequence[tuple[int, int]]) -> list[Box]:
    """Where each part goes: two wide ones above each other, two tall ones side by side, else two by two."""
    if len(sizes) == 1:
        return [Box(0, 0, 1, 1)]
    if len(sizes) == 2:
        wide = sum(w for w, _ in sizes) >= sum(h for _, h in sizes)
        return [Box(0, 0, 1, 0.5), Box(0, 0.5, 1, 1)] if wide else [Box(0, 0, 0.5, 1), Box(0.5, 0, 1, 1)]
    return [Box(x, y, x + 0.5, y + 0.5) for y in (0, 0.5) for x in (0, 0.5)][: len(sizes)]


def _scale(size: tuple[int, int], cell: Box, side: int) -> float:
    """How much larger a part can be drawn in its cell."""
    w, h = size
    return min((cell.x1 - cell.x0 - 2 * GAP) * side / w, (cell.y1 - cell.y0 - 2 * GAP) * side / h)


def lay_out(parts: Sequence[np.ndarray]) -> tuple[np.ndarray, list[Rect]]:
    """One square sheet with all the ``parts`` on it, and where each one is."""
    if not 1 <= len(parts) <= MAX_CELLS:
        raise ValueError("a sheet holds one to four parts")
    sizes = [(p.shape[1], p.shape[0]) for p in parts]
    cells = _cells(sizes)
    side = SMALL if all(_scale(s, c, SMALL) >= SHRUNK for s, c in zip(sizes, cells)) else LARGE
    sheet = Image.new("RGB", (side, side), (GREY, GREY, GREY))
    at: list[Rect] = []
    for part, (w, h), cell in zip(parts, sizes, cells):
        k = _scale((w, h), cell, side)
        w, h = max(1, round(w * k)), max(1, round(h * k))
        x = round((cell.x0 + cell.x1) / 2 * side - w / 2)
        y = round((cell.y0 + cell.y1) / 2 * side - h / 2)
        sheet.paste(Image.fromarray(part).resize((w, h), Image.LANCZOS), (x, y))
        at.append((x, y, x + w, y + h))
    return np.asarray(sheet), at


def on_sheet(b: Box, at: Rect, side: int) -> Box:
    """A box in one part's own 0..1 coordinates, where that is on the sheet."""
    x0, y0, x1, y1 = at
    w, h = x1 - x0, y1 - y0
    return Box((x0 + b.x0 * w) / side, (y0 + b.y0 * h) / side, (x0 + b.x1 * w) / side, (y0 + b.y1 * h) / side)


def cut_out(sheet: np.ndarray, at: Rect, like: np.ndarray) -> np.ndarray:
    """One part off the sheet that came back, at the size it had in the photo."""
    x0, y0, x1, y1 = at
    h, w = like.shape[:2]
    return np.asarray(Image.fromarray(sheet[y0:y1, x0:x1]).resize((w, h), Image.LANCZOS))
