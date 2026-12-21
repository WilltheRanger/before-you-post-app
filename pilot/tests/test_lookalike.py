"""Look-alike decoys and the Dec 21 red-team patches: one decoy place for every stand-in, common
real street names absent near the user, plain sign styles, and scene clues that really change."""

import random

import numpy as np
import pytest

from byp.fix.edit_loop import DECOYS, REMOVE_KINDS, EditLoop, changed
from byp.fix.standins import fake_crossing, plate_for
from byp.images import Box
from byp.providers.base import AttackResult, ClueFinding, Status, normalize_kind
from byp.providers.editor import EditResult, Write, edit_prompt
from byp.providers.fake import FakeOsm
from byp.providers.planner import EditStep, FakePlanner, Plan

from .conftest import make_jpeg
from .test_edit_loop import FAR, LAT, LON, NEAR, SIGN, CountingEditor, loop, standin_loop

SPAIN = next(d for d in DECOYS if d.key == "spain_med")


@pytest.fixture(autouse=True)
def _guess_mode(monkeypatch):
    # The loop mechanics below are driven by scripted guesses (the eval's mode).
    monkeypatch.setenv("BYP_ATTACK_MODE", "flash")


@pytest.mark.parametrize(
    "kind,want",
    [
        ("palm_trees", "vegetation"),
        ("oak", "vegetation"),
        ("streetlight", "other"),  # holds "tree", but isn't one
        ("bridge", "other"),  # holds "ridge"
        ("hillside", "skyline"),
        ("flamingo_ornaments", "yard_decor"),
        ("power_line_tower", "tower"),
        ("lattice_pylon", "tower"),
    ],
)
def test_scene_kinds_are_whole_words(kind, want):
    assert normalize_kind(kind) == want


@pytest.mark.parametrize(
    "fmt,shape",
    [("spain", "DDDD LLL"), ("chile", "LL LL DD"), ("australia", "LLL DDD"), ("uk", "LLDD LLL")],
)
def test_plates_follow_the_decoy_format_and_never_repeat_the_real_one(fmt, shape):
    rng = random.Random(1)
    for _ in range(20):
        p = plate_for(fmt, "8ABC123", rng)
        got = "".join("D" if c.isdigit() else "L" if c.isalpha() else c for c in p)
        assert got == shape
        assert not set(p) & set("AEIOUQ")
    assert plate_for("za", "", rng).startswith("CA ")
    assert plate_for("us", "8ABC123", rng) != "8ABC123"


async def test_a_decoy_place_supplies_both_cross_street_names():
    pair = await fake_crossing(FakeOsm(set()), LAT, LON, random.Random(2), profile=SPAIN.names)
    assert pair and pair[0] != pair[1] and all(n in SPAIN.names for n in pair)


async def test_a_name_that_exists_near_the_user_is_never_used():
    near = {n.lower() for n in SPAIN.names[:-2]}  # all but two are "nearby"
    pair = await fake_crossing(FakeOsm(near), LAT, LON, random.Random(3), tries=200, profile=SPAIN.names)
    assert pair and {n.lower() for n in pair} == {n.lower() for n in SPAIN.names[-2:]}

    class Down(FakeOsm):
        async def street_absent(self, *a):
            return None

    assert await fake_crossing(Down(), LAT, LON, random.Random(3), profile=SPAIN.names) is None


async def test_us_pairs_are_a_common_grid_corner():
    for seed in range(10):
        a, b = await fake_crossing(FakeOsm(set()), LAT, LON, random.Random(seed))
        assert a.split()[-1] in ("St", "Ave") and b.split()[-1] in ("St", "Ave")
        assert a.split()[0] != b.split()[0]


def test_prompt_letters_signs_and_plates_in_the_decoy_style():
    letters = [
        Write("street_sign", SIGN, "CALLE MAYOR", "CALLE REAL", restyle=True, style=SPAIN.signs, language="Spanish"),
        Write("license_plate", Box(0.5, 0.5, 0.6, 0.55), "1234 BCD", style=SPAIN.plates_look),
        Write("yard_sign", Box(0.7, 0.5, 0.8, 0.6), "", generic=True, language="Spanish"),
    ]
    p = edit_prompt([EditStep("vegetation", Box(0, 0, 0.5, 0.3), "swap", 1.0)], SPAIN, letters)
    assert SPAIN.signs in p and "green" not in p.split("CALLE MAYOR")[0].split("1.")[-1]
    assert SPAIN.plates_look in p and '"1234 BCD"' in p
    assert "in Spanish" in p
    assert "typical of a town on Spain" in p
    # No decoy: the plain US blade, and scene swaps to something common almost anywhere.
    p = edit_prompt([EditStep("vegetation", Box(0, 0, 0.5, 0.3), "swap", 1.0)], None, [Write("street_sign", SIGN, "OAK ST", restyle=True)])
    assert "flat green rectangle" in p and "broadleaf" in p


def test_firm_retries_say_so():
    p = edit_prompt([EditStep("yard_decor", Box(0.6, 0.7, 0.8, 0.9), "remove", 1.0, firm=True)], None)
    assert "decorations out completely" in p and "obvious at a glance" in p


class Spain(FakePlanner):
    async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
        out = await super().plan(rgb, candidates, decoys, grid_cutoff)
        return Plan(status=Status.OK, edits=out.edits, decoy=SPAIN)


async def test_every_stand_in_in_a_photo_follows_one_decoy_place():
    clues = [
        ClueFinding("street_sign", "Example Street", SIGN),
        ClueFinding("license_plate", "8ABC123", Box(0.5, 0.6, 0.6, 0.65)),
    ]
    lp, letters = standin_loop([AttackResult(Status.OK, NEAR, clues), AttackResult(Status.OK, FAR)], FakeOsm(set()))
    lp.planner = Spain()
    await lp.run(make_jpeg(seed=301), lat=LAT, lon=LON)
    sign = next(w for w in letters if w.kind == "street_sign")
    plate = next(w for w in letters if w.kind == "license_plate")
    assert sign.restyle and sign.style == SPAIN.signs and sign.text.title() in {n.title() for n in SPAIN.names}
    assert plate.style == SPAIN.plates_look and len(plate.text) == 8 and plate.text[:4].isdigit()


async def test_street_signs_are_restyled_at_every_level():
    lp, letters = standin_loop(
        [AttackResult(Status.OK, NEAR, [ClueFinding("street_sign", "Example Street", SIGN)]), AttackResult(Status.OK, FAR)],
        FakeOsm(set()),
    )
    await lp.run(make_jpeg(seed=302), lat=LAT, lon=LON, level="normal")
    assert letters and all(w.restyle for w in letters if w.kind == "street_sign")


class Timid(CountingEditor):
    """Leaves the photo as it was the first time, then makes the change."""

    async def edit(self, rgb, edits, decoy, letters=()):
        self.calls += 1
        self.seen.append((edits, decoy))
        if not any(e.firm for e in edits):
            return EditResult(Status.OK, rgb.copy())
        out = rgb.copy()
        h, w = out.shape[:2]
        for e in edits:
            x0, y0, x1, y1 = e.box.to_pixels(w, h)
            out[y0:y1, x0:x1] = 255 - out[y0:y1, x0:x1]
        return EditResult(Status.OK, out)


async def test_yard_decorations_and_towers_come_out_and_a_timid_edit_gets_a_firmer_try():
    assert {"yard_decor", "tower", "road_marking"} <= REMOVE_KINDS
    decor = Box(0.6, 0.7, 0.8, 0.9)
    found = AttackResult(Status.OK, NEAR, [ClueFinding("yard_decor", None, decor)])
    ed = Timid()
    lp, _ = loop([found, AttackResult(Status.OK, FAR)], editor=ed)
    out = await lp.run(make_jpeg(seed=303), lat=LAT, lon=LON, level="strong")
    first, second = ed.seen[0][0], ed.seen[1][0]
    assert [e.action for e in first] == ["remove"] and not first[0].firm
    assert second[0].firm and second[0].kind == "yard_decor"
    assert ("yard_decor", "filled") in [(f.kind, f.action) for f in out.fixes]


def test_changed_measures_inside_the_box_only():
    a = np.zeros((100, 100, 3), np.uint8)
    b = a.copy()
    b[:10, :10] = 200
    assert changed(a, b, Box(0, 0, 0.1, 0.1)) == pytest.approx(200)
    assert changed(a, b, Box(0.5, 0.5, 1, 1)) == 0


def test_a_restyled_sign_takes_in_its_arched_top_and_becomes_a_flat_blade():
    from byp.fix.edit_loop import _blade_box

    tight = Box(0.4, 0.3, 0.6, 0.35)
    grown = _blade_box(tight)
    assert grown.y0 < tight.y0 - 0.025 and grown.x0 < tight.x0 and grown.x1 > tight.x1
    assert _blade_box(Box(0.0, 0.0, 1.0, 0.1)).y0 == 0.0  # stays inside the photo
    p = edit_prompt([], None, [Write("street_sign", tight, "OAK ST", restyle=True)])
    assert "SHAPE" in p and "flat rectangle with square corners" in p and "arched" in p


async def test_the_lettered_sign_box_covers_the_top():
    lp, letters = standin_loop(
        [AttackResult(Status.OK, NEAR, [ClueFinding("street_sign", "Example Street", SIGN)]), AttackResult(Status.OK, FAR)],
        FakeOsm(set()),
    )
    await lp.run(make_jpeg(seed=304), lat=LAT, lon=LON)
    sign = next(w for w in letters if w.kind == "street_sign")
    assert sign.box.y0 < SIGN.y0 and sign.box.y1 >= SIGN.y1
