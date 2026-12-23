"""Edits made side by side must not undo each other, and the photo and its checked twin may only
differ inside the signs we lettered."""

import asyncio
import io

import numpy as np
import pytest
from byp.fix.edit_loop import candidates_from, share
from byp.fix.layers import Layers, Patch
from byp.fix.regions import Region
from byp.images import Box
from byp.providers.base import AttackResult, ClueFinding, Status
from byp.providers.editor import EditResult
from byp.providers.planner import EditStep, FakePlanner, Plan
from byp.providers.reader import FakeReader
from PIL import Image

from .conftest import make_jpeg
from .test_edit_loop import FAR, LAT, LON, NEAR, SequenceAttacker, loop

TREES = Box(0.05, 0.1, 0.6, 0.55)
SIGN = Box(0.3, 0.3, 0.4, 0.34)
SCENE, LETTERED, PLAIN, STROKES = (250, 20, 20), (20, 20, 250), (20, 250, 20), (250, 250, 250)


def grey(seed=0, size=(1200, 900)) -> bytes:
    rng = np.random.default_rng(seed)
    img = np.clip(rng.normal(128, 6, (size[1], size[0], 3)), 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "JPEG", quality=95)
    return buf.getvalue()


class Paint:
    """Paints scene edits red, signs it letters blue with white strokes and signs it only wipes green,
    each to its box's edge."""

    name = "paint"

    def __init__(self, timid: bool = False):
        self.timid, self.jobs = timid, []

    async def edit(self, rgb, edits, decoy, letters=()):
        self.jobs.append((list(edits), list(letters)))
        out = rgb.copy()
        h, w = rgb.shape[:2]

        def fill(box, colour):
            x0, y0, x1, y1 = box.to_pixels(w, h)
            out[y0:y1, x0:x1] = colour

        for e in edits:
            if e.kind in ("street_sign", "house_number"):
                fill(e.box, PLAIN)
            elif e.firm or not self.timid:
                fill(e.box, SCENE)
        for x in letters:
            fill(x.box, LETTERED)
            x0, y0, x1, y1 = x.box.to_pixels(w, h)
            for i in range(1, 6, 2):
                left = x0 + (x1 - x0) * i // 7
                out[y0 + (y1 - y0) // 4 : y1 - (y1 - y0) // 4, left : left + (x1 - x0) // 7] = STROKES
        return EditResult(Status.OK, out)


class After:
    """One planner for the first round and another for the rest."""

    name = "after"

    def __init__(self, first, then):
        self.first, self.then, self.calls = first, then, 0

    async def plan(self, *args, **kw):
        self.calls += 1
        return await (self.first if self.calls == 1 else self.then).plan(*args, **kw)


class Spy(SequenceAttacker):
    def __init__(self, results):
        super().__init__(results)
        self.saw = []

    async def attack(self, image_jpeg, *, ocr_texts):
        self.saw.append(np.asarray(Image.open(io.BytesIO(image_jpeg)).convert("RGB")).astype(int))
        return await super().attack(image_jpeg, ocr_texts=ocr_texts)


def pixels(jpeg: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(jpeg)).convert("RGB")).astype(int)


def is_(img, colour):
    return np.abs(img - np.array(colour)).max(axis=2) < 60


def on_sign(img):
    return is_(img, LETTERED) | is_(img, STROKES)


def inside(img, box, pad=0):
    x0, y0, x1, y1 = box.to_pixels(img.shape[1], img.shape[0])
    m = np.zeros(img.shape[:2], bool)
    m[max(0, y0 - pad) : y1 + pad, max(0, x0 - pad) : x1 + pad] = True
    return m


def found(*clues, guesses=NEAR) -> AttackResult:
    return AttackResult(Status.OK, guesses=guesses, clues=[ClueFinding(k, t, b) for k, t, b in clues])


FAR_OFF = AttackResult(Status.OK, guesses=FAR)


class NoDecoy(FakePlanner):
    """No look-alike place to follow, so trees the model barely touched get a firmer try."""

    async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
        return await super().plan(rgb, candidates, [], grid_cutoff)


@pytest.mark.parametrize("trees_first", [True, False])
@pytest.mark.parametrize("timid", [True, False])
async def test_a_sign_in_front_of_trees_and_the_trees_both_change(trees_first, timid):
    clues = [("vegetation", None, TREES), ("street_sign", "EXAMPLE ST", SIGN)]
    spy = Spy([found(*(clues if trees_first else clues[::-1])), FAR_OFF])
    lp, _ = loop([], attacker=spy, planner=NoDecoy(), editor=Paint(timid))
    out = await lp.run(grey(), lat=LAT, lon=LON, level="strong")
    assert {f.kind for f in out.fixes} == {"vegetation", "street_sign"}
    img = pixels(out.photo)
    assert on_sign(img)[inside(img, SIGN)].mean() > 0.95
    # The whole tree box is repainted, up to a soft edge around the sign (once: 0% of it).
    around = inside(img, TREES) & ~inside(img, SIGN, pad=60)
    assert is_(img, SCENE)[around].mean() > 0.98


def steps(events: list[dict]) -> list[str]:
    return [e.get("kind", e["type"]) for e in events]


@pytest.mark.parametrize("timid", [True, False])
async def test_a_swap_is_told_as_soon_as_it_is_painted(timid):
    """The app shows what is happening now. Once, every swap was told at the end, together with the last check."""
    events, wait = [], asyncio.Event()

    class SlowTrees(Paint):
        async def edit(self, rgb, edits, decoy, letters=()):
            if edits:
                await wait.wait()
            return await super().edit(rgb, edits, decoy, letters)

    async def told(event):
        events.append(event)
        if event.get("kind") == "street_sign":
            wait.set()  # the trees are still being painted, and stay so until the sign has been told

    clues = [("vegetation", None, TREES), ("street_sign", "EXAMPLE ST", SIGN)]
    editor = SlowTrees(timid)
    lp, _ = loop([found(*clues), FAR_OFF], planner=NoDecoy(), editor=editor)
    await asyncio.wait_for(lp.run(grey(), lat=LAT, lon=LON, level="strong", on_event=told), 20)
    assert steps(events) == ["found", "street_sign", "vegetation", "checking"]  # and each of them once
    assert sum(any(e.kind == "vegetation" for e in edits) for edits, _ in editor.jobs) == 1 + timid


async def test_another_round_is_told_before_it_starts():
    looks = [found(("street_sign", "EXAMPLE ST", SIGN)), found(("vegetation", None, TREES)), FAR_OFF]
    events = []

    async def told(event):
        events.append(event)

    lp, _ = loop(looks, editor=Paint())
    out = await lp.run(grey(1), lat=LAT, lon=LON, level="strong", on_event=told)
    assert out.rounds == 2
    assert steps(events) == ["found", "street_sign", "checking", "again", "vegetation", "checking"]
    assert [e for e in events if e["type"] in ("again", "checking")] == [{"type": "checking"}, {"type": "again"}, {"type": "checking"}]


async def test_a_picture_that_cannot_be_used_is_not_told_as_a_swap():
    class Shifted(Paint):
        """What comes back for the trees is another picture."""

        async def edit(self, rgb, edits, decoy, letters=()):
            res = await super().edit(rgb, edits, decoy, letters)
            return EditResult(Status.OK, np.zeros_like(rgb)) if edits else res

    events = []

    async def told(event):
        events.append(event)

    clues = [("vegetation", None, TREES), ("street_sign", "EXAMPLE ST", SIGN)]
    lp, _ = loop([found(*clues), FAR_OFF], planner=NoDecoy(), editor=Shifted())
    out = await lp.run(grey(), lat=LAT, lon=LON, level="strong", on_event=told)
    assert steps(events) == ["found", "street_sign", "checking"] and [f.kind for f in out.fixes] == ["street_sign"]


async def test_the_photo_and_its_twin_differ_only_inside_the_lettered_signs():
    # Second round: a scene edit right across the sign lettered in the first.
    spy = Spy(
        [
            found(("street_sign", "EXAMPLE ST", SIGN)),
            found(("vegetation", None, TREES)),
            FAR_OFF,
        ]
    )
    lp, _ = loop([], attacker=spy, editor=Paint(), social_long_edge=1200, social_jpeg_quality=95)
    out = await lp.run(grey(1), lat=LAT, lon=LON, level="strong")
    photo, twin = pixels(out.photo), spy.saw[-1]
    assert out.rounds == 2 and photo.shape == twin.shape
    lettered = next(f.box for f in out.fixes if f.kind == "street_sign")
    # (Colours this strong run into each other for a pixel or two in a JPEG.)
    assert on_sign(photo)[inside(photo, lettered, -2)].mean() > 0.95
    assert is_(photo, STROKES)[inside(photo, lettered)].mean() > 0.1
    assert is_(twin, LETTERED)[inside(twin, lettered, -2)].mean() > 0.98  # the same board, and never our own text
    assert is_(twin, SCENE)[inside(twin, TREES) & ~inside(twin, lettered, 60)].mean() > 0.98
    # One more JPEG pass on the twin aside, they are the same picture around the sign.
    assert np.abs(photo - twin)[~inside(photo, lettered, 40)].mean() < 2.5


def test_a_signs_soft_edge_stays_out_of_the_sign_next_to_it():
    base = np.full((200, 400, 3), 128, np.uint8)
    top, low = Box(0.2, 0.30, 0.8, 0.40), Box(0.2, 0.42, 0.8, 0.52)
    layers = Layers(base)
    size = base.shape[:2]
    for box, colour in ((top, 10), (low, 240)):
        # Each edit still shows the other sign as it really was (128).
        back = base.copy()
        x0, y0, x1, y1 = box.to_pixels(400, 200)
        back[y0:y1, x0:x1] = colour
        layers.lettered[box] = Patch.of((0, 0, 400, 200), [box], base, back, size)
    img = layers.photo()
    assert (img[60:80, 80:320] == 10).all() and (img[84:104, 80:320] == 240).all()


POST = Box(0.28, 0.28, 0.42, 0.6)  # the sign and the pole it hangs on


@pytest.mark.parametrize("action", ["remove", "blank", "swap"])
@pytest.mark.parametrize("kind", ["street_sign", "community_sign", "other"])
async def test_the_post_our_sign_hangs_on_is_left_standing(kind, action):
    """A later look boxes the whole post, sees no writing on it (our signs are plain there) and Decisions
    wants it gone. The photo came back with our sign in mid-air (Dec 22)."""

    class Wants(FakePlanner):
        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            return Plan(Status.OK, [EditStep(c.kind, c.box, action, 1.0) for c in candidates if c.source != "grid"])

    ed = Paint()
    looks = [found(("street_sign", "EXAMPLE ST", SIGN)), found((kind, None, POST))]
    lp, _ = loop([], attacker=Spy(looks), planner=Wants(), editor=ed)
    if action == "remove":  # the first look's own sign is still lettered
        lp.planner = After(FakePlanner(), Wants())
    out = await lp.run(grey(8), lat=LAT, lon=LON, level="max")
    assert [(len(edits), len(letters)) for edits, letters in ed.jobs] == [(0, 1)] and out.stopped == "nothing_to_edit"
    img = pixels(out.photo)
    assert np.abs(img[inside(img, POST) & ~inside(img, SIGN, pad=60)] - 128).mean() < 8


async def test_another_sign_on_the_post_is_lettered_and_the_post_still_stands():
    class Wants(FakePlanner):
        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            return Plan(Status.OK, [EditStep(c.kind, c.box, "remove", 1.0) for c in candidates if c.source != "grid"])

    ed = Paint()
    looks = [found(("street_sign", "EXAMPLE ST", SIGN)), found(("street_sign", "HOLLOWAY RD", POST)), FAR_OFF]
    lp, _ = loop([], attacker=Spy(looks), planner=After(FakePlanner(), Wants()), editor=ed)
    out = await lp.run(grey(8), lat=LAT, lon=LON)
    assert [(len(edits), len(letters)) for edits, letters in ed.jobs] == [(0, 1), (0, 1)] and out.after.verdict.passed


async def test_a_yard_sign_that_is_taken_out_leaves_no_post_in_the_lawn():
    board, stick = Box(0.4, 0.5, 0.55, 0.58), Box(0.47, 0.58, 0.48, 0.66)

    class Wants(FakePlanner):
        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            return Plan(Status.OK, [EditStep("yard_sign", board, "remove", 1.0)])

    class Mows(Paint):  # the model takes the post out as well, whatever the box says
        async def edit(self, rgb, edits, decoy, letters=()):
            return EditResult(Status.OK, np.where(rgb.max(axis=2, keepdims=True) < 60, 128, rgb).astype(np.uint8))

    lawn = pixels(grey(4)).astype(np.uint8)
    lawn[inside(lawn, board) | inside(lawn, stick)] = 20
    buf = io.BytesIO()
    Image.fromarray(lawn).save(buf, "JPEG", quality=95)
    lp, _ = loop([found(("yard_sign", "RIVERBEND FAIR", board)), FAR_OFF], planner=Wants(), editor=Mows())
    out = await lp.run(buf.getvalue(), lat=LAT, lon=LON)
    assert [(f.kind, f.action) for f in out.fixes] == [("yard_sign", "filled")]
    img = pixels(out.photo)
    assert img[inside(img, board)].min() > 90 and img[inside(img, stick)].min() > 90


async def test_a_code_is_taken_off_not_reworded():
    # "Rewrite its wording" would leave a QR code that still scans.
    code = Box(0.5, 0.5, 0.56, 0.58)
    ed = Paint()
    lp, _ = loop([found(("qr_code", None, code)), FAR_OFF], editor=ed)
    out = await lp.run(grey(2), lat=LAT, lon=LON)
    assert [(f.kind, f.action) for f in out.fixes] == [("qr_code", "filled")]
    assert not any(letters for _, letters in ed.jobs)


async def test_a_planner_hiccup_still_changes_the_signs():
    class Down(FakePlanner):
        async def plan(self, *a, **k):
            return Plan(Status.ERROR, detail="http_503")

    lp, _ = loop([found(("street_sign", "EXAMPLE ST", SIGN), ("qr_code", None, Box(0.7, 0.7, 0.75, 0.77))), FAR_OFF], planner=Down(), editor=Paint())
    out = await lp.run(grey(3), lat=LAT, lon=LON)
    assert {f.kind for f in out.fixes} == {"street_sign", "qr_code"} and out.after.verdict.passed
    assert out.stopped == "planner_error"


async def test_a_sign_found_on_the_second_look_is_compared_with_what_it_says():
    # Its real name read back means the new lettering never happened: it must not stay.
    late = Box(0.6, 0.7, 0.75, 0.74)
    first, second = ("house_number", "4821", SIGN), ("street_sign", "HOLLOWAY RD", late)

    class Stuck(FakeReader):
        async def read(self, rgb, boxes, expected=()):
            return Status.OK, ["HOLLOWAY RD" if b.y0 > 0.5 else t for b, (t, _) in zip(boxes, expected)], 0.0

    lp, _ = loop([found(first), found(second), FAR_OFF], editor=Paint(), reader=Stuck())
    out = await lp.run(grey(4), lat=LAT, lon=LON)
    assert {f.kind: f.action for f in out.fixes} == {"house_number": "swapped", "street_sign": "filled"}
    assert out.made_plain == 1


async def test_an_unreadable_number_is_read_on_the_original_before_its_stand_in_is_judged():
    class OnlyTheReader(FakeReader):
        """The clue finder couldn't read the number; the proofreader can, before and after."""

        async def read(self, rgb, boxes, expected=()):
            return Status.OK, ["4821"] * len(boxes), 0.0

    lp, _ = loop([found(("house_number", None, SIGN)), FAR_OFF], editor=Paint(), reader=OnlyTheReader())
    out = await lp.run(grey(5), lat=LAT, lon=LON)
    assert [f.action for f in out.fixes] == ["filled"] and out.made_plain == 1


@pytest.mark.parametrize(("left_on_it", "shown"), [("", PLAIN), ("48", None), (None, None)])
async def test_a_plain_sign_people_see_is_the_image_models_unless_it_can_still_be_read(left_on_it, shown):
    """The check's copy never needs one: our own code paints that, for nothing."""

    class Reads(FakeReader):
        async def read(self, rgb, boxes, expected=()):
            # Whatever we letter comes back as the real number, so it can't stay. Then the bare sign.
            lettered = any(text for text, _ in expected)
            return Status.OK, ["4821" if lettered else left_on_it] * len(boxes), 0.0

    ed = Paint()
    lp, _ = loop([found(("house_number", "4821", SIGN)), FAR_OFF], editor=ed, reader=Reads())
    out = await lp.run(grey(6), lat=LAT, lon=LON)
    assert out.made_plain == 1 and [f.action for f in out.fixes] == ["filled"]
    # Two goes at lettering it, and one bare sign from the photo as it was.
    assert [(len(edits), len(letters)) for edits, letters in ed.jobs] == [(0, 1), (0, 1), (1, 0)]
    sign = pixels(out.photo)[inside(pixels(out.photo), SIGN)]
    if shown:
        assert (np.abs(sign - shown).max(axis=1) < 60).mean() > 0.95
    else:  # ours: one flat colour, so there is nothing to read
        assert sign.std(axis=0).max() < 12


def test_the_plain_sign_the_check_sees_is_the_colour_of_the_sign():
    photo = np.asarray(Image.open(io.BytesIO(grey(7)))).copy()
    x0, y0, x1, y1 = SIGN.to_pixels(1200, 900)
    photo[y0:y1, x0:x1] = LETTERED
    photo[y0 + 8 : y1 - 8, x0 + 10 : x1 - 10 : 6] = STROKES
    # The box that gets lettered is mostly wall. Its own colour would be the wall's: no sign at all.
    wide = Box(SIGN.x0 - 0.02, SIGN.y0 - 0.03, SIGN.x1 + 0.02, SIGN.y1 + 0.03)
    layers = Layers(photo)
    layers.lettered[wide] = layers.plain[wide] = Patch.flat(photo, wide, SIGN)
    twin = layers.twin()
    assert (twin[inside(twin, wide)] == LETTERED).all()
    assert (twin[~inside(twin, Box(0.2, 0.2, 0.5, 0.5))] == photo[~inside(photo, Box(0.2, 0.2, 0.5, 0.5))]).all()


def test_a_sign_is_not_swallowed_by_the_scene_around_it():
    clues = [
        ClueFinding("vegetation", None, TREES),
        ClueFinding("street_sign", "EXAMPLE ST", SIGN),
        ClueFinding("street_sign", "EXAMPLE ST MAPLE AVE", Box(0.29, 0.29, 0.41, 0.38)),  # the whole post
        ClueFinding("house", None, Box(0.0, 0.0, 0.9, 0.9)),
    ]
    got = candidates_from(clues, 3)
    assert [c.kind for c in got if c.source != "grid"] == ["vegetation", "house", "street_sign"]
    assert next(c for c in got if c.kind == "street_sign").box == Box(0.29, 0.29, 0.41, 0.38)


def test_a_busy_street_still_shows_the_planner_its_scenery():
    # With the finer grid only 8 close-ups were left, and signs came first.
    signs = [ClueFinding("business_name", "SHOP", Box(i / 20, 0.1, i / 20 + 0.04, 0.14)) for i in range(18)]
    got = candidates_from([*signs, ClueFinding("tower", None, Box(0.4, 0.4, 0.5, 0.9))], 4)
    assert got[0].kind == "tower" and sum(c.source == "grid" for c in got) == 16


async def test_a_scene_edit_and_the_sign_in_it_share_one_round_at_strong():
    clues = [("house", None, TREES), ("house_number", "4821", SIGN)]

    class Shrug(FakePlanner):
        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            return Plan(Status.OK, [])

    ed = Paint()
    lp, _ = loop([found(*clues), FAR_OFF], planner=Shrug(), editor=ed)
    out = await lp.run(make_jpeg(seed=9), lat=LAT, lon=LON, level="strong")
    assert {(f.kind, f.action) for f in out.fixes} == {("house", "swapped"), ("house_number", "swapped")}
    assert out.rounds == 1
    assert [e.kind for es, _ in ed.jobs for e in es if isinstance(e, EditStep)].count("house") == 1


BLADE, CROSSING = Box(0.2, 0.3, 0.6, 0.4), Box(0.36, 0.28, 0.44, 0.5)  # two street signs on one post


class CannotRead:
    """Our own reader, which never gets the writing off the small blade."""

    name = "cannot read"

    def lines(self, rgb):
        return []

    def find(self, rgb):
        return []


def only_the_big_one(pixels, signs, lines):
    """What bare.py does then: the letters come off the big blade, and the small one in front of it stays as it is."""
    big = max(signs, key=lambda b: (b.x1 - b.x0) * (b.y1 - b.y0))
    out, (h, w) = pixels.copy(), pixels.shape[:2]
    x0, y0, x1, y1 = big.to_pixels(w, h)
    out[y0:y1, x0:x1] = LETTERED
    for x0, y0, x1, y1 in (b.to_pixels(w, h) for b in signs if b != big):
        out[y0:y1, x0:x1] = pixels[y0:y1, x0:x1]
    return out, {big}


async def crossed(monkeypatch, order, reader=None, became="swapped"):
    monkeypatch.setattr("byp.fix.edit_loop.bare", only_the_big_one)
    clues = {BLADE: "HOLLOWAY RD", CROSSING: "OAK ST"}
    spy = Spy([found(*(("street_sign", clues[b], b) for b in order)), FAR_OFF])
    lp, _ = loop([], attacker=spy, editor=Paint(), reader=reader, social_long_edge=1200, social_jpeg_quality=95)
    lp.finders = [CannotRead()]
    out = await lp.run(grey(7), lat=LAT, lon=LON)
    assert [f.action for f in out.fixes] == [became, became]
    return pixels(out.photo), spy.saw[1:]


@pytest.mark.parametrize("order", [(BLADE, CROSSING), (CROSSING, BLADE)], ids=["big one first", "small one first"])
@pytest.mark.parametrize("tries", [1, 2])
async def test_the_check_reads_our_text_on_neither_of_two_signs_that_cross(order, tries, monkeypatch):
    photo, (twin,) = await crossed(monkeypatch, order, Leaks(CROSSING, "OAK ST", tries - 1))  # checked once either way
    for blade in order:
        assert is_(photo, STROKES)[inside(photo, blade)].mean() > 0.05
        assert is_(twin, STROKES)[inside(twin, blade)].mean() < 0.002


UPPER, LOWER = Box(0.3, 0.3, 0.5, 0.34), Box(0.3, 0.345, 0.5, 0.385)  # street signs get a box that is larger than they are
FIRST, SECOND = (250, 20, 20), (20, 250, 20)


class Tries:
    """The letters on each of its pictures have a colour of their own. Told to make signs plain, it leaves some there."""

    name = "tries"

    def __init__(self, *colours):
        self.colours, self.jobs = colours, []

    async def edit(self, rgb, edits, decoy, letters=()):
        self.jobs.append((list(edits), list(letters)))
        out = rgb.copy()
        for x in (*edits, *letters):
            x0, y0, x1, y1 = x.box.to_pixels(rgb.shape[1], rgb.shape[0])
            out[y0:y1, x0:x1] = LETTERED
            for left in range(x0 + 10, x1 - 14, 40):
                out[y0:y1, left : left + 14] = self.colours[len(self.jobs) - 1]
        return EditResult(Status.OK, out)


class Leaks(FakeReader):
    """The first ``times`` times it reads a sign's real words."""

    def __init__(self, sign, says, times):
        self.sign, self.says, self.times, self.asked = sign, says, times, 0

    async def read(self, rgb, boxes, expected=()):
        self.asked += bool(boxes)
        real = [self.asked <= self.times and share(self.sign, b) > 0.9 for b in boxes]
        return Status.OK, [self.says if r else t for r, (t, _) in zip(real, expected)], 0.0


@pytest.mark.parametrize(("times", "became", "pictures"), [(1, "swapped", 2), (9, "filled", 3)])
@pytest.mark.parametrize("signs", [(UPPER, LOWER), (LOWER, UPPER), (BLADE, CROSSING), (CROSSING, BLADE)])
async def test_nothing_of_a_picture_with_a_real_name_is_left_on_two_signs_that_overlap(signs, times, became, pictures):
    """Each of them once kept its part of the first picture, with half of the other's name on it, and the photo passed."""
    names = dict(zip(signs, ("HOLLOWAY RD", "OAK ST")))
    for leaks in signs:
        looks, editor = [found(*(("street_sign", names[b], b) for b in signs)), FAR_OFF], Tries(FIRST, SECOND, FIRST)
        lp, _ = loop(looks, editor=editor, reader=Leaks(leaks, names[leaks], times), social_long_edge=1200)
        out = await lp.run(grey(7), lat=LAT, lon=LON)
        photo = pixels(out.photo)
        assert [f.action for f in out.fixes] == [became] * 2 and out.after.verdict.passed and len(editor.jobs) == pictures
        assert not is_(photo, FIRST).any()
        assert all((is_(photo, SECOND)[inside(photo, b)].mean() > 0.15) == (became == "swapped") for b in signs)


async def test_a_parking_ban_that_is_right_stays_when_the_sign_below_it_is_lettered_anew():
    looks = [found(("community_sign", "NO PARKING THURSDAY", UPPER), ("street_sign", "OAK ST", LOWER)), FAR_OFF]
    lp, _ = loop(looks, editor=(editor := Tries(FIRST, SECOND)), reader=Leaks(LOWER, "OAK ST", 1), social_long_edge=1200)
    out = await lp.run(grey(7), lat=LAT, lon=LON)
    assert [f.action for f in out.fixes] == ["swapped"] * 2 and out.after.verdict.passed
    assert ["NO PARKING" in [w.text for w in letters] for _, letters in editor.jobs] == [True, False]


@pytest.mark.parametrize("street_first", [False, True])
@pytest.mark.parametrize("times", [1, 9])
async def test_a_parking_ban_that_comes_out_wrong_leaves_none_of_it_on_the_sign_below(times, street_first):
    """It is lettered again or goes back as it came, and the sign below it keeps our text either way."""
    clues = [("community_sign", "NO PARKING THURSDAY", UPPER), ("street_sign", "OAK ST", LOWER)]
    looks = [found(*(clues[::-1] if street_first else clues)), FAR_OFF]
    lp, _ = loop(looks, editor=Tries(FIRST, SECOND), reader=Leaks(UPPER, "NO", times), social_long_edge=1200)
    out = await lp.run(grey(7), lat=LAT, lon=LON)
    photo = pixels(out.photo)
    assert ("street_sign", "swapped") in [(f.kind, f.action) for f in out.fixes] and out.after.verdict.passed
    assert not is_(photo, FIRST).any() and is_(photo, SECOND)[inside(photo, LOWER)].mean() > 0.15
    if times > 1:
        assert np.abs(photo - 128)[inside(photo, UPPER)].mean() < 8 and [n.box for n in out.not_fixed] == [UPPER]


BAN, REAL = Box(0.5, 0.3, 0.64, 0.6), (240, 230, 20)  # in front of the blade's right end, and the colour of its real name


class Wrong(FakeReader):
    """Reads each of these signs wrong the first so many times: the street sign's real name, and only half of the ban."""

    def __init__(self, times, name):
        self.times, self.name = times, name

    def says(self, box, text):
        for sign, said in ((BLADE, self.name), (BAN, "NO")):
            if share(sign, box) > 0.9 and self.times.get(sign):
                self.times[sign] -= 1
                return said
        return text

    async def read(self, rgb, boxes, expected=()):
        return Status.OK, [self.says(b, t) for b, (t, _) in zip(boxes, expected)], 0.0


@pytest.mark.parametrize("name", ["HOLLOWAY RD", "BROADWAY"])
@pytest.mark.parametrize("ban_first", [True, False])
@pytest.mark.parametrize(("street", "ban"), [(0, 0), (1, 0), (9, 0), (1, 1), (9, 1), (0, 9), (1, 9), (9, 9)])
async def test_no_parking_ban_brings_a_part_of_the_name_behind_it_back(street, ban, ban_first, name):
    """However often each of the two comes out wrong. The ban once kept its part of a picture with the real name still
    on it, and the real ban came with a part of the real blade."""
    given = pixels(grey(7)).astype(np.uint8)
    given[inside(given, BLADE)] = REAL
    buf = io.BytesIO()
    Image.fromarray(given).save(buf, "JPEG", quality=95)
    clues = [("community_sign", "NO PARKING THURSDAY", BAN), ("street_sign", name, BLADE)]
    looks = [found(*(clues if ban_first else clues[::-1])), FAR_OFF]
    editor, reader = Tries(FIRST, SECOND, FIRST), Wrong({BLADE: street, BAN: ban}, name)
    lp, _ = loop(looks, editor=editor, reader=reader, social_long_edge=1200)
    out = await lp.run(buf.getvalue(), lat=LAT, lon=LON)
    photo = pixels(out.photo)
    blade, wrong = inside(photo, BLADE), [REAL, FIRST, SECOND][: 1 + min(street, 2)]
    assert out.after.verdict.passed and not any(is_(photo, colour)[blade].any() for colour in wrong)
    assert ("street_sign", "filled" if street == 9 else "swapped") in [(f.kind, f.action) for f in out.fixes]
    around = inside(photo, BAN) & ~inside(photo, BLADE, pad=1)
    assert (np.abs(photo - 128)[around].mean() < 8) == (ban == 9) == bool(out.not_fixed)


async def test_signs_that_touch_are_made_plain_in_one_picture_whatever_their_size():
    """The large one once came from the picture for scenery and showed a part of what the small one really says."""
    small, given = Box(0.45, 0.38, 0.55, 0.43), pixels(grey(7)).astype(np.uint8)
    given[inside(given, small)] = REAL
    buf = io.BytesIO()
    Image.fromarray(given).save(buf, "JPEG", quality=95)
    looks = [found(("street_sign", "HOLLOWAY RD", BLADE), ("house_number", "4821", small)), FAR_OFF]
    editor = Tries(FIRST, SECOND, FIRST, FIRST)
    lp, _ = loop(looks, editor=editor, reader=Leaks(BLADE, "HOLLOWAY RD", 2), social_long_edge=1200)
    out = await lp.run(buf.getvalue(), lat=LAT, lon=LON)
    assert [f.action for f in out.fixes] == ["filled"] * 2 and out.after.verdict.passed
    assert not is_(pixels(out.photo), REAL).any() and len(editor.jobs) == 3


@pytest.mark.parametrize(("times", "became"), [(9, ["filled"] * 2), (0, ["swapped"] * 2)])
async def test_a_second_try_that_got_one_of_two_right_counts_after_an_unusable_first_one(times, became):
    """The two touch, so both are made plain. The photo once went back untouched, as if nothing had come at all."""

    class Late(Tries):
        async def edit(self, rgb, edits, decoy, letters=()):
            done = await super().edit(rgb, edits, decoy, letters)
            return EditResult(Status.ERROR, detail="bad_reply") if len(self.jobs) == 1 else done

    looks = [found(("street_sign", "HOLLOWAY RD", UPPER), ("street_sign", "OAK ST", LOWER)), FAR_OFF]
    lp, _ = loop(looks, editor=Late(*[SECOND] * 3), reader=Leaks(LOWER, "OAK ST", times), social_long_edge=1200)
    out = await lp.run(grey(7), lat=LAT, lon=LON)
    assert [f.action for f in out.fixes] == became and out.after.verdict.passed


async def test_a_sign_found_later_goes_from_the_picture_of_the_one_below_it_too():
    class Leaves(Tries):
        async def edit(self, rgb, edits, decoy, letters=()):
            done = await super().edit(rgb, edits, decoy, letters)
            if len(self.jobs) == 1:  # nobody has asked for the upper sign yet, so its words stay
                real = is_(rgb.astype(int), FIRST)
                done.rgb[real] = rgb[real]
            return done

    street = pixels(grey(7)).astype(np.uint8)
    street[inside(street, UPPER)] = FIRST
    buf = io.BytesIO()
    Image.fromarray(street).save(buf, "JPEG", quality=95)
    looks = [found(("street_sign", "OAK ST", LOWER)), found(("street_sign", "HOLLOWAY RD", UPPER)), FAR_OFF]
    lp, _ = loop(looks, editor=Leaves(SECOND, SECOND), social_long_edge=1200)
    out = await lp.run(buf.getvalue(), lat=LAT, lon=LON)
    assert [f.action for f in out.fixes] == ["swapped"] * 2 and out.after.verdict.passed
    assert not is_(pixels(out.photo), FIRST).any()


async def test_two_crossing_signs_that_were_made_plain_are_checked_plain(monkeypatch):
    """Nobody could read them back, so nothing of the first try is left in the photo."""

    class Silent(FakeReader):
        async def read(self, rgb, boxes, expected=()):
            return (Status.ERROR if boxes else Status.OK), [None] * len(boxes), 0.0

    monkeypatch.setattr("byp.fix.edit_loop.READ_AGAIN_S", 0.0)
    photo, (twin,) = await crossed(monkeypatch, (BLADE, CROSSING), Silent(), became="filled")
    assert not is_(photo, STROKES).any() and not is_(twin, STROKES).any()


# --- what is on something larger ---------------------------------------------------

TOWER, NUMERAL, NAME = Box(0.35, 0.05, 0.65, 0.7), Box(0.44, 0.15, 0.46, 0.18), Box(0.4, 0.4, 0.6, 0.45)
WALL, BOARD, INK = (90, 60, 30), (230, 200, 20), (250, 20, 250)


def with_tower(seed=0) -> bytes:
    img = pixels(grey(seed)).astype(np.uint8)
    for box, colour in ((TOWER, WALL), (NUMERAL, (10, 10, 10)), (NAME, BOARD)):
        img[inside(img, box)] = colour
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "JPEG", quality=95)
    return buf.getvalue()


class SeesInk:
    """Our own reader. It reads whatever is written in one colour."""

    name = "sees ink"

    def find(self, rgb):
        ys, xs = np.nonzero(is_(rgb.astype(int), INK))
        h, w = rgb.shape[:2]
        return [Region("other", Box(xs.min() / w, ys.min() / h, xs.max() / w, ys.max() / h), "HOLLOWAY")] if ys.size else []

    lines = find


class OnTheOldWall(Paint):
    """Every crop is painted from the photo as it was. So the tower comes out of one of them, and in the crop of a
    small thing on the tower there is still a wall behind it. ``name``: what happens to the board with the name on
    it when the tower changes."""

    def __init__(self, name="goes"):
        super().__init__()
        self.name = name

    async def edit(self, rgb, edits, decoy, letters=()):
        res = await super().edit(rgb, edits, decoy, letters)
        for e in edits:
            here = inside(rgb, e.box)
            board = here & is_(rgb.astype(int), BOARD)
            if e.kind == "other":
                res.rgb[here] = WALL
            elif self.name == "stays":
                res.rgb[board] = rgb[board]
            elif self.name == "is written anew":
                res.rgb[board] = INK
        return res


class TakesOut(FakePlanner):
    """Whatever has no words on it is to be taken out."""

    async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
        named = [c for c in candidates if c.kind in ("tower", "other") and c.source != "grid"]
        return Plan(Status.OK, [EditStep(c.kind, c.box, "remove", 1.0) for c in named])


async def on_a_tower(editor, *rounds, finders=(SeesInk(),)):
    spy = Spy([*(found(*clues) for clues in rounds), FAR_OFF])
    lp, _ = loop([], TakesOut(), editor, attacker=spy, social_long_edge=1200, social_jpeg_quality=95)
    lp.finders = list(finders)
    out = await lp.run(with_tower(), lat=LAT, lon=LON, level="strong")
    return out, pixels(out.photo), spy.saw[-1]


ON_IT = [("other", None, NUMERAL), ("business_name", "HOLLOWAY HALL", NAME)]


async def test_what_is_on_a_tower_goes_with_the_tower():
    """Once, the numerals of its clock were left hanging in the sky, and half a name (Dec 23)."""
    out, img, twin = await on_a_tower(OnTheOldWall(), [("tower", None, TOWER), *ON_IT])
    assert out.rounds == 1 and out.made_plain == 0
    assert {(f.kind, f.action) for f in out.fixes} == {("tower", "filled"), ("other", "filled"), ("business_name", "filled")}
    for picture in (img, twin):
        assert is_(picture, SCENE)[inside(picture, TOWER)].mean() > 0.995


async def test_a_sign_goes_with_its_wall_in_a_later_round_too():
    out, img, twin = await on_a_tower(OnTheOldWall(), ON_IT[1:], [("tower", None, TOWER)])
    assert out.rounds == 2
    assert {(f.kind, f.action) for f in out.fixes} == {("tower", "filled"), ("business_name", "filled")}
    for picture in (img, twin):
        assert is_(picture, SCENE)[inside(picture, TOWER)].mean() > 0.995


@pytest.mark.parametrize("name", ["stays", "is written anew"])
async def test_a_sign_that_is_still_there_on_the_new_wall_is_lettered(name):
    out, img, twin = await on_a_tower(OnTheOldWall(name), [("tower", None, TOWER), ON_IT[1]])
    assert {(f.kind, f.action) for f in out.fixes} == {("tower", "filled"), ("business_name", "swapped")}
    assert on_sign(img)[inside(img, NAME, -2)].mean() > 0.95 and not is_(img, INK).any()
    assert is_(twin, LETTERED)[inside(twin, NAME, -3)].mean() > 0.98
    # The new wall comes right up to the sign, without a rim of the old one.
    around = inside(img, TOWER) & ~inside(img, NAME, pad=5)
    assert is_(img, SCENE)[around].mean() > 0.995 and is_(twin, SCENE)[around].mean() > 0.995


async def test_a_code_is_taken_off_even_if_its_wall_is_gone_and_leaves_the_words_beside_it():
    """A pass that is wiped is still a pass, so what we letter on it stays. And no code may come back with a wall."""
    clues = [("boarding_pass", None, TOWER), ("qr_code", None, NUMERAL), ("business_name", "HOLLOWAY HALL", NAME)]
    out, img, _ = await on_a_tower(OnTheOldWall(), clues)
    assert {f.kind: f.action for f in out.fixes} == {"boarding_pass": "filled", "qr_code": "filled", "business_name": "swapped"}
    assert on_sign(img)[inside(img, NAME, -2)].mean() > 0.95


async def test_a_parking_ban_stays_whatever_happens_to_its_wall():
    ban = ("community_sign", "NO PARKING THURSDAY", NAME)
    out, img, _ = await on_a_tower(OnTheOldWall(), [("tower", None, TOWER), ban])
    assert {f.kind: f.action for f in out.fixes} == {"tower": "filled", "community_sign": "swapped"}
    assert on_sign(img)[inside(img, NAME, -2)].mean() > 0.95


class Breaks(SeesInk):
    def lines(self, rgb):
        raise RuntimeError


@pytest.mark.parametrize("finders", [(), (Breaks(),)], ids=["none", "one that breaks"])
async def test_without_a_reader_of_our_own_nobody_knows_that_a_sign_is_gone(finders):
    out, img, _ = await on_a_tower(OnTheOldWall(), [("tower", None, TOWER), *ON_IT], finders=finders)
    assert {f.kind: f.action for f in out.fixes} == {"tower": "filled", "other": "filled", "business_name": "swapped"}
    assert on_sign(img)[inside(img, NAME, -2)].mean() > 0.95
    assert is_(img, SCENE)[inside(img, TOWER) & ~inside(img, NAME, pad=5)].mean() > 0.995


async def test_a_firmer_try_starts_from_the_picture_with_the_other_changes():
    """It used to start from the photo as it was. A corner of the old roof came back with the trees beside the house."""

    class LeavesTheTrees(Paint):
        saw = None

        async def edit(self, rgb, edits, decoy, letters=()):
            firm = any(e.firm for e in edits)
            if firm:
                self.saw = rgb.copy()
            res = await super().edit(rgb, edits, decoy, letters)
            if not firm:
                for e in edits:
                    if e.kind == "vegetation":
                        res.rgb[inside(rgb, e.box)] = rgb[inside(rgb, e.box)]
            return res

    ed = LeavesTheTrees()
    house, trees = Box(0.1, 0.4, 0.5, 0.8), Box(0.52, 0.4, 0.9, 0.8)
    lp, _ = loop([found(("house", None, house), ("vegetation", None, trees)), FAR_OFF], planner=NoDecoy(), editor=ed)
    out = await lp.run(grey(3), lat=LAT, lon=LON, level="strong")
    img = pixels(out.photo)
    assert is_(img, SCENE)[inside(img, house) | inside(img, trees)].mean() > 0.99
    assert is_(ed.saw.astype(int), SCENE).mean() > 0.1  # the new house


def test_the_trees_change_right_above_a_sign_whose_box_was_drawn_larger():
    """The box of a street sign grows to take in an arched top. If there is none, that part belongs to the trees."""
    size = 900, 1200
    was = np.full((*size, 3), 128, np.uint8)
    sign, larger, trees = SIGN, Box(0.29, 0.26, 0.41, 0.346), Box(0.1, 0.1, 0.7, 0.7)
    was[inside(was, sign)] = BOARD
    was[280:295, 380:460:8] = 10  # what it says
    new, ours = was.copy(), was.copy()
    new[inside(new, trees) & ~inside(new, sign)] = SCENE
    ours[inside(ours, sign)] = LETTERED
    layers = Layers(was)
    layers.start_round(was)
    whole = (0, 0, 1200, 900)
    layers.add(Patch.of(whole, [trees], was, new, size, [trees]))
    patch = Patch.of(whole, [larger], was, ours, size)
    assert not layers.gone(patch)
    layers.make_way({larger: patch}, {larger: sign})
    img = layers.photo().astype(int)
    assert is_(img, LETTERED)[inside(img, sign)].all()
    assert is_(img, SCENE)[inside(img, trees) & ~inside(img, sign, 8)].mean() > 0.999
