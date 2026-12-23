"""Scenery is pasted where it changed and nowhere else, so nothing floats in the sky and the rest of the
photo stays the photo's own."""

import numpy as np
import pytest
from byp.fix.layers import Layers, Patch, lay
from byp.fix.seams import Compared, likeness
from byp.images import Box
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 800, 600
WHOLE = (0, 0, W, H)
SKY, LEAVES = (205, 220, 235), (40, 60, 35)
# The clue finder's box stops short of the top of the tree.
TREE, SHORT = Box(0.4, 0.2, 0.6, 0.9), Box(0.38, 0.45, 0.62, 0.92)


def sky(seed=0, noise=1.5) -> np.ndarray:
    grain = np.random.default_rng(seed).normal(0, noise, (H, W, 1))
    return np.clip(np.full((H, W, 3), SKY, np.float32) + grain, 0, 255).astype(np.uint8)


def with_tree(rgb: np.ndarray, at: Box = TREE, soft: float = 1.5) -> np.ndarray:
    x0, y0, x1, y1 = at.to_pixels(W, H)
    light = np.clip(np.random.default_rng(7).normal(128, 90, (y1 - y0, x1 - x0)), 0, 255).astype(np.uint8)
    leaves = np.asarray(Image.fromarray(light).filter(ImageFilter.GaussianBlur(soft)), np.float32)[..., None] - 128
    out = rgb.copy()
    out[y0:y1, x0:x1] = np.clip(leaves + np.array(LEAVES), 0, 255).astype(np.uint8)
    return out


def redrawn(rgb: np.ndarray, tint=(6, -4, 5)) -> np.ndarray:
    """The same picture, the way the image model hands it back: a little softer, in slightly other colours."""
    soft = np.asarray(Image.fromarray(rgb).filter(ImageFilter.GaussianBlur(0.7)), np.float32)
    return np.clip(np.rint(soft + np.array(tint)), 0, 255).astype(np.uint8)


def pasted(before, after, *boxes, scenery=True) -> np.ndarray:
    return lay(before, [Patch.of(WHOLE, list(boxes), before, after, (H, W), boxes if scenery else ())])


def off(a, b) -> np.ndarray:
    return np.abs(a.astype(int) - b.astype(int)).max(axis=2)


def part(img, box, pad=0):
    x0, y0, x1, y1 = box.to_pixels(W, H)
    return img[max(0, y0 - pad) : y1 + pad, max(0, x0 - pad) : x1 + pad]


def test_a_tree_that_reaches_past_its_box_goes_as_a_whole():
    out = pasted(with_tree(sky()), redrawn(sky()), SHORT)
    # Cut at the edge of the box, the top of the tree was left floating in the sky.
    assert np.percentile(off(out, sky()), 99.9) < 12
    assert off(out, sky()).max() < 40


def with_cable(rgb: np.ndarray) -> np.ndarray:
    out = Image.fromarray(rgb)
    ImageDraw.Draw(out).line((0, 230, W, 170), fill=(25, 25, 28), width=14)
    return np.asarray(out)


def test_a_tree_behind_a_cable_goes_on_both_sides_of_it():
    out, crown = pasted(with_cable(with_tree(sky())), redrawn(with_cable(sky())), SHORT), Box(0.4, 0.2, 0.6, 0.3)
    assert off(part(out, crown), part(sky(), crown)).max() < 12  # it was left in the air, above the cable
    assert np.percentile(off(out, with_cable(sky())), 99) < 12


def test_the_tip_of_a_palm_above_a_cable_goes_with_the_palm():
    below, tip = Box(0.4, 0.34, 0.6, 0.9), (slice(178, 188), slice(396, 406))
    tall = with_tree(sky(), below)
    tall[tip] = with_tree(sky(), soft=0.8)[300:310, 396:406]
    out = pasted(with_cable(tall), redrawn(with_cable(sky())), Box(0.35, 0.2, 0.65, 0.95))
    assert off(out[tip], sky()[tip]).max() < 12  # too small to count on its own


def test_a_few_new_leaves_in_an_old_tree_are_no_change_and_a_bird_that_is_gone_is():
    before, after = with_tree(sky(), soft=0.8), with_tree(sky(), soft=0.8)
    # Draw isolated leaves well inside the tree. Near the softened outline a speck belongs
    # to that larger change, just like the palm tip above the cable in the preceding test.
    for x, y in ((370, 300), (400, 420), (420, 220), (380, 480)):
        after[y : y + 7, x : x + 7] = 250
    before[150:158, 700:710] = 20  # the bird
    box = Box(0.3, 0.1, 0.95, 0.95)
    interior = Box(0.43, 0.25, 0.57, 0.85)
    assert Compared(before, redrawn(after)).share(interior) > 0.1  # the leaves, without the outline
    out = pasted(before, redrawn(after), box)
    assert (part(out, TREE, -16) == part(before, TREE, -16)).all()  # inside its outline
    assert off(out[140:170, 690:720], sky()[140:170, 690:720]).max() < 12


def test_what_did_not_change_stays_the_photos_own_inside_the_box_too():
    house = Box(0.05, 0.5, 0.3, 0.9)
    before = with_tree(with_tree(sky()), house)
    out = pasted(before, redrawn(with_tree(sky(), house)), Box(0.0, 0.1, 0.65, 1.0))
    assert (part(out, house, -12) == part(before, house, -12)).all()  # to the pixel, though it is in the box
    assert np.percentile(off(part(out, TREE), part(sky(), TREE)), 99) < 12


@pytest.mark.parametrize("tint", [(0, 0, 0), (9, -7, 8), (-20, -20, -20)])
def test_the_models_colours_never_show(tint):
    out = pasted(with_tree(sky()), redrawn(sky(), tint), TREE)
    x0, y0, x1, y1 = TREE.to_pixels(W, H)
    new, old = out[y0 + 40 : y1 - 40, x0 + 40 : x1 - 40], out[y0:y1, : x0 - 60]
    assert np.abs(new.mean((0, 1)) - old.mean((0, 1))).max() < 2


def test_most_of_the_crop_changing_does_not_pass_for_a_tint():
    wide = Box(0.0, 0.25, 1.0, 1.0)
    out = pasted(with_tree(sky(), wide), redrawn(sky()), wide)
    assert np.abs(part(out, Box(0.1, 0.4, 0.9, 0.9)).mean((0, 1)) - np.array(SKY)).max() < 6


def test_a_change_across_half_the_crop_ends_at_the_box_and_gradually():
    before = with_tree(sky(), Box(0.0, 0.3, 1.0, 1.0))
    box = Box(0.4, 0.5, 0.6, 0.8)
    out = pasted(before, redrawn(sky()), box)
    assert (off(part(out, box), part(sky(), box)) < 12).mean() > 0.95
    x0, y0, x1, y1 = box.to_pixels(W, H)
    assert (out[:, : x0 - 60] == before[:, : x0 - 60]).all() and (out[:, x1 + 60 :] == before[:, x1 + 60 :]).all()
    # From the box outwards the new sky fades into the old leaves: some rows lie in between.
    rows = out[y0:y1, x1 : x1 + 60].mean((0, 2))
    assert ((rows > 90) & (rows < 190)).sum() >= 4


def test_a_wire_that_is_gone_is_a_change_and_a_tint_is_not():
    wires = Image.fromarray(sky())
    ImageDraw.Draw(wires).line((40, 120, 760, 200), fill=(190, 205, 220), width=2)
    before, box = np.asarray(wires), Box(0.1, 0.15, 0.9, 0.4)
    gone, still = Compared(before, redrawn(sky())), Compared(before, redrawn(before, (12, 12, 12)))
    assert gone.reach(box) > 60 and still.reach(box) < 5
    assert gone.share(box) < 5  # behind it, everything is as it was
    # Its mean change is a few levels, less than the tint: that is how it used to be measured.
    assert np.abs(part(before, box).astype(int) - part(sky(), box)).mean() < 3


def test_a_sign_is_pasted_as_a_whole_so_no_ghost_of_a_letter_stays():
    faint = Image.fromarray(sky(noise=0))
    ImageDraw.Draw(faint).text((330, 280), "HOLLOWAY RD", fill=(201, 216, 231))  # barely there, but it can be read
    before, sign = np.asarray(faint), Box(0.4, 0.45, 0.6, 0.52)
    wiped = sky(noise=0)
    assert off(part(before, sign), part(wiped, sign)).max() >= 4
    whole, loose = (pasted(before, wiped, sign, scenery=s) for s in (False, True))
    gone = lay(before, [Patch.of(WHOLE, [sign], before, wiped, (H, W), taken_off=[sign])])
    assert max(off(part(x, sign), part(wiped, sign)).max() for x in (whole, gone)) <= 1
    assert off(part(loose, sign), part(wiped, sign)).max() >= 4  # why a box with writing is never pasted by its changes


SHOP, BLADE, WALL = Box(0.4, 0.4, 0.7, 0.5), Box(0.35, 0.45, 0.65, 0.55), Box(0.3, 0.3, 0.8, 0.7)


def two_signs(shop: str, blade: str) -> np.ndarray:
    """A shop's sign with a street sign in front of its lower half, as soft as a photo."""
    out = Image.fromarray(sky(noise=0))
    draw = ImageDraw.Draw(out)
    for box, plate, text in ((SHOP, (90, 30, 90), shop), (BLADE, (16, 84, 44), blade)):
        x0, y0, x1, y1 = box.to_pixels(W, H)
        draw.rectangle((x0, y0, x1, y1), fill=plate)
        draw.text((x0 + 10, y0 + 5), text, fill="white", font=ImageFont.load_default(36))
    return np.asarray(out.filter(ImageFilter.GaussianBlur(1)))


@pytest.mark.parametrize(("now", "as_sent"), [("KESTREL", True), ("FERNDELL", False)])
def test_new_letters_on_the_sign_in_front_do_not_change_the_one_behind(now, as_sent):
    """The tops of its real letters went out: half of its box was different, so it counted as lettered."""
    patch = Patch.of(WHOLE, [SHOP, BLADE], two_signs("KESTREL", "HOLLOWAY"), redrawn(two_signs(now, "ADAMS LN")), (H, W))
    assert (patch.as_sent(SHOP), patch.as_sent(BLADE)) == (as_sent, False)


def test_a_sign_that_another_one_covers_is_judged_as_a_whole():
    patch = Patch.of(WHOLE, [BLADE, WALL], two_signs("KESTREL", "HOLLOWAY"), redrawn(two_signs("KESTREL", "ADAMS LN")), (H, W))
    assert not patch.as_sent(BLADE)  # nothing of it lies outside the larger box


def test_a_yard_sign_that_is_taken_out_takes_its_post_along():
    board, post = Box(0.4, 0.4, 0.6, 0.55), Box(0.49, 0.55, 0.51, 0.8)
    yard = Image.fromarray(sky(noise=0))
    draw = ImageDraw.Draw(yard)
    draw.rectangle(board.to_pixels(W, H), fill=(240, 240, 240))
    draw.rectangle(post.to_pixels(W, H), fill=(90, 70, 50))
    draw.text((345, 270), "HOLLOWAY", fill=(236, 236, 236))  # hardly there
    before, after = np.asarray(yard), redrawn(sky(noise=0))
    out = lay(before, [Patch.of(WHOLE, [board], before, after, (H, W), taken_off=[board])])
    assert off(out, sky(noise=0)).max() <= 3
    # A sign that gets other lettering stays where it is: whatever changes around it is no business of ours.
    out = lay(before, [Patch.of(WHOLE, [board], before, after, (H, W))])
    assert (part(out, Box(0.49, 0.7, 0.51, 0.8)) == (90, 70, 50)).all()


def test_new_scenery_is_as_sharp_and_as_grainy_as_the_photo():
    ground = Box(0.0, 0.5, 1.0, 1.0)
    clean = with_tree(sky(noise=0), ground)
    night = np.clip(with_tree(clean) + np.random.default_rng(1).normal(0, 5, (H, W, 1)), 0, 255).astype(np.uint8)
    model = redrawn(clean)  # it takes the tree away, and the grain with it
    out = pasted(night, model, TREE)

    def fine(img, box):
        x = part(img, box).mean(axis=2)
        return float((x[1:-1, 1:-1] - (x[:-2, 1:-1] + x[2:, 1:-1] + x[1:-1, :-2] + x[1:-1, 2:]) / 4).std())

    new_sky, old_sky = Box(0.45, 0.25, 0.55, 0.45), Box(0.1, 0.25, 0.2, 0.45)
    assert fine(model, new_sky) < 0.1 and 0.75 < fine(out, new_sky) / fine(night, old_sky) < 1.25
    new_ground, old_ground = Box(0.45, 0.6, 0.55, 0.85), Box(0.1, 0.6, 0.2, 0.85)
    assert fine(model, new_ground) < 0.5 * fine(night, old_ground) < fine(out, new_ground) < 1.25 * fine(night, old_ground)


def test_a_clean_new_sky_stays_clean_where_a_tree_was():
    # Leaves are not grain. Matched to the box as it was, the sky came back speckled.
    out = pasted(with_tree(sky(noise=0)), redrawn(sky(noise=0)), TREE)
    x0, y0, x1, y1 = TREE.to_pixels(W, H)
    assert out[y0 + 30 : y1 - 30, x0 + 30 : x1 - 30].std(axis=(0, 1)).max() < 1.5


def test_scenery_is_laid_once_and_looks_the_same():
    before = with_tree(with_tree(sky()), Box(0.05, 0.4, 0.2, 0.9))
    first = Patch.of(WHOLE, [TREE], before, redrawn(with_tree(sky(), Box(0.05, 0.4, 0.2, 0.9))), (H, W), [TREE])
    other = Box(0.05, 0.4, 0.2, 0.9)
    second = Patch.of(WHOLE, [other], before, redrawn(with_tree(sky())), (H, W), [other])
    layers = Layers(before)
    layers.scenery.append(first)
    assert (layers.photo() == lay(before, [first])).all()
    layers.scenery.append(second)
    assert (layers.photo() == lay(before, [first, second])).all() and (layers.twin() == layers.photo()).all()
    assert (layers.base == before).all()


def test_a_tiny_or_unchanged_crop_is_no_trouble():
    small = sky()[:3, :5]
    p = Patch.of((10, 10, 15, 13), [Box(10 / W, 10 / H, 15 / W, 13 / H)], small, small.copy(), (H, W), [Box(10 / W, 10 / H, 15 / W, 13 / H)])
    assert (lay(sky(), [p]) == sky()).all()
    assert (pasted(with_tree(sky()), with_tree(sky()), TREE) == with_tree(sky())).all()


def written(words: str, ink, wall, at=(20, 10)) -> np.ndarray:
    out = Image.new("RGB", (240, 60), wall)
    ImageDraw.Draw(out).text(at, words, fill=ink, font=ImageFont.load_default(36))
    return np.asarray(out)


def test_the_same_words_are_known_again_on_another_wall_and_nothing_else_is():
    """Only what is really gone may be left alone. A name that is still there on the new wall has to change."""
    everywhere = np.ones((60, 240), bool)
    old = written("HOLLOWAY", (40, 30, 25), (150, 130, 105))

    def like(new):
        return likeness(old, redrawn(new), everywhere)

    assert like(old) > 0.95
    assert like(written("HOLLOWAY", (35, 30, 30), (190, 195, 200))) > 0.9  # another wall
    assert like(written("HOLLOWAY", (235, 235, 230), (60, 60, 75))) > 0.9  # light on dark instead
    assert like(written("HOLLOWAY", (150, 150, 155), (190, 195, 200), at=(23, 12))) > 0.8  # faint, and moved a little
    assert like(sky()[:60, :240]) < 0.4
    assert like(with_tree(sky(), Box(0, 0, 1, 1))[:60, :240]) < 0.4
