"""The photo being fixed, kept as layers: the original, then scene edits, then the signs on top.

The image model edits several crops at once, and the crops often overlap: a street sign stands in
front of the trees being repainted. Pasting whole crops over each other let the last one undo the
others (found Dec 21: a sign's crop put the original palms back around it). So every crop is
blended in only where it was meant to change, scenery first and signs on top. Of the scenery, only what
the model really changed is taken (``seams.py``), so the rest stays the photo's own.

Every crop also starts from the same picture, so none of them shows what the others did. What was on something
larger may have gone with it, and around the rest there is something new. A crop on top would put the old wall
back: the numerals of a clock hung in the sky where its tower had been, and half a name stood on a clean front
(found Dec 23). So a patch gives way to the larger ones of its round (``beside``), or isn't laid at all (``gone``).

Some letters of an old name outlast their edit. ``clear`` can take those off (``traces.py``, off by default).

One stack gives two pictures. ``photo()`` is what the user gets back, its signs lettered with
stand-ins we made up. ``twin()`` is what the check sees: the same picture with those signs plain.
The two can only differ inside the lettered boxes. Nobody ever looks at the twin, so its plain signs are
not bought from the image model: our own code takes our text off again (``bare.py``), or, where it can't,
covers the sign in its own colour.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Container, Iterable, Mapping
from dataclasses import dataclass, field, replace

import cv2
import numpy as np
from PIL import Image, ImageFilter

from ..images import Box
from .seams import Compared, likeness, weights
from .traces import Old, wipe

PAD = 0.06  # an edit also covers this much around its box, as a share of the longer side
# What a small edit was for is gone if a larger one changed at least this much of the same pixels, and what was there
# before looks no more like what is there now than this (see ``seams.likeness``).
GONE, LIKE = 0.6, 0.4
NOISE = 5  # percent of a sign: the image model's own noise changes less than this, other letters 40 to 75


def _margin(long_edge: int, pad: float = PAD) -> int:
    return max(3, round(pad * long_edge))


def _feather(long_edge: int) -> int:
    """Bigger parts fade in over a wider margin, so a repainted sky or hillside has no hard edge."""
    return int(min(40, max(6, 0.04 * long_edge)))


def edit_mask(h: int, w: int, box: Box, pad: float = PAD, feather_px: int = 6) -> np.ndarray:
    """0..1 weights: the box plus a small margin, with a soft edge so no seam shows."""
    return _soft_box(h, w, box.to_pixels(w, h), pad, feather_px)


def _soft_box(h: int, w: int, at: tuple[int, int, int, int], pad: float, feather_px: int) -> np.ndarray:
    x0, y0, x1, y1 = at
    m = _margin(max(x1 - x0, y1 - y0), pad)
    hard = Image.new("L", (w, h), 0)
    hard.paste(255, (max(0, x0 - m), max(0, y0 - m), min(w, x1 + m), min(h, y1 + m)))
    soft = hard.filter(ImageFilter.GaussianBlur(feather_px)) if feather_px else hard
    # The box itself is always fully edited; only the margin fades.
    core = np.zeros((h, w), np.float32)
    core[max(0, y0) : y1, max(0, x0) : x1] = 255.0
    return np.maximum(np.asarray(soft, np.float32), core) / 255.0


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


def within(b: Box, crop: Box) -> Box:
    """``b`` in the crop's own 0..1 coordinates."""
    cw, ch = crop.x1 - crop.x0, crop.y1 - crop.y0
    return Box((b.x0 - crop.x0) / cw, (b.y0 - crop.y0) / ch, (b.x1 - crop.x0) / cw, (b.y1 - crop.y0) / ch).clamp()


@dataclass(frozen=True)
class Patch:
    """One edited crop, in the photo's own look."""

    at: tuple[int, int, int, int]  # where it sits, in photo pixels
    boxes: tuple[Box, ...]  # what was meant to change, in the photo's 0..1 coordinates
    pixels: np.ndarray
    masks: Mapping[Box, np.ndarray] = field(default_factory=dict)  # what to take, if not the box (see seams.py)
    reach: Mapping[Box, float] = field(default_factory=dict)  # how far across each box a change goes, in percent
    share: Mapping[Box, float] = field(default_factory=dict)  # how much of each box is different, in percent
    changed: Mapping[Box, np.ndarray] = field(default_factory=dict)  # what changed for each box, also on a sign
    room: Mapping[Box, np.ndarray] = field(default_factory=dict)  # what is left of it beside other patches, 0 to 1

    @classmethod
    def of(
        cls,
        at: tuple[int, int, int, int],
        boxes: list[Box],
        sent: np.ndarray,
        back: np.ndarray,
        size: tuple[int, int],
        scenery: Iterable[Box] = (),
        taken_off: Iterable[Box] = (),
    ) -> Patch:
        """``scenery``: the boxes where only what changed is pasted, however far it goes. Every other box holds
        writing. That is pasted as a whole, so that not even the ghost of a real letter can stay. ``taken_off``:
        boxes with writing that is gone, and with it, past the edge of the box, the post it stood on."""
        crop = _crop_box(at, size)
        both = Compared(sent, back)
        here = {b: within(b, crop) for b in boxes}
        whole, loose = set(taken_off), set(scenery)
        follow = [b for b in boxes if b in whole | loose]
        found = both.masks(list(here.values()))  # all of them: what changed on a lettered sign is that sign's
        changed = {b: found[here[b]] for b in boxes}
        masks = {b: changed[b] for b in follow}
        for b in whole & masks.keys():
            x0, y0, x1, y1 = here[b].to_pixels(both.w, both.h)
            box = _soft_box(both.h, both.w, (x0, y0, x1, y1), PAD, _feather(max(x1 - x0, y1 - y0)))
            masks[b] = np.maximum(masks[b], np.rint(255 * box).astype(np.uint8))
        reach = {b: both.reach(x) for b, x in here.items()}
        # New letters on a sign in front of it don't make a sign another one.
        signs = [b for b in boxes if b not in loose]
        share = {b: both.share(x, [here[o] for o in signs if o != b and b in signs]) for b, x in here.items()}
        return cls(at, tuple(boxes), both.picture(), masks, reach, share, changed)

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
        at = _window(box.to_pixels(w, h), h, w)
        out = np.empty((at[3] - at[1], at[2] - at[0], 3), np.uint8)
        out[:] = np.median(spot.reshape(-1, 3), axis=0).astype(np.uint8) if spot.size else 0
        return cls(at, (box,), out)

    @classmethod
    def real(cls, photo: np.ndarray, box: Box) -> Patch:
        """The box as it is in ``photo``: a sign that has to stay, on top of whatever was painted around it."""
        h, w = photo.shape[:2]
        at = x0, y0, x1, y1 = _window(box.to_pixels(w, h), h, w)
        return cls(at, (box,), photo[y0:y1, x0:x1].copy())

    def as_sent(self, box: Box) -> bool:
        """Whether the model handed this part back as it was, but for its own noise."""
        return self.share.get(box, 100.0) < NOISE

    def only(self, *boxes: Box) -> Patch:
        kept = tuple(b for b in self.boxes if b in boxes)
        return replace(self, boxes=kept)

    def spot(self, box: Box, size: tuple[int, int]) -> Box:
        """``box`` in the patch's own 0..1 coordinates. ``size``: the photo's height and width."""
        return within(box, _crop_box(self.at, size))

    def weigh(self, box: Box, size: tuple[int, int]) -> tuple[tuple[int, int, int, int], np.ndarray]:
        """Where the patch goes for ``box`` (in its own pixels), and how much of each pixel is taken there."""
        h, w = self.pixels.shape[:2]
        if box in self.masks:
            weight = weights(self.masks[box], h, w)
            rows, cols = (np.flatnonzero(weight.any(axis=i)) for i in (1, 0))
            if not rows.size:
                return (0, 0, 0, 0), weight[:0, :0]
            at = int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1
            weight = weight[at[1] : at[3], at[0] : at[2]]
        else:
            x0, y0, x1, y1 = self.spot(box, size).to_pixels(w, h)
            at = _window((x0, y0, x1, y1), h, w)
            moved = (x0 - at[0], y0 - at[1], x1 - at[0], y1 - at[1])
            weight = _soft_box(at[3] - at[1], at[2] - at[0], moved, PAD, _feather(max(x1 - x0, y1 - y0)))
        return at, weight * self.room[box] if box in self.room else weight

    def own(self, box: Box) -> np.ndarray:
        """Which of its pixels this edit changed for a box. All of them, if nobody compared."""
        h, w = self.pixels.shape[:2]
        if box not in self.changed:
            return np.ones((h, w), bool)
        return cv2.resize(self.changed[box], (w, h), interpolation=cv2.INTER_NEAREST) > 0


def _window(at: tuple[int, int, int, int], h: int, w: int) -> tuple[int, int, int, int]:
    """A box with its margin and all of its soft edge."""
    x0, y0, x1, y1 = at
    long_edge = max(x1 - x0, y1 - y0)
    reach = _margin(long_edge) + 3 * _feather(long_edge)
    return max(0, x0 - reach), max(0, y0 - reach), min(w, x1 + reach), min(h, y1 + reach)


def _crop_box(at: tuple[int, int, int, int], size: tuple[int, int]) -> Box:
    h, w = size
    return Box(at[0] / w, at[1] / h, at[2] / w, at[3] / h)


def lay(base: np.ndarray, patches: Iterable[Patch], apart: bool = False, there: Iterable[Patch] = ()) -> np.ndarray:
    """``base`` with each patch on top of the ones before it, only where it was meant to change something.

    ``apart``: a patch's soft edge stays out of the boxes laid before it, and of those that are ``there`` already. Two
    signs on one post are a few pixels apart, and the edge of one crop still shows the other sign as it really was.
    """
    out = base.copy()
    size = h, w = base.shape[:2]
    before = list(there)
    for p in patches:
        keep = [b.to_pixels(w, h) for q in before if q.pixels is not p.pixels for b in q.boxes]
        if apart:
            before.append(p)
        for box in p.boxes:
            (x0, y0, x1, y1), weight = p.weigh(box, size)
            if x1 <= x0 or y1 <= y0:
                continue
            left, top = p.at[0] + x0, p.at[1] + y0
            for a, b, c, d in keep:
                weight[max(0, b - top) : max(0, d - top), max(0, a - left) : max(0, c - left)] = 0.0
            here = out[top : top + y1 - y0, left : left + x1 - x0]
            share = weight[..., None]
            here[:] = np.rint(here * (1 - share) + p.pixels[y0:y1, x0:x1] * share).astype(np.uint8)
    return out


def covered(photo: np.ndarray, boxes: Iterable[Box]) -> np.ndarray:
    """``photo`` with each box in plain grey, as far as a patch would reach, to ask Decisions what the rest gives away.
    Never a fix: nobody else gets to see this copy."""
    h, w = photo.shape[:2]
    out = photo.copy()
    for box in boxes:
        x0, y0, x1, y1 = _window(box.to_pixels(w, h), h, w)
        out[y0:y1, x0:x1] = 128
    return out


class Layers:
    def __init__(self, base: np.ndarray, ban: Callable[[Box], bool] = lambda box: False) -> None:
        self.base = base
        self.ban = ban  # whether a sign is a parking ban
        self.real: set[Box] = set()  # the bans that are as they came
        self.own: dict[Box, Box] = {}  # where a sign itself is, if its box was drawn larger
        self.scenery: list[Patch] = []  # edits shared by both pictures, in the order they were made
        self.lettered: dict[Box, Patch] = {}  # each sign with our made-up text on it
        self.plain: dict[Box, Patch] = {}  # the same signs with no writing
        self._laid = (0, base)  # how many of the scene edits are pasted already, and the result
        # Crop by crop, how much of each pixel this round's scene edits took. Apart from the others: those that only
        # wiped the writing off something that is still there.
        self._new: dict[tuple[int, bool], np.ndarray] = {}
        self._was = base  # what they were painted from
        self.earlier: set[Box] = set()  # the signs that didn't show their real words there any more

    def start_round(self, photo: np.ndarray) -> None:
        """What comes now was painted from ``photo``."""
        self._new, self._was = {}, photo
        self.earlier = set(self.lettered) - self.real

    def add(self, patch: Patch, wiped: bool = False) -> None:
        """One more scene edit, on top of the others."""
        self.scenery.append(patch)
        size = self.base.shape[:2]
        taken = self._new.setdefault((id(patch.pixels), wiped), np.zeros(size, np.float32))
        for box in patch.boxes:
            (x0, y0, x1, y1), weight = patch.weigh(box, size)
            here = taken[patch.at[1] + y0 : patch.at[1] + y1, patch.at[0] + x0 : patch.at[0] + x1]
            np.maximum(here, weight, out=here)

    def put(self, patches: Iterable[Patch], wiped: Container[Box] = ()) -> set[Box]:
        """Scene edits that were painted at once. The biggest come first, so a small fix inside a repainted hillside
        stays on top of it. Returns the boxes of those that aren't laid: what they were for has gone with something
        larger. ``wiped``: codes and passes. These come off whatever happens to the rest."""
        gone = set()
        for p in patches:
            code = any(b in wiped for b in p.boxes)
            if not code and self.gone(p):
                gone |= set(p.boxes)
            else:
                self.add(self.beside(p), code)
        return gone

    def clear(self, old: Collection[Old], signs: Mapping[Box, Patch]) -> dict[Box, Patch]:
        """Take off what still shows of some old lines of writing: in the scene, and around the new ``signs`` in the
        crops these came in. Returns the signs. Nothing changes where a sign of ours is on top."""
        h, w = self.base.shape[:2]
        for line in old:
            if (found := wipe(self._scene(), line, [*signs, *self.lettered])) is not None:
                x0, y0, x1, y1 = line.at
                box = Box(x0 / w, y0 / h, x1 / w, y1 / h)
                # (No other patch has to give way to this one, so it isn't one for ``add``.)
                self.scenery.append(Patch(line.at, (box,), found[0], {box: np.rint(255 * found[1]).astype(np.uint8)}))
        out = dict(signs)
        for crop in {id(p.pixels): p for p in signs.values()}.values():
            on_it = [b for b, p in signs.items() if p.pixels is crop.pixels]
            x0, y0, x1, y1 = crop.at
            whole = self._scene().copy()
            whole[y0:y1, x0:x1] = crop.pixels
            cleared = False
            for line in old:
                a, b, c, d = line.at
                if a < x1 and x0 < c and b < y1 and y0 < d and (found := wipe(whole, line, on_it, new=True)) is not None:
                    share, here, cleared = found[1][..., None], whole[b:d, a:c], True
                    here[:] = np.rint(here * (1 - share) + found[0] * share).astype(np.uint8)
            if cleared:
                pixels = whole[y0:y1, x0:x1].copy()
                out |= {b: replace(out[b], pixels=pixels) for b in on_it}
        return out

    def _over(self, p: Patch, wiped: bool = True) -> np.ndarray | None:
        """How much of each pixel in a patch's place the other crops of this round took so far. None: nothing.
        ``wiped``: also where only some writing came off."""
        x0, y0, x1, y1 = p.at
        others = [
            taken[y0:y1, x0:x1]
            for (crop, only_wiped), taken in self._new.items()
            if crop != id(p.pixels) and (wiped or not only_wiped)
        ]
        return np.maximum.reduce(others) if others else None

    def gone(self, p: Patch) -> bool:
        """Whether what a patch was for has gone with something larger: what it changed has changed there as well,
        and nothing looks like it did. (Words the model wrote anew are for a reader to find.)"""
        if (over := self._over(p, wiped=False)) is None:
            return False
        size = self.base.shape[:2]
        for box in p.boxes:
            x0, y0, x1, y1 = p.spot(box, size).to_pixels(*p.pixels.shape[1::-1])
            own, there = p.own(box)[y0:y1, x0:x1], over[y0:y1, x0:x1] > 0.5
            if not own.size or own.mean() < 0.02:  # it hardly did a thing, so the whole box says it
                own = np.ones(own.shape, bool)
            if not there.any() or there[own].mean() < GONE:
                return False
            here = slice(p.at[1] + y0, p.at[1] + y1), slice(p.at[0] + x0, p.at[0] + x1)
            if likeness(self._was[here], self._scene()[here], own) >= LIKE:
                return False
        return True

    def all_gone(self, signs: Mapping[Box, Patch]) -> list[Box]:
        return [b for b, p in signs.items() if self.gone(p)]

    def beside(self, p: Patch, sign: Box | None = None) -> Patch:
        """A patch from a picture without this round's scenery. Past the edge of its box it still shows what was there
        before, so there it gives way to the new. ``sign``: the sign itself, if its box was drawn larger. The rest of
        the box gives way as well then, unless the edit changed something there."""
        if (over := self._over(p)) is None:
            return p
        size = self.base.shape[:2]
        room = dict(p.room)
        for box in p.boxes:
            (left, top, right, bottom), _ = p.weigh(box, size)
            taken = over[top:bottom, left:right]
            if not (taken > 0.5).any():
                continue
            h, w = p.pixels.shape[:2]
            x0, y0, x1, y1 = p.spot(box, size).to_pixels(w, h)
            if sign is not None and box in p.changed:
                a, b, c, d = p.spot(sign, size).to_pixels(w, h)
                ys, xs = np.nonzero(p.own(box)[y0:y1, x0:x1])
                if ys.size:
                    a, b = min(a, x0 + int(xs.min())), min(b, y0 + int(ys.min()))
                    c, d = max(c, x0 + int(xs.max()) + 1), max(d, y0 + int(ys.max()) + 1)
                x0, y0, x1, y1 = max(a, x0), max(b, y0), min(c, x1), min(d, y1)
            kept = np.zeros(taken.shape, np.float32)
            kept[max(0, y0 - top) : max(0, y1 - top), max(0, x0 - left) : max(0, x1 - left)] = 1.0
            here = 1 - cv2.GaussianBlur(taken * (1 - kept), (0, 0), 1.5)  # no hard line where the two meet
            room[box] = np.maximum(here, kept) * room.get(box, 1.0)
        return replace(p, room=room)

    def make_way(self, fresh: Mapping[Box, Patch], sign: Mapping[Box, Box]) -> dict[Box, Patch]:
        """All signs next to this round's scenery: those of earlier rounds, and the ``fresh`` ones, which are put on.
        ``sign``: see ``beside``."""
        for signs in (self.lettered, self.plain):
            signs.update({b: self.beside(p, sign.get(b)) for b, p in signs.items()})
        fresh = {b: self.beside(p, sign.get(b)) for b, p in fresh.items()}
        self.lettered.update(fresh)
        return fresh

    def put_back(self, box: Box) -> None:
        """A parking ban that has to stay, as it came."""
        self.real.add(box)
        self.lettered[box] = self.plain[box] = self.beside(Patch.real(self.base, box))

    def _scene(self) -> np.ndarray:
        """The photo without any of our signs. It isn't a copy."""
        done, scene = self._laid
        if len(self.scenery) > done:
            scene = lay(scene, self.scenery[done:])
            self._laid = (len(self.scenery), scene)
        return scene

    def _with(self, signs: dict[Box, Patch]) -> np.ndarray:
        """Parking bans go on last and stay off the others, because the picture that one is from can still show what a
        sign beside it said. The real one stays off the signs themselves. Around them it is on top: there, their picture
        can have a ban that came out wrong."""
        bans = {b: p for b, p in signs.items() if b in self.real or self.ban(b)}
        others = {b: p for b, p in signs.items() if b not in bans}
        photo = lay(self._scene(), others.values(), apart=True)
        itself = [replace(p, boxes=(self.own.get(b, b),)) for b, p in others.items()]
        done: list[Patch] = []
        for b, ban in bans.items():
            photo = lay(photo, [ban], there=[*(itself if b in self.real else others.values()), *done])
            done.append(ban)
        return photo

    def photo(self, signs: dict[Box, Patch] | None = None, without: Container[Box] = ()) -> np.ndarray:
        """What the user gets back. ``signs`` tries out new lettering without keeping it, and ``without`` some signs."""
        every = {**self.lettered, **(signs or {})}
        return self._with({b: p for b, p in every.items() if b not in without})

    def twin(self) -> np.ndarray:
        """What the check sees: our own made-up signs are plain, so it never reads our text."""
        return self._with(self.plain)
