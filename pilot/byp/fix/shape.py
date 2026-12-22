"""Crops in a shape the image model can give back.

Nano Banana makes pictures in fourteen shapes only. Sent a crop of any other shape it has to stretch or
reframe it, and then nothing in the edit lines up with the photo any more. So a crop takes in a little more
of the photo, until it has one of those shapes. Where the photo ends, it goes on mirrored, and that part is
cut off again before anything is pasted.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..images import Box

# Width by height, as the API names them. It turns every other name down (asked on Dec 21).
SHAPES = {
    "1:1": 1 / 1,
    "5:4": 5 / 4,
    "4:5": 4 / 5,
    "4:3": 4 / 3,
    "3:4": 3 / 4,
    "3:2": 3 / 2,
    "2:3": 2 / 3,
    "16:9": 16 / 9,
    "9:16": 9 / 16,
    "21:9": 21 / 9,
    "4:1": 4 / 1,
    "1:4": 1 / 4,
    "8:1": 8 / 1,
    "1:8": 1 / 8,
}


def shape_of(width: int, height: int) -> str:
    """The name of a picture's shape, or "" if it has none."""
    return next((name for name, r in SHAPES.items() if abs(width / (height * r) - 1) < 0.01), "")


@dataclass(frozen=True)
class Frame:
    """A crop, in photo pixels. It can reach past the edge of the photo."""

    x0: int
    y0: int
    x1: int
    y1: int
    width: int  # the photo's
    height: int

    @classmethod
    def around(cls, at: tuple[int, int, int, int], width: int, height: int) -> Frame:
        """The smallest crop with a shape of its own that holds ``at``: inside the photo if there is one."""
        x0, y0, x1, y1 = at

        def grown(ratio: float) -> tuple[int, int]:
            tall = max(y1 - y0, round((x1 - x0) / ratio))
            return max(x1 - x0, round(tall * ratio)), tall

        w, h = min(map(grown, SHAPES.values()), key=lambda s: (s[0] > width or s[1] > height, s[0] * s[1]))

        def start(lo: int, hi: int, size: int, limit: int) -> int:
            return min(max((lo + hi - size) // 2, 0), limit - size) if size <= limit else (limit - size) // 2

        left, top = start(x0, x1, w, width), start(y0, y1, h, height)
        return cls(left, top, left + w, top + h, width, height)

    @property
    def box(self) -> Box:
        return Box(self.x0 / self.width, self.y0 / self.height, self.x1 / self.width, self.y1 / self.height)

    @property
    def inside(self) -> tuple[int, int, int, int]:
        """The part of it that is in the photo."""
        return max(0, self.x0), max(0, self.y0), min(self.width, self.x1), min(self.height, self.y1)

    def cut(self, photo: np.ndarray) -> np.ndarray:
        x0, y0, x1, y1 = self.inside
        margins = ((y0 - self.y0, self.y1 - y1), (x0 - self.x0, self.x1 - x1), (0, 0))
        crop = photo[y0:y1, x0:x1]
        return np.ascontiguousarray(np.pad(crop, margins, mode="symmetric") if np.any(margins) else crop)

    def trim(self, picture: np.ndarray) -> np.ndarray:
        """A picture of this crop without what was mirrored: the size of ``inside``."""
        x0, y0, x1, y1 = self.inside
        return picture[y0 - self.y0 : y1 - self.y0, x0 - self.x0 : x1 - self.x0]
