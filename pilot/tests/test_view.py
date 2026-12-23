"""Normal keeps the view: a hill, trees, a house or a landmark that takes up more than a small part of the photo
stays (owner, Dec 22: "on normal it removed the whole hill"), and with it all the trees, hills and houses around it.
The answer names what was left in, whatever the check says."""

import json

import pytest
from fastapi.testclient import TestClient

from byp.app import create_app
from byp.config import Settings
from byp.fix.edit_loop import LEVELS
from byp.fix.flow import NotFixed
from byp.fix.regions import Region, area
from byp.images import Box
from byp.providers.base import AttackResult, ClueFinding, Status
from byp.providers.planner import EditStep, FakePlanner, Plan

from .conftest import make_jpeg
from .test_cost import CLEAN, NO_SCORE, PALMS, STREET, Asked, Stubborn, Tells, Watched
from .test_edit_loop import post

PEAK, RIDGE = Box(0.05, 0.3, 0.45, 0.75), Box(0.5, 0.45, 0.95, 0.7)  # 18% and 11% of the photo
MOUNTAIN, HILLS = ClueFinding("landmark", None, PEAK), ClueFinding("skyline", None, RIDGE)
VIEW = ("landmark", "skyline", "vegetation", "house", "yard_decor", "other")


class Changes(FakePlanner):
    """Wants everything changed that it is asked about."""

    async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
        return Plan(Status.OK, [EditStep(c.kind, c.box, "swap", 1.0) for c in candidates])


def found(*clues) -> AttackResult:
    return AttackResult(Status.OK, clues=list(clues))


def kept(*clues) -> list[NotFixed]:
    return [NotFixed(c.kind, c.box, "part_of_the_scene") for c in clues]


async def fixed(first, *after, telling=True, settings=None, finders=(), **kw):
    """What each edit was for, in order, how the photo was asked about, and the outcome. ``telling``: whether the
    check can tell the town, whatever is changed, or the clues that it can tell it by."""
    ed = Watched()
    scorer = Tells(*(() if telling is True else telling)) if telling else None
    asked = Asked(first, *after, scorer=scorer, planner=Changes(), editor=ed, finders=finders, **(settings or {}))
    out = await asked.fix(**kw)
    return [kind for call in ed.asked for kind, _ in call], asked, out


@pytest.mark.parametrize("sent", [{}, {"compare": True}, *(sent for sent, _ in NO_SCORE)])
async def test_a_photo_of_a_view_goes_back_as_it_came_and_says_what_gives_it_away(sent):
    edits, asked, out = await fixed([MOUNTAIN, HILLS], **sent)
    assert edits == [] and out.fixes == [] and not out.after.verdict.passed
    assert out.not_fixed == kept(MOUNTAIN, HILLS)
    # One look, no plan for what would not change anyway, and the photo that was checked is the very one that goes back.
    assert asked.calls == {"look": 1} and asked.photos == [out.photo]


@pytest.mark.parametrize("sent", [{}, *(sent for sent, _ in NO_SCORE)])
async def test_the_view_is_named_even_if_the_check_got_nowhere_with_it(sent):
    # Another AI may get further than our check, so whoever posts the photo is told what still shows.
    edits, asked, out = await fixed([MOUNTAIN, HILLS], telling=False, **sent)
    assert edits == [] and out.not_fixed == kept(MOUNTAIN, HILLS) and out.after.verdict.problems == []
    assert out.after.verdict.passed is (not sent) and asked.calls == {"look": 1}
    # Also what only the first look pointed at.
    edits, _, out = await fixed([STREET, MOUNTAIN, HILLS], found(), telling=False, **sent)
    assert edits == ["street_sign"] and out.not_fixed == kept(MOUNTAIN, HILLS) and out.after.verdict.problems == []


@pytest.mark.parametrize("kind", VIEW)
async def test_signs_change_beside_it_and_the_view_does_not(kind):
    view = ClueFinding(kind, None, PEAK)
    edits, asked, out = await fixed([STREET, view], found(view))
    assert edits == [f.kind for f in out.fixes] == ["street_sign"]
    assert out.not_fixed == kept(view)
    # The second round has nothing left that could change, so nothing is asked about it.
    assert asked.calls == {"look": 2, "plan": 1, "edit": 1} and out.stopped == "nothing_to_edit"


HOME = ClueFinding("house", None, Box(0.3, 0.1, 0.95, 0.8))  # 46%
HILL = ClueFinding("skyline", None, Box(0.02, 0.45, 0.2, 0.52))  # 1.3%


async def test_small_hills_and_trees_change_beside_a_house_if_the_photo_does_not_pass_with_them():
    assert Settings().edit_max_scene > max(area(HILL.box), area(PALMS.box))
    first, second = [STREET, HOME, HILL, PALMS], found(HOME, HILL, PALMS)
    edits, _, out = await fixed(first, second, found(HOME), telling=[HILL, PALMS])
    assert edits == ["street_sign", "skyline", "vegetation"] and out.not_fixed == kept(HOME)
    edits, _, out = await fixed(first, second, telling=False)
    assert edits == ["street_sign"] and out.after.verdict.passed and out.not_fixed == kept(HOME)


@pytest.mark.parametrize("large", [HILLS, MOUNTAIN, ClueFinding("vegetation", None, RIDGE)])
async def test_with_one_large_hill_wood_or_landmark_all_the_trees_and_hills_stay(large):
    far = ClueFinding("house", None, Box(0.7, 0.8, 0.76, 0.85))
    edits, asked, out = await fixed([HILL, STREET, PALMS, far, large], found(PALMS, HILL, far, large))
    assert edits == ["street_sign"] and asked.calls["edit"] == 1
    assert {n.kind for n in out.not_fixed} == {"skyline", "vegetation", "house", large.kind}
    assert len(out.not_fixed) == 4 and {n.reason for n in out.not_fixed} == {"part_of_the_scene"}


async def test_an_ornament_or_a_small_landmark_in_front_of_the_hills_still_changes():
    gnome = ClueFinding("yard_decor", None, Box(0.1, 0.8, 0.18, 0.9))
    dome = ClueFinding("landmark", None, Box(0.3, 0.35, 0.36, 0.44))
    edits, _, out = await fixed([HILLS, gnome, dome], found(HILLS))
    assert sorted(edits) == ["landmark", "yard_decor"] and out.not_fixed == kept(HILLS)


async def test_what_stays_is_settled_by_the_first_look():
    # The next look draws the hill a little smaller, or calls it something else. It is still the same hill.
    for again in (ClueFinding("skyline", None, Box(0.5, 0.5, 0.95, 0.7)), ClueFinding("landmark", None, RIDGE)):
        edits, _, out = await fixed([STREET, HILLS], found(again), found(again))
        assert edits == ["street_sign"] and out.not_fixed == kept(HILLS)
    # And if the hills only turn out to be large in the second look, the trees that were to change next stay too.
    first = ClueFinding("skyline", None, Box(0.5, 0.66, 0.6, 0.7))
    edits, asked, out = await fixed([STREET, first, PALMS], found(HILLS, PALMS), found(HILLS, PALMS))
    assert edits == ["street_sign"] and asked.calls["plan"] == 1
    assert [n.kind for n in out.not_fixed] == ["skyline", "vegetation"]


async def test_what_we_painted_ourselves_is_not_called_the_view():
    # The new trees are drawn a little larger than the old ones were. They can still get their second try.
    grown = ClueFinding("vegetation", None, Box(PALMS.box.x0, PALMS.box.y0, PALMS.box.x1, PALMS.box.y1 + 0.07))
    assert area(PALMS.box) < Settings().edit_max_scene < area(grown.box)
    edits, _, out = await fixed([PALMS], found(grown), found(grown), telling=[PALMS])
    assert edits == ["vegetation"] * 2 and "part_of_the_scene" not in [n.reason for n in out.not_fixed]
    # A wood that only the last look finds was there all along.
    edits, _, out = await fixed([PALMS], found(HILLS))
    assert edits == ["vegetation"] and out.not_fixed == kept(HILLS)


# A street corner like the owner's example of Dec 22, all boxes made up: Normal had replaced its palms and hills.
CORNER = [
    ClueFinding("street_sign", "EXAMPLE DR", Box(0.40, 0.20, 0.56, 0.25)),
    ClueFinding("street_sign", "SAMPLE LN", Box(0.44, 0.26, 0.60, 0.31)),
    ClueFinding("license_plate", "ABC 1234", Box(0.20, 0.72, 0.24, 0.74)),
    ClueFinding("license_plate", "XYZ 9876", Box(0.70, 0.74, 0.74, 0.76)),
    ClueFinding("road_marking", None, Box(0.30, 0.90, 0.50, 0.95)),
    ClueFinding("vegetation", None, Box(0.65, 0.20, 0.90, 0.42)),
    ClueFinding("vegetation", None, Box(0.05, 0.30, 0.15, 0.55)),  # 2.5%: below the line on its own
    ClueFinding("skyline", None, Box(0.00, 0.45, 0.35, 0.65)),
    ClueFinding("skyline", None, Box(0.85, 0.50, 0.95, 0.58)),  # 0.8%
]


@pytest.mark.parametrize("telling", [True, False])
@pytest.mark.parametrize("sent", [{}, *(sent for sent, _ in NO_SCORE)])
async def test_a_street_corner_gets_new_signs_and_plates_and_keeps_its_palms_and_hills(sent, telling):
    signs, view = CORNER[:5], CORNER[5:]
    edits, asked, out = await fixed(CORNER, found(*view), telling=telling, **sent)
    # The four signs share a picture. A second round would have nothing left to change, whatever the check says.
    assert sorted(edits) == sorted(c.kind for c in signs) and asked.calls == {"look": 2, "plan": 1, "edit": 2}
    assert {n.box for n in out.not_fixed} == {c.box for c in view}
    assert {n.reason for n in out.not_fixed} == {"part_of_the_scene"}
    assert out.after.verdict.passed is (not telling and not sent)


async def test_strong_changes_the_palms_and_the_hills_of_that_corner_too():
    edits, _, out = await fixed(CORNER, CLEAN, telling=False, level="strong")
    named = [kind for kind in edits if kind != "other"]  # the grid's
    assert sorted(named) == sorted(c.kind for c in CORNER) and out.not_fixed == []


@pytest.mark.parametrize("level", ["normal", "strong"])
async def test_the_app_hears_at_once_which_clues_stay(level):
    """They never get a "fixed", and would look stuck."""
    heard = []

    async def told(event):
        heard.append(event)

    _, _, out = await fixed(CORNER, CLEAN, telling=False, level=level, on_event=told)
    listed = heard[0]["clues"]
    assert heard[0]["type"] == "found" and [c["box"] for c in listed] == [c.box.as_list() for c in CORNER]
    stay = [c["box"] for c in listed if c.get("stays")]
    assert stay == [c.box.as_list() for c in CORNER[5:] if level == "normal"]
    assert sorted(stay) == sorted(n.box.as_list() for n in out.not_fixed)
    changed = [e["box"] for e in heard if e["type"] == "fixed"]
    assert not any(box in changed for box in stay)
    assert all(c.keys() <= {"kind", "box", "stays"} for c in listed)  # and never a word of what is on them


async def test_a_round_with_nothing_to_change_is_not_told_as_another_one():
    """The app says "still showing, changing more" when it hears of another round."""
    events = []

    async def told(event):
        events.append(event.get("kind", event["type"]))

    _, _, out = await fixed([STREET, HILLS], found(HILLS), on_event=told)
    assert events == ["found", "street_sign", "checking"] and not out.after.verdict.passed


async def test_a_sign_that_only_the_second_look_finds_still_changes():
    plate = ClueFinding("license_plate", "ABC 1234", Box(0.6, 0.85, 0.7, 0.9))
    edits, asked, out = await fixed([STREET, MOUNTAIN], found(MOUNTAIN, plate), found(MOUNTAIN))
    assert edits == ["street_sign", "license_plate"] and asked.calls["plan"] == 1
    assert [n.kind for n in out.not_fixed] == ["landmark"]


@pytest.mark.parametrize("level", ["strong", "max"])
@pytest.mark.parametrize("kind", VIEW)
async def test_strong_and_max_change_the_view(kind, level):
    edits, _, out = await fixed([ClueFinding(kind, None, PEAK)], CLEAN, telling=False, level=level)
    assert edits[0] == kind and out.not_fixed == []
    # Nor do they ever say that they left it in.
    _, _, out = await fixed([MOUNTAIN], found(MOUNTAIN, HILLS), level=level)
    assert not out.after.verdict.passed and "part_of_the_scene" not in [n.reason for n in out.not_fixed]


@pytest.mark.parametrize("kind", ["tower", "road_marking", "reflection"])
async def test_pylons_and_road_paint_are_not_the_view(kind):
    # A pylon's box holds all its wires, so it can be large, and without them it's still the same photo.
    edits, _, _ = await fixed([ClueFinding(kind, None, RIDGE)], CLEAN, telling=False)
    assert edits == [kind]


@pytest.mark.parametrize("kind", ["yard_decor", "other", "tower"])
async def test_nor_is_anything_with_words_on_it(kind):
    edits, _, out = await fixed([ClueFinding(kind, "EXAMPLE TOWN", RIDGE)], CLEAN, telling=False)
    assert edits == [kind] and out.after.verdict.passed


@pytest.mark.parametrize(("kind", "words", "sign"), [("house", "4821", "house_number"), ("landmark", "EXAMPLE HALL", "business_name")])
async def test_words_on_something_that_stays_are_a_clue_of_their_own(kind, words, sign):
    class Reads:
        def find(self, rgb):
            return [Region(sign, Box(0.2, 0.4, 0.3, 0.45), words)]

    whole = ClueFinding(kind, words, PEAK)
    edits, _, out = await fixed([whole], CLEAN, telling=False, finders=[Reads()])
    assert edits[0] == sign and kind not in edits


async def test_where_the_line_is_and_how_to_move_it():
    small, large = Box(0.4, 0.3, 0.5, 0.59), Box(0.4, 0.3, 0.5, 0.61)
    for box, edited in ((small, ["landmark"]), (large, [])):
        edits, _, _ = await fixed([ClueFinding("landmark", None, box)], CLEAN)
        assert edits == edited
    # As it was until Dec 22: a landmark goes at once, hills and unnamed parts of the photo if it doesn't pass.
    before = {"edit_max_scene": 0.35, "edit_grid": 0}
    edits, _, _ = await fixed([MOUNTAIN, HILLS], CLEAN, settings=before, telling=[HILLS])
    assert edits == ["landmark", "skyline"]


def test_the_grid_is_only_shown_where_a_tile_could_change():
    s = Settings(providers="fake")
    assert [LEVELS[name].tiles(s) for name in ("normal", "strong", "max")] == [0, 4, 4]
    wide = Settings(providers="fake", edit_max_scene=0.35)
    assert LEVELS["normal"].tiles(wide) == wide.edit_grid == 3
    assert LEVELS["normal"].tiles(Settings(providers="fake", edit_max_scene=1.0, edit_grid=0)) == 0


async def test_a_planner_is_asked_again_only_about_what_it_decides():
    # A part of the photo that isn't a sign changes only if it gives something away, and that is the planner's to say.
    gnome = ClueFinding("yard_decor", None, Box(0.8, 0.8, 0.9, 0.9))
    asked = Asked([STREET], found(gnome), CLEAN, scorer=Tells(gnome), planner=Stubborn())
    out = await asked.fix()
    assert asked.calls["plan"] == 2 and [f.kind for f in out.fixes] == ["street_sign"]


@pytest.mark.parametrize("stream", ["false", "true"])
def test_the_answer_says_that_it_was_left_in_and_is_no_pass(stream):
    asked = Asked([MOUNTAIN], scorer=Tells(), planner=Changes(), editor=Watched())
    client = TestClient(create_app(asked.loop.settings, asked.check, asked.loop))
    r = post(client, make_jpeg(seed=40), stream=stream)
    body = json.loads(r.text.splitlines()[-1])
    assert body["not_fixed"] == [{"kind": "landmark", "box": PEAK.as_list(), "reason": "part_of_the_scene"}]
    assert body["fixes"] == [] and body["after"]["passed"] is False
