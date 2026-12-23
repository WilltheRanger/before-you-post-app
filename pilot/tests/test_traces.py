"""What an edit leaves of the old words comes off, the wall under it goes on, and nothing else changes."""

import io
from dataclasses import replace

import numpy as np
import pytest
from byp.fix import traces
from byp.fix.layers import Layers, Patch
from byp.fix.regions import Region
from byp.images import Box
from byp.providers.base import Status
from byp.providers.editor import EditResult
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .test_layers import FAR_OFF, LAT, LON, Paint, Spy, found, loop, pixels

W, H = 700, 300
INK, SIGN = (235, 228, 212), (30, 60, 160)
NAME = Box(140 / W, 118 / H, 520 / W, 176 / H)  # just around the letters of OAKHURST below
UPPER = Box(NAME.x0, NAME.y0, NAME.x1, 138 / H)


def wall(kind="brick", seed=0) -> np.ndarray:
    grain = np.random.default_rng(seed).normal(0, 1, (H, W, 1))
    if kind == "leaves":
        dots = Image.fromarray((grain[..., 0] * 40 + 128).clip(0, 255).astype(np.uint8))
        soft = np.asarray(dots.filter(ImageFilter.GaussianBlur(3)), float)[..., None]
        return (np.array((60, 90, 40)) + (soft - 128) * 5 + grain * 6).clip(0, 255).astype(np.uint8)
    out = np.full((H, W, 3), (150, 85, 68), float)
    if kind == "brick":
        for row, y in enumerate(range(0, H, 20)):
            out[y : y + 2] = (190, 180, 170)
            for x in range(row % 2 * 30, W, 60):
                out[y : y + 20, x : x + 2] = (190, 180, 170)
    return (out + grain * 4).clip(0, 255).astype(np.uint8)


def written(on: np.ndarray, text="OAKHURST", ink=INK, left=140) -> np.ndarray:
    img = Image.fromarray(on)
    ImageDraw.Draw(img).text((left, 145), text, ink, ImageFont.load_default(72), anchor="lm")
    return np.asarray(img.filter(ImageFilter.GaussianBlur(0.6)))


class Finds:
    """Our own reader. It sees the light letters in whatever part of the photo it gets."""

    name = "light letters"

    def find(self, rgb):
        return []

    def lines(self, rgb):
        ys, xs = np.nonzero(np.abs(rgb.astype(int) - INK).max(axis=2) < 12)
        if len(ys) < 50:
            return []
        h, w = rgb.shape[:2]
        x0, y0, x1, y1 = xs.min() / w, ys.min() / h, (xs.max() + 1) / w, (ys.max() + 1) / h
        return [Region("text", Box(x0, y0, x1, y1), "OAKHURST", ((x0, y0), (x1, y0), (x1, y1), (x0, y1)))]


def old_line(photo) -> traces.Old:
    (old,) = traces.find(photo, [NAME], Finds().lines)
    return old


def cleared(photo, old, covered=()):
    found = traces.wipe(photo, old, covered)
    if found is None:
        return photo
    x0, y0, x1, y1 = old.at
    out, share = photo.astype(float), found[1][..., None]
    out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - share) + found[0] * share
    return out.round().astype(np.uint8)


def off(a, b, box=NAME) -> float:
    """How far apart two pictures are in a box, on average."""
    x0, y0, x1, y1 = box.to_pixels(W, H)
    return float(np.abs(a[y0:y1, x0:x1].astype(int) - b[y0:y1, x0:x1].astype(int)).mean())


@pytest.mark.parametrize("kind", ["brick", "plain"])
def test_what_is_left_of_a_name_goes_and_the_wall_goes_on(kind):
    bare, photo = wall(kind), written(wall(kind))
    half = photo.copy()
    half[:, 400:] = bare[:, 400:]  # the end of it is gone, the rest is as it was
    faint = np.rint(bare + 0.25 * (photo.astype(float) - bare)).astype(np.uint8)  # it still shows in the wall
    old = old_line(photo)
    for left in (half, faint):
        out = cleared(left, old)
        assert off(left, bare) > 6 and off(out, bare) < 5.5  # (two pieces of the same wall: 4.5)


@pytest.mark.parametrize("now", ["brick", "leaves", "another name"])
def test_nothing_is_touched_where_the_name_is_gone(now):
    old = old_line(written(wall()))
    photo = written(wall(seed=1), "Wren & Co") if now == "another name" else wall(now, seed=1)
    assert traces.wipe(photo, old) is None


def test_nothing_changes_under_our_own_sign():
    photo = written(wall())
    out = cleared(photo, old_line(photo), [UPPER])
    x0, y0, x1, y1 = UPPER.to_pixels(W, H)
    assert (out[y0:y1, x0:x1] == photo[y0:y1, x0:x1]).all()
    assert off(out, wall(), Box(NAME.x0, 140 / H, NAME.x1, NAME.y1)) < 6


def test_a_line_counts_if_a_box_holds_it_or_cuts_through_it():
    photo, lines = written(wall()), Finds().lines
    part = lambda share: Box(NAME.x0, NAME.y0, NAME.x0 + share * (NAME.x1 - NAME.x0), NAME.y1)  # noqa: E731
    (old,) = traces.find(photo, [part(0.4), NAME, part(0.9)], lines)
    assert old.meant and set(old.of) == {part(0.4), NAME, part(0.9)}
    # Close up, only the start of the name can be seen. In the whole photo it goes on.
    whole = [Region("business_name", NAME, "OAKHURST")]
    (old,) = traces.find(photo, [part(0.4)], lines, whole)
    assert not old.meant and np.ptp(old.corners[:, 0]) > 5 * old.size
    assert traces.find(photo, [part(0.1)], lambda part: [], whole) == []
    assert traces.find(photo, [NAME], lines, stay=[NAME]) == []  # it is on a sign that doesn't change
    assert traces.find(wall(), [NAME], lines) == []


def test_a_line_beside_a_change_stays_unless_it_was_cut():
    """The box of a small sign reaches into the name next to it."""
    photo = written(wall())
    old = old_line(photo)
    beside = replace(old, meant=False)
    assert traces.wipe(photo, beside) is None
    assert traces.wipe(photo, beside, [Box(430 / W, 0.3, 1.0, 0.7)]) is not None  # our sign is on the last letters


def test_letters_around_a_new_sign_come_off_its_own_crop_too():
    """The crop our sign came in still shows the tops of the old letters above it."""
    photo, bare = written(wall()), wall()
    sign = Box(NAME.x0, 138 / H, NAME.x1, NAME.y1)
    crop = photo.copy()
    x0, y0, x1, y1 = sign.to_pixels(W, H)
    crop[y0:y1, x0:x1] = SIGN
    layers = Layers(photo)
    fresh = {sign: Patch((0, 0, W, H), (sign,), crop)}
    before = layers.photo(fresh)
    out = layers.photo(layers.clear([old_line(photo)], fresh))
    assert off(before, bare, UPPER) > 15 and off(out, bare, UPPER) < 6
    assert (out[y0:y1, x0:x1] == SIGN).all()
    # Two signs from one crop still share it.
    other = Box(0.05, 0.05, 0.1, 0.1)
    both = layers.clear([old_line(photo)], {b: Patch((0, 0, W, H), (b,), crop) for b in (sign, other)})
    assert both[sign].pixels is both[other].pixels


# --- the whole fix --------------------------------------------------------------------


class StopsShort(Paint):
    """Letters a sign over the lower part of the old name, and leaves the tops of its letters."""

    async def edit(self, rgb, edits, decoy, letters=()):
        out = rgb.copy()
        for x in letters:
            x0, y0, x1, y1 = x.box.to_pixels(rgb.shape[1], rgb.shape[0])
            out[y0:y1, x0:x1] = SIGN
        return EditResult(Status.OK, out)


def jpeg(rgb) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, "JPEG", quality=97, subsampling=0)
    return buf.getvalue()


@pytest.mark.parametrize("on", [True, False])
async def test_a_fix_leaves_no_old_letters_in_the_photo_or_in_what_the_check_sees(on):
    tight = Box(NAME.x0, 138 / H, NAME.x1, NAME.y1)  # the clue finder's box is too low
    spy = Spy([found(("business_name", "OAKHURST", tight)), FAR_OFF])
    lp, _ = loop([], attacker=spy, editor=StopsShort(), edit_traces=on, social_long_edge=700, social_jpeg_quality=95)
    lp.finders = [Finds()]
    out = await lp.run(jpeg(written(wall())), lat=LAT, lon=LON)
    assert [f.action for f in out.fixes] == ["swapped"]
    x0, y0, x1, y1 = UPPER.to_pixels(W, H)
    left = [np.abs(p[y0 : y1 - 2, x0:x1] - INK).max(axis=2) < 25 for p in (pixels(out.photo), spy.saw[-1])]
    assert max(x.mean() for x in left) < 0.002 if on else left[0].mean() > 0.05


class Breaks(Finds):
    def lines(self, rgb):
        raise RuntimeError


async def test_a_reader_that_breaks_costs_nothing_but_the_tidying_up():
    spy = Spy([found(("business_name", "OAKHURST", NAME)), FAR_OFF])
    lp, _ = loop([], attacker=spy, editor=StopsShort(), edit_traces=True, social_long_edge=700)
    lp.finders = [Breaks()]
    out = await lp.run(jpeg(written(wall())), lat=LAT, lon=LON)
    assert [f.action for f in out.fixes] == ["swapped"] and out.after.verdict.passed
