"""The photo being fixed, kept as layers: the original, then scene edits, then the signs on top.

The image model edits several crops at once, and the crops often overlap: a street sign stands in
front of the trees being repainted. Pasting whole crops over each other let the last one undo the
others (found Dec 21: a sign's crop put the original palms back around it). So every crop is
blended in only where it was meant to change, scenery first and signs on top.

One stack gives two pictures. ``photo()`` is what the user gets back, its signs lettered with
stand-ins we made up. ``twin()`` is what the check sees: the same picture with those signs plain.
The two can only differ inside the lettered boxes. Nobody ever looks at the twin, so its plain signs are
painted here, in the sign's own colour, instead of bought from the image model.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageFilter

from ..images import Box


PAD = 0.06  # an edit also covers this much around its box, as a share of the longer side


def _margin(long_edge: int, pad: float = PAD) -> int:
    return max(3, round(pad * long_edge))


def _feather(long_edge: int) -> int:
    """Bigger parts fade in over a wider margin, so a repainted sky or hillside has no hard edge."""
    return int(min(40, max(6, 0.04 * long_edge)))


def edit_mask(h: int, w: int, box: Box, pad: float = PAD, feather_px: int = 6) -> np.ndarray:
    """0..1 weights: the box plus a small margin, with a soft edge so no seam shows."""
    x0, y0, x1, y1 = box.to_pixels(w, h)
    m = _margin(max(x1 - x0, y1 - y0), pad)
    hard = Image.new("L", (w, h), 0)
    hard.paste(255, (max(0, x0 - m), max(0, y0 - m), min(w, x1 + m), min(h, y1 + m)))
    soft = hard.filter(ImageFilter.GaussianBlur(feather_px)) if feather_px else hard
    # The box itself is always fully edited; only the margin fades.
    core = np.zeros((h, w), np.float32)
    core[y0:y1, x0:x1] = 255.0
    return np.maximum(np.asarray(soft, np.float32), core) / 255.0


def _grain(lum: np.ndarray, where: np.ndarray) -> float:
    """Noise level, robust to edges: the spread of fine detail by its median, not its mean."""
    if where.sum() < 16:
        return 0.0
    blur = np.asarray(Image.fromarray(np.clip(lum, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2)), np.float32)
    return float(1.4826 * np.median(np.abs(lum - blur)[where]))


def match_look(base: np.ndarray, edited: np.ndarray, box: Box, seed: int = 0) -> np.ndarray:
    """Nudge the edited box towards the photo's own look before it is pasted back.

    The image model tends to hand back a slightly different exposure and a smoother, cleaner
    texture than a phone photo, which shows as a darker or "painted" patch. So: shift the box's
    colour by however much the model shifted the untouched ring around it, and add back grain
    where the model's version is smoother than the photo around it. Works on a window around
    the box, so big photos stay quick.
    """
    h, w = base.shape[:2]
    x0, y0, x1, y1 = box.to_pixels(w, h)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return edited
    m = round(0.3 * max(x1 - x0, y1 - y0)) + 8
    wx0, wy0, wx1, wy1 = max(0, x0 - m), max(0, y0 - m), min(w, x1 + m), min(h, y1 + m)
    ww, wh = wx1 - wx0, wy1 - wy0
    local = Box((box.x0 * w - wx0) / ww, (box.y0 * h - wy0) / wh, (box.x1 * w - wx0) / ww, (box.y1 * h - wy0) / wh)
    b_win = base[wy0:wy1, wx0:wx1]
    e_win = edited[wy0:wy1, wx0:wx1].astype(np.float32)
    near = edit_mask(wh, ww, local, pad=0.06, feather_px=0) > 0
    ring = (edit_mask(wh, ww, local, pad=0.25, feather_px=0) > 0) & ~near
    if ring.sum() < 32:
        return edited
    region = edit_mask(wh, ww, local)[..., None]
    shift = np.clip(b_win[ring].astype(np.float32).mean(0) - e_win[ring].mean(0), -25, 25)
    e_win = e_win + shift * region
    lx0, ly0, lx1, ly1 = x0 - wx0, y0 - wy0, x1 - wx0, y1 - wy0
    core = np.zeros((wh, ww), bool)
    core[ly0:ly1, lx0:lx1] = True
    # The photo's own grain in this spot (box and ring, before the edit) against the edit's.
    want = _grain(b_win.astype(np.float32).mean(axis=2), ring | core)
    have = _grain(np.clip(e_win, 0, 255).mean(axis=2), core)
    if want > have * 1.5:  # only where the edit is clearly smoother than the photo
        sigma = min(float(np.sqrt(want**2 - have**2)), 4.0)
        grain = np.random.default_rng(seed).normal(0.0, sigma, (wh, ww)).astype(np.float32)
        e_win = e_win + (grain * region[..., 0])[..., None]
    out = edited.copy()
    out[wy0:wy1, wx0:wx1] = np.clip(np.rint(e_win), 0, 255).astype(np.uint8)
    return out


def _union_groups(boxes: list[Box], gap: float = 0.02) -> list[Box]:
    groups: list[Box] = []
    for b in boxes:
        cur = b
        merged = True
        while merged:
            merged = False
            for g in groups:
                if cur.x0 - gap < g.x1 and g.x0 - gap < cur.x1 and cur.y0 - gap < g.y1 and g.y0 - gap < cur.y1:
                    groups.remove(g)
                    cur = Box(min(cur.x0, g.x0), min(cur.y0, g.y0), max(cur.x1, g.x1), max(cur.y1, g.y1))
                    merged = True
                    break
        groups.append(cur)
    return groups


def _matched(base: np.ndarray, edited: np.ndarray, boxes: list[Box]) -> np.ndarray:
    # Boxes that touch are matched as one, so neighbouring parts of one edit get one colour
    # shift instead of a patchwork of slightly different ones.
    for i, b in enumerate(_union_groups(boxes)):
        edited = match_look(base, edited, b, seed=i)
    return edited


def _blend(onto: np.ndarray, pixels: np.ndarray, boxes: list[Box], keep: Iterable[Box] = ()) -> np.ndarray:
    """``pixels`` inside the boxes, softened at the edges; ``onto`` everywhere else and in ``keep``."""
    h, w = onto.shape[:2]
    weight = np.zeros((h, w), np.float32)
    for b in boxes:
        x0, y0, x1, y1 = b.to_pixels(w, h)
        weight = np.maximum(weight, edit_mask(h, w, b, feather_px=_feather(max(x1 - x0, y1 - y0))))
    for b in keep:
        x0, y0, x1, y1 = b.to_pixels(w, h)
        weight[y0:y1, x0:x1] = 0.0
    out = onto.astype(np.float32) * (1 - weight[..., None]) + pixels.astype(np.float32) * weight[..., None]
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def composite(base: np.ndarray, edited: np.ndarray, boxes: list[Box], match: bool = True) -> np.ndarray:
    """Take the edited pixels inside the planned boxes only, matched to the photo's look."""
    if not boxes:
        return base
    return _blend(base, _matched(base, edited, boxes) if match else edited, boxes)


def misaligned(base: np.ndarray, edited: np.ndarray, boxes: list[Box], max_mean_diff: float) -> bool:
    """True if the model changed the photo outside the boxes (moved, cropped, recoloured)."""
    if edited.shape != base.shape or edited.dtype != np.uint8 or base.dtype != np.uint8:
        return True  # a different size or an unreadable image is never pasted back
    h, w = base.shape[:2]
    outside = np.ones((h, w), bool)
    for b in boxes:
        outside &= edit_mask(h, w, b, pad=0.25, feather_px=0) == 0
    if outside.sum() < 0.05 * h * w:
        return False  # almost all of it was meant to change
    small = slice(None, None, 4)
    diff = np.abs(base[small, small].astype(np.int16) - edited[small, small].astype(np.int16)).mean(axis=2)
    return float(diff[outside[small, small]].mean()) > max_mean_diff


def changed(before: np.ndarray, after: np.ndarray, box: Box) -> float:
    """Mean per-pixel change inside ``box``."""
    h, w = before.shape[:2]
    x0, y0, x1, y1 = box.to_pixels(w, h)
    a = before[y0:y1:2, x0:x1:2].astype(np.int16)
    b = after[y0:y1:2, x0:x1:2].astype(np.int16)
    return float(np.abs(a - b).mean()) if a.size else 0.0


def within(b: Box, crop: Box) -> Box:
    """``b`` in the crop's own 0..1 coordinates."""
    cw, ch = crop.x1 - crop.x0, crop.y1 - crop.y0
    return Box((b.x0 - crop.x0) / cw, (b.y0 - crop.y0) / ch, (b.x1 - crop.x0) / cw, (b.y1 - crop.y0) / ch).clamp()


@dataclass(frozen=True)
class Patch:
    """One edited crop, its colours already matched to the photo."""

    at: tuple[int, int, int, int]  # where it sits, in photo pixels
    boxes: tuple[Box, ...]  # what was meant to change, in the photo's 0..1 coordinates
    pixels: np.ndarray

    @classmethod
    def of(cls, at: tuple[int, int, int, int], boxes: list[Box], sent: np.ndarray, back: np.ndarray, size) -> Patch:
        crop = _crop_box(at, size)
        return cls(at, tuple(boxes), _matched(sent, back, [within(b, crop) for b in boxes]))

    @classmethod
    def flat(cls, photo: np.ndarray, box: Box, sign: Box | None = None) -> Patch:
        """The box in its sign's own colour and nothing else: the sign without any writing.

        ``sign`` is where the sign itself is, if the box is larger. The patch reaches exactly as far over
        the edge of the box as one from the image model does, so whatever it doesn't cover of the real
        sign shows in both pictures, and the check sees it.
        """
        h, w = photo.shape[:2]
        x0, y0, x1, y1 = (sign or box).to_pixels(w, h)
        spot = photo[y0 : max(y1, y0 + 1), x0 : max(x1, x0 + 1)]
        x0, y0, x1, y1 = box.to_pixels(w, h)
        long_edge = max(x1 - x0, y1 - y0)
        reach = _margin(long_edge) + 3 * _feather(long_edge)
        at = (max(0, x0 - reach), max(0, y0 - reach), min(w, x1 + reach), min(h, y1 + reach))
        out = np.empty((at[3] - at[1], at[2] - at[0], 3), np.uint8)
        out[:] = np.median(spot.reshape(-1, 3), axis=0).astype(np.uint8) if spot.size else 0
        return cls(at, (box,), out)

    def only(self, *boxes: Box) -> Patch:
        return Patch(self.at, tuple(b for b in self.boxes if b in boxes), self.pixels)


def _crop_box(at: tuple[int, int, int, int], size: tuple[int, int]) -> Box:
    h, w = size
    return Box(at[0] / w, at[1] / h, at[2] / w, at[3] / h)


def lay(base: np.ndarray, patches: Iterable[Patch], apart: bool = False) -> np.ndarray:
    """``base`` with each patch on top of the ones before it, inside its own boxes only.

    ``apart``: a patch's soft edge stays out of the boxes laid before it. Two signs on one post are
    a few pixels apart, and the edge of one crop still shows the other sign as it really was.
    """
    out = base.copy()
    size = base.shape[:2]
    before: list[Patch] = []
    for p in patches:
        x0, y0, x1, y1 = p.at
        if not p.boxes or x1 <= x0 or y1 <= y0:
            continue
        crop = _crop_box(p.at, size)
        keep = [within(b, crop) for q in before if q.pixels is not p.pixels for b in q.boxes]
        if apart:
            before.append(p)
        here = out[y0:y1, x0:x1]
        boxes = [within(b, crop) for b in p.boxes]
        out[y0:y1, x0:x1] = _blend(here, p.pixels, boxes, keep)
    return out


class Layers:
    def __init__(self, base: np.ndarray) -> None:
        self.base = base
        self.scenery: list[Patch] = []  # edits shared by both pictures, in the order they were made
        self.lettered: dict[Box, Patch] = {}  # each sign with our made-up text on it
        self.plain: dict[Box, Patch] = {}  # the same signs with no writing

    def _with(self, signs: dict[Box, Patch]) -> np.ndarray:
        return lay(lay(self.base, self.scenery), signs.values(), apart=True)

    def photo(self, signs: dict[Box, Patch] | None = None) -> np.ndarray:
        """What the user gets back. ``signs`` tries out new lettering without keeping it."""
        return self._with({**self.lettered, **(signs or {})})

    def twin(self) -> np.ndarray:
        """What the check sees: our own made-up signs are plain, so it never reads our text."""
        return self._with(self.plain)
