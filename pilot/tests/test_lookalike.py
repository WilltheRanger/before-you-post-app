"""Look-alike decoys and the Dec 21 red-team patches: one decoy place for every stand-in, common
real street names absent near the user, plain sign styles, and scene clues that really change."""

import random
import re

import numpy as np
import pytest

from byp.fix.edit_loop import DECOYS, REMOVE_KINDS
from byp.fix.standins import plate_for
from byp.images import Box
from byp.providers.base import AttackResult, ClueFinding, Status, normalize_kind
from byp.providers.decisions import YESNO_TYPE
from byp.providers.editor import EditResult, Write, edit_prompt
from byp.providers.fake import FakeOsm
from byp.providers.planner import US_PLATE, Decoy, DecisionPlanner, EditStep, FakePlanner, Plan, pick_decoy, pick_scene
from byp.providers.spotter import CLOSE_UP_PROMPT, SPOT_PROMPT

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
    [
        ("us", "LLL DDDD"),  # what most states use, never the real plate's own pattern
        ("canada", "LLLL DDD"),
        ("spain", "DDDD LLL"),
        ("chile", "LL LL DD"),
        ("australia", "LLL DDD"),
        ("uk", "LLDD LLL"),
    ],
)
def test_plates_follow_the_decoy_format_and_never_repeat_the_real_one(fmt, shape):
    rng = random.Random(1)
    for _ in range(20):
        p = plate_for(fmt, "8ABC123", rng)
        got = "".join("D" if c.isdigit() else "L" if c.isalpha() else c for c in p)
        assert got == shape
        assert not set(p) & set("AEIOUQ")
    assert plate_for("za", "", rng).startswith("CA ")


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
    assert SPAIN.trees in p and SPAIN.shrubs in p
    # No decoy: the plain US blade, and trees that grow almost anywhere.
    p = edit_prompt([EditStep("vegetation", Box(0, 0, 0.5, 0.3), "swap", 1.0)], None, [Write("street_sign", SIGN, "OAK ST", restyle=True)])
    assert "flat green rectangle" in p and "leafy shade trees" in p


def scenery(kind: str, place: Decoy | None = SPAIN, **kw) -> str:
    """What the image model is told about one part of the scenery."""
    line = edit_prompt([EditStep(kind, Box(0, 0, 0.5, 0.3), "swap", 1.0, **kw)], place)
    return next(x for x in line.splitlines() if x.startswith("1. "))


@pytest.mark.parametrize("kind", ["vegetation", "skyline", "house", "landmark", "reflection", "other"])
def test_scenery_is_spelled_out_and_leaves_nothing_to_work_out(kind):
    said = scenery(kind)
    # "Typical of a town in Texas" made the model think for long, and paint a hill golden.
    assert not re.search(r"typical of a town|appropriate|suitable|\bdry\b|golden|[{}]", said)
    assert SPAIN.description not in edit_prompt([EditStep(kind, SIGN, "swap", 1.0)], SPAIN)
    assert ("No house number" in said) is (kind == "house")  # it painted one on a wall it had made


def test_a_hill_is_hidden_and_what_stands_in_front_of_it_stays():
    said = scenery("skyline")
    # A hill full of trees was left as it was when it had to go behind "a line of trees" (seen live, Dec 22).
    assert f"behind {SPAIN.trees} that stand right behind the houses" in said and "closer and larger than anything on it" in said
    assert "no slope, ridge, peak, coast, tower or distant building" in said and "poles on it" in said
    assert "houses, the road and everything else in front of it" not in said.split("Nothing of it")[1]
    assert "the houses, the road and everything else in front stay exactly as they are" in said
    part = scenery("other", unnamed=True)
    assert "A hill or distant land never does" in part and f"{SPAIN.trees} hide all of it" in part


def test_a_tower_goes_with_its_wires():
    said = edit_prompt([EditStep("tower", Box(0, 0, 0.5, 0.3), "remove", 1.0)], SPAIN)
    assert "every wire strung from one over its whole length" in said
    assert "all the high-voltage wires strung from it" in " ".join(SPOT_PROMPT.split())


def test_the_clue_finder_looks_for_plates_that_nobody_can_read():
    # "California plates on the parked cars": an attacker needs the colours, not the number (tried on Dec 22).
    for prompt in (SPOT_PROMPT, CLOSE_UP_PROMPT):
        words = " ".join(prompt.split())
        assert "the licence plate of every car" in words and "colours alone name a state" in words


@pytest.mark.parametrize("place", DECOYS, ids=lambda d: d.key)
def test_every_look_alike_place_says_what_grows_there_and_never_bare_or_dry(place):
    default = Decoy("", "", 0, 0)
    words = f"{place.trees}, {place.shrubs}, {place.houses}"
    assert place.trees != default.trees and place.shrubs != default.shrubs and place.houses != default.houses
    assert not re.search(r"\b(dry|bare|golden|brown grass|rock|dead)\b", words)
    assert words == words.strip(" .") and "\n" not in words


@pytest.mark.parametrize("place", [None, "us_ne", "canada"])
async def test_a_plate_never_keeps_the_look_of_its_state(place):
    # The design names the state even when the number is made up.
    decoy = next((d for d in DECOYS if d.key == place), None)
    clue = ClueFinding("license_plate", "8ABC123", Box(0.5, 0.6, 0.6, 0.65))
    lp, letters = standin_loop([AttackResult(Status.OK, NEAR, [clue]), AttackResult(Status.OK, FAR)], FakeOsm(set()))
    lp.planner = Picks(decoy)
    await lp.run(make_jpeg(seed=305), lat=LAT, lon=LON)
    plate = next(w for w in letters if w.kind == "license_plate")
    assert plate.style == (decoy.plates_look if decoy else US_PLATE)
    p = edit_prompt([], decoy, [plate])
    assert "Repaint the plate as a plain white plate" in p and "no state" in p.replace("province", "state")
    assert "exactly as it is" not in p.split("1. ")[1] and "dealer" in p


def answers(side: dict | None = None, **places) -> dict:
    out = {"decoy": {"type": "choice", "probabilities": places}}
    return out | ({"side": {"type": "choice", "probabilities": side}} if side else {})


@pytest.mark.parametrize(
    ("side", "place"),
    [
        (None, "uk"),
        ({"unclear": 0.9, "right": 0.1}, "uk"),
        ({"left": 0.8, "right": 0.1}, "uk"),
        # Cars on the right: a British sign over them would give the edit away.
        ({"right": 0.8, "left": 0.1}, "us_ne"),
    ],
)
def test_the_look_alike_place_drives_on_the_side_the_photo_shows(side, place):
    assert pick_decoy(answers(side, uk=0.6, us_ne=0.3, spain_med=0.1), list(DECOYS)).key == place


def test_no_look_alike_place_fits():
    assert pick_decoy({}, list(DECOYS)) is None
    assert pick_decoy(answers({"right": 0.9}, uk=1.0), list(DECOYS)) is None
    assert pick_decoy(answers(japan=1.0), list(DECOYS)) is None


def test_the_planner_asks_which_side_people_drive_on():
    planner = DecisionPlanner(api_key="k", model="m")
    q = planner.build_request(np.zeros((40, 60, 3), np.uint8), [], list(DECOYS))["questions"]
    assert set(q["side"]["criteria"]) == {"right", "left", "unclear"}
    assert {d.key for d in DECOYS if d.drives == "left"} == {"uk", "za_cape", "australia_south"}
    # And where new trees and houses could come from: what suits the rest, and what grows there already.
    assert set(q["scene"]["criteria"]) == {d.key for d in DECOYS}
    assert all(d.trees in q[f"grows_{d.key}"]["instructions"] for d in DECOYS)


@pytest.mark.parametrize(
    ("grows", "side", "place"),
    [
        # It looks like Texas because the trees are the ones that grow in Texas. Repainting them as those hides nothing.
        (dict(texas=0.9, us_se=0.2, us_ne=0.3, uk=0.0), None, "us_se"),
        (dict(texas=0.9, us_se=0.9, us_ne=0.3, uk=0.0), None, "uk"),
        (dict(texas=0.9, us_se=0.9, us_ne=0.3, uk=0.0), {"right": 0.9}, "us_ne"),
        (dict(texas=0.1, us_se=0.2, us_ne=0.3, uk=0.0), None, "texas"),
        # No answer about a place's trees is no reason to take it.
        (dict(us_ne=0.6), None, "us_ne"),
        ({}, None, None),
        (dict(texas=1.0, us_se=1.0, us_ne=1.0, uk=1.0), None, None),
    ],
)
def test_new_scenery_comes_from_a_place_with_other_trees(grows, side, place):
    said = answers(side) | {"scene": {"probabilities": dict(texas=0.5, us_se=0.2, us_ne=0.15, uk=0.15)}}
    said |= {f"grows_{key}": {YESNO_TYPE: p} for key, p in grows.items()}
    got = pick_scene(said, list(DECOYS))
    assert (got and got.key) == place


@pytest.mark.parametrize("odd", [10**400, 5, -5], ids=["huge", "over 1", "under 0"])
def test_a_chance_no_chance_can_have_is_no_answer(odd):
    said = answers({"right": 0.9}, us_ne=0.3, uk=0.6, texas=odd) | {"scene": {"probabilities": dict(us_ne=0.3, texas=odd)}}
    said |= {"grows_us_ne": {YESNO_TYPE: 0.1}, "grows_texas": {YESNO_TYPE: 0.1}, "grows_us_se": {YESNO_TYPE: odd}}
    assert (pick_decoy(said, list(DECOYS)).key, pick_scene(said, list(DECOYS)).key) == ("us_ne", "us_ne")
    said["scene"]["probabilities"] = dict(us_ne=0.3, us_se=0.3)
    assert pick_scene(said, list(DECOYS)).key == "us_ne"


def test_firm_retries_say_so():
    p = edit_prompt([EditStep("yard_decor", Box(0.6, 0.7, 0.8, 0.9), "remove", 1.0, firm=True)], None)
    assert "decorations out completely" in p and "obvious at a glance" in p


class Picks(FakePlanner):
    def __init__(self, decoy):
        self.decoy = decoy

    async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
        out = await super().plan(rgb, candidates, decoys, grid_cutoff)
        return Plan(status=Status.OK, edits=out.edits, decoy=self.decoy)


async def test_every_stand_in_in_a_photo_follows_one_decoy_place():
    clues = [
        ClueFinding("street_sign", "Example Street", SIGN),
        ClueFinding("license_plate", "8ABC123", Box(0.5, 0.6, 0.6, 0.65)),
    ]
    lp, letters = standin_loop([AttackResult(Status.OK, NEAR, clues), AttackResult(Status.OK, FAR)], FakeOsm(set()))
    lp.planner = Picks(SPAIN)
    await lp.run(make_jpeg(seed=301), lat=LAT, lon=LON)
    sign = next(w for w in letters if w.kind == "street_sign")
    plate = next(w for w in letters if w.kind == "license_plate")
    assert sign.restyle and sign.style == SPAIN.signs and sign.text.title() in {n.title() for n in SPAIN.names}
    assert plate.style == SPAIN.plates_look and len(plate.text) == 8 and plate.text[:4].isdigit()


PINES, TEXAS = (next(d for d in DECOYS if d.key == key) for key in ("us_se", "texas"))


@pytest.mark.parametrize(
    ("level", "looks_like", "signs", "trees"),
    [
        # Strong repaints everything, so everything comes from the place with other trees.
        ("strong", SPAIN, PINES, PINES),
        ("strong", TEXAS, PINES, PINES),
        # Normal may leave the trees. Its signs fit those, and new trees have to agree with its signs.
        ("normal", TEXAS, TEXAS, PINES),
        ("normal", SPAIN, SPAIN, SPAIN),
    ],
)
async def test_signs_and_new_scenery_agree(level, looks_like, signs, trees):
    class Both(FakePlanner):
        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            edits = [EditStep(c.kind, c.box, "swap", 0.9) for c in candidates if c.kind == "vegetation"]
            return Plan(Status.OK, edits, decoy=looks_like, scene=PINES)

    tree = ClueFinding("vegetation", None, Box(0.7, 0.3, 0.85, 0.48))  # Normal leaves a larger one in
    seen = AttackResult(Status.OK, NEAR, [tree, ClueFinding("street_sign", "Example Street", SIGN)])
    lp, ed = loop([seen, seen, AttackResult(Status.OK, FAR)], planner=Both())
    await lp.run(make_jpeg(seed=309), lat=LAT, lon=LON, level=level)
    assert {w.style for w in ed.letters if w.kind == "street_sign"} == {signs.signs}
    assert {decoy.key for edits, decoy in ed.seen if edits} == {trees.key}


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


@pytest.mark.parametrize("chosen", ["blank", "swap", "remove"])
async def test_a_hill_is_repainted_whatever_the_planner_would_do_with_a_sign(chosen):
    class Says(FakePlanner):
        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            hills = [EditStep(c.kind, c.box, chosen, 0.9) for c in candidates if c.kind == "skyline"]
            return Plan(Status.OK, edits=hills, decoy=SPAIN)

    hill = ClueFinding("skyline", None, Box(0.1, 0.1, 0.8, 0.4))
    ed = Timid()
    lp, _ = loop([AttackResult(Status.OK, NEAR, [hill]), AttackResult(Status.OK, FAR)], editor=ed, planner=Says())
    await lp.run(make_jpeg(seed=307), lat=LAT, lon=LON, level="strong")
    # "Take off every letter" would have left it as it was.
    assert [[(e.kind, e.action, e.firm) for e in edits] for edits, *_ in ed.seen] == [
        [("skyline", "swap", False)],
        [("skyline", "swap", True)],
    ]


class WiresOnly(Timid):
    """Takes the wires off a hill at first, and the hill only when asked again."""

    async def edit(self, rgb, edits, decoy, letters=()):
        out = await super().edit(rgb, edits, decoy, letters)
        h, w = rgb.shape[:2]
        for e in edits:
            x0, y0, x1, y1 = e.box.to_pixels(w, h)
            middle = (y0 + y1) // 2
            out.rgb[middle : middle + 3, x0:x1] = 255 - rgb[middle : middle + 3, x0:x1]
        return out


@pytest.mark.parametrize("kind", ["skyline", "vegetation", "house"])
async def test_scenery_that_stayed_as_it_was_is_asked_for_again(kind):
    class Says(FakePlanner):
        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            return Plan(Status.OK, edits=[EditStep(c.kind, c.box, "swap", 0.9) for c in candidates if c.kind == kind], decoy=SPAIN)

    found = AttackResult(Status.OK, NEAR, [ClueFinding(kind, None, Box(0.1, 0.1, 0.8, 0.4))])
    for editor in (Timid, WiresOnly) if kind == "skyline" else (Timid,):
        ed = editor()
        lp, _ = loop([found, AttackResult(Status.OK, FAR)], editor=ed, planner=Says())
        await lp.run(make_jpeg(seed=307), lat=LAT, lon=LON, level="strong")
        assert [edits[0].firm for edits, *_ in ed.seen] == [False, True]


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
