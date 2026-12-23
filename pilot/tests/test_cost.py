"""How many paid calls a photo takes, and that none is made for nothing.

An image edit costs about twenty times what a look does, so most of this is about edits. The whole
photos at the top are drawings, and a made-up Gemini answers from what is in them
(scripts/cost_of_a_fix.py). Nothing goes online.
"""

import io
import random
from collections import Counter
from dataclasses import replace

import numpy as np
import pytest
from PIL import Image

from byp.config import Settings
from byp.fix.edit_loop import LEVELS, MAX_TRIES, EditLoop
from byp.fix.regions import Region
from byp.geo import Band
from byp.images import Box
from byp.pipeline import CheckPipeline
from byp.providers.base import AttackResult, ClueFinding, Status
from byp.providers.editor import EditResult, FakeEditor
from byp.providers.fake import FakeOsm, FakeScorer
from byp.providers.planner import EditStep, FakePlanner, Plan
from byp.providers.spotter import FakeSpotter
from byp.rules import NO_CHECKS_LEFT
from scripts.cost_of_a_fix import DRAWINGS, YARD, cost_of

from .conftest import make_jpeg
from .test_edit_loop import LAT, LON, SequenceAttacker
from .test_metadata import tagged_photo
from .test_weekly import ELSEWHERE, HERE, Allowance, Scorer

# The trees and hills are small enough for Normal to change them. What it does with a view: test_view.py.
SIGN, TREES, HILLS = Box(0.1, 0.1, 0.35, 0.2), Box(0.7, 0.2, 0.85, 0.35), Box(0.05, 0.5, 0.25, 0.6)
CLEAN = AttackResult(Status.OK)
PALMS = ClueFinding("vegetation", None, TREES)
STREET = ClueFinding("street_sign", "EXAMPLE ST", SIGN)


# --- whole photos -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "level", "edits", "checks", "asked", "passed"),
    [
        ("nothing to fix", "normal", 0, 1, 0, True),
        ("one house number", "normal", 1, 2, 0, True),
        ("front porch", "normal", 2, 2, 0, True),  # four signs and plates on one picture, the ornament on another
        ("porch with palms", "normal", 2, 2, 0, False),  # its trees give the town away, and Normal leaves them in
        ("porch with palms", "strong", 2, 2, 0, True),
        ("busy street", "normal", 2, 2, 0, False),
        ("busy street", "strong", 4, 3, 0, False),  # docs/environment.md counts with these two for a judging day
        ("house with trees", "normal", 1, 2, 0, True),  # both signs on one picture, and none of the trees
        ("house with towers", "normal", 2, 3, 1, True),  # small and far off: they change if it doesn't pass with them
        ("unusual house", "normal", 1, 2, 1, False),  # there they'd change for nothing: the house gives the town away
        ("famous mountain", "normal", 0, 1, 0, False),
        ("famous mountain", "strong", 1, 2, 0, True),
        # It leaves the trees as they are until it is asked again, which happens before the photo is checked.
        ("shy image model", "strong", 3, 2, 0, True),
        # Nothing helps: no picture is painted a third time in the hope that it will.
        ("never passes", "strong", 3, 3, 0, False),
        ("never passes", "max", 3, 3, 0, False),
    ],
)
async def test_what_a_photo_takes(name, level, edits, checks, asked, passed):
    bill = await cost_of(DRAWINGS[name], level)
    assert bill.edits == edits and bill.outcome.after.verdict.passed is passed
    # A check is five looks and one question. The one before the fix shares its looks with the fix. ``asked``: how
    # often Decisions was also shown what would be left of the photo (test_view_tells.py).
    assert (bill.calls["look"], bill.calls["decision"]) == (5 * checks, checks + asked)
    # The lettering is read once. A name that the image model chose is looked for on the original, too.
    assert bill.calls["plan"] <= checks and bill.calls["proofread"] <= 1 + (YARD in DRAWINGS[name].things)
    # What the server says a photo cost is what it was billed.
    assert bill.outcome.cost_usd == pytest.approx(bill.usd)


async def test_one_picture_for_signs_far_apart_and_little_thinking_cost_half():
    now = await cost_of(DRAWINGS["front porch"])
    before = await cost_of(DRAWINGS["front porch"], edit_sheet=False, edit_thinking="")
    assert (now.edits, before.edits) == (2, 4) and now.usd < 0.55 * before.usd
    assert {(f.kind, f.action) for f in now.outcome.fixes} == {(f.kind, f.action) for f in before.outcome.fixes}


# --- a photo that is already fine -----------------------------------------------------


class Asked:
    """Counts what each model was asked, and remembers the photos that were checked."""

    def __init__(self, first, *after, scorer=None, finders=(), planner=None, editor=None, **overrides):
        s = Settings(providers="fake", **overrides)
        self.calls = Counter()
        self.scorer = scorer or FakeScorer(0.0)
        self.spotter = first if isinstance(first, FakeSpotter) else FakeSpotter(list(first))
        self.attacker = SequenceAttacker(list(after) or [CLEAN])
        self.check = CheckPipeline(settings=s, attacker=self.attacker, scorer=self.scorer, osm=FakeOsm(set()))
        self.photos, run = [], self.check.run

        async def noted(data, **kw):
            self.photos.append(data)
            return await run(data, **kw)

        self.check.run = noted
        planner, editor = planner or FakePlanner(), editor or FakeEditor()
        self.loop = EditLoop(
            settings=s,
            check=self.check,
            planner=self._counting(planner, "plan"),
            editor=self._counting(editor, "edit"),
            spotter=self.spotter,
            finders=list(finders),
            rng=random.Random(1),
        )

    def _counting(self, model, name):
        real = getattr(model, name)

        async def counted(*args, **kw):
            self.calls[name] += 1
            return await real(*args, **kw)

        setattr(model, name, counted)
        return model

    async def fix(self, img: bytes | None = None, lat=LAT, lon=LON, **kw):
        out = await self.loop.run(img or make_jpeg(seed=40), lat=lat, lon=lon, **kw)
        self.calls["look"] = self.spotter.calls + self.attacker.calls
        return out


@pytest.mark.parametrize("compare", [True, False])
@pytest.mark.parametrize("seen", [[], [PALMS], [ClueFinding("other", "STOP", SIGN)]])
async def test_a_photo_that_is_fine_goes_back_as_it_came(seen, compare):
    asked = Asked(seen)
    out = await asked.fix(compare=compare)
    assert out.after.verdict.passed and out.after.verdict.band is Band.FAR
    assert (out.fixes, out.rounds, out.stopped) == ([], 0, "")
    assert asked.calls == {"look": 1}  # the first look is the check's look as well
    # The very bytes that were checked are the ones handed back.
    assert asked.photos == [out.photo]
    assert (out.before is not None) is compare


@pytest.mark.parametrize("level", ["strong", "max"])
async def test_strong_and_max_change_the_scene_even_when_it_is_fine(level):
    asked = Asked([PALMS])
    out = await asked.fix(level=level)
    assert asked.calls["plan"] == asked.calls["edit"] == 1 and [f.kind for f in out.fixes] == ["vegetation"]


@pytest.mark.parametrize(
    "clue",
    [
        STREET,
        ClueFinding("street_sign", None, SIGN),  # a sign nobody could read is still a sign
        ClueFinding("license_plate", None, SIGN),
        ClueFinding("qr_code", None, SIGN),
        ClueFinding("other", "Example Bakery", SIGN),
    ],
)
async def test_a_sign_a_code_or_any_writing_is_changed_whatever_the_check_would_say(clue):
    asked = Asked([clue])
    out = await asked.fix()
    assert asked.calls["edit"] == 1 and len(out.fixes) == 1


async def test_what_our_own_finders_read_counts_as_well():
    class Reads:
        def find(self, rgb):
            return [Region("street_sign", SIGN, "EXAMPLE ST")]

    asked = Asked([], finders=[Reads()])
    out = await asked.fix()
    assert asked.calls["edit"] >= 1 and [f.kind for f in out.fixes] == ["street_sign"]


async def test_after_a_look_that_failed_the_clues_come_from_the_check():
    ed = Watched()
    asked = Asked(FakeSpotter([], Status.ERROR), AttackResult(Status.OK, clues=[STREET]), CLEAN, editor=ed)
    out = await asked.fix()
    assert ed.asked == [[("street_sign", False)]] and out.after.verdict.passed and out.stopped == ""


async def test_a_look_that_failed_is_not_a_photo_without_clues():
    asked = Asked(FakeSpotter([], Status.ERROR), AttackResult(Status.ERROR))
    out = await asked.fix()
    assert not out.after.verdict.passed and out.after.verdict.band is Band.UNKNOWN
    assert len(asked.photos) > 1  # looked at again, on the photo that goes back


async def test_only_what_gave_no_answer_is_asked_again():
    class Hiccup(FakeScorer):
        asked = 0

        async def score(self, *a, **k):
            self.asked += 1
            out = await super().score(*a, **k)
            out.status = Status.ERROR if self.asked == 1 else out.status
            return out

    asked = Asked([STREET], scorer=Hiccup(0.0))
    out = await asked.fix()
    # The first look and one at the photo that goes back. Looking is most of what a check costs.
    assert out.after.verdict.passed and (asked.scorer.asked, asked.calls["look"]) == (2, 2)


async def test_gps_in_the_file_still_counts_against_the_original():
    asked = Asked([])
    out = await asked.fix(tagged_photo(color=(30, 30, 220)), compare=True)
    assert (out.before.verdict.band, out.before.verdict.reasons) == (Band.BLOCK, ["gps_in_file"])
    assert out.after.verdict.passed and asked.calls["edit"] == 0


async def test_going_back_untouched_uses_a_weekly_result():
    # Otherwise "nothing to change here" would say for free that the photo doesn't fit the place.
    async def sent(fits, left):
        have, events = Allowance(left), []

        async def on_event(ev):
            events.append(ev["type"])

        asked = Asked([PALMS], scorer=Scorer(fits))
        out = await asked.fix(claim=have, compare=True, on_event=on_event)
        return have.asked, out.after.verdict.reasons, out.before, [f.kind for f in out.fixes], events

    fine, fits = await sent(ELSEWHERE, 1), await sent(HERE, 1)
    assert (fine[0], fine[1], fine[3]) == (1, [], []) and (fits[0], fits[3]) == (1, ["vegetation"])
    # Without a result left, nothing that happens tells the two apart.
    here, elsewhere = await sent(HERE, 0), await sent(ELSEWHERE, 0)
    assert here == elsewhere and here[1] == [NO_CHECKS_LEFT] and here[3] == []


# --- no edit is bought twice -------------------------------------------------------------


class Stubborn(FakePlanner):
    """Wants the same parts changed every round."""

    def __init__(self, *steps):
        self.steps = steps

    async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
        return Plan(Status.OK, [EditStep(kind, box, action, 1.0) for kind, box, action in self.steps])


class Watched(FakeEditor):
    """Notes what each edit was for, and whether it was asked to try harder. ``shows``: how much it changes."""

    def __init__(self, usd: float = 0.0, shows: bool = True):
        super().__init__()
        self.usd, self.shows, self.asked = usd, shows, []

    async def edit(self, rgb, edits, decoy, letters=()):
        self.asked.append([(e.kind, e.firm) for e in edits] + [(x.kind, False) for x in letters])
        if self.shows:
            out = rgb.copy()
            for e in edits:
                x0, y0, x1, y1 = e.box.to_pixels(rgb.shape[1], rgb.shape[0])
                out[y0:y1, x0:x1] = 255 - out[y0:y1, x0:x1]
            rgb = out
        return EditResult(Status.OK, rgb, cost_usd=self.usd)


def is_covered(jpeg: bytes, box: Box) -> bool:
    """Whether this part of a picture is plain grey: on the copy that shows Decisions what a fix leaves in."""
    rgb = np.asarray(Image.open(io.BytesIO(jpeg)).convert("RGB")).astype(int)
    x0, y0, x1, y1 = box.to_pixels(rgb.shape[1], rgb.shape[0])
    return bool((abs(rgb[y0:y1, x0:x1] - 128) <= 3).all())


class Tells(FakeScorer):
    """The town can be found by these parts of the photo, whatever they turn into. Only with all of them covered can
    it not. Without any parts it can always be found."""

    def __init__(self, *clues: ClueFinding, sure: float = 0.9):
        super().__init__(0.0)
        self.boxes, self.sure = [c.box for c in clues], sure

    async def score(self, image_jpeg, **kw):
        out = await super().score(image_jpeg, **kw)
        if not self.boxes or not all(is_covered(image_jpeg, b) for b in self.boxes):
            out.checklist["searchable_town"] = self.sure
        return out


FITS = AttackResult(Status.OK, clues=[PALMS])


async def test_scenery_is_repainted_twice_at_most():
    ed = Watched()
    asked = Asked([PALMS], FITS, scorer=Scorer(HERE), planner=Stubborn(("vegetation", TREES, "swap")), editor=ed)
    out = await asked.fix(level="max")
    assert ed.asked == [[("vegetation", False)]] * MAX_TRIES
    assert out.stopped == "nothing_to_edit" and not out.after.verdict.passed


async def test_scenery_that_barely_changed_gets_one_firmer_try_in_all():
    ed = Watched(shows=False)
    # An ornament has to go, whatever place the photo is made to look like.
    gnome = ClueFinding("yard_decor", None, HILLS)
    asked = Asked([gnome], AttackResult(Status.OK, clues=[gnome]), scorer=Scorer(HERE), editor=ed)
    asked.loop.planner = Stubborn(("yard_decor", HILLS, "remove"))
    out = await asked.fix()
    assert ed.asked == [[("yard_decor", False)], [("yard_decor", True)]] and out.stopped == "nothing_to_edit"


def left(out):
    return [(n.kind, n.reason) for n in out.not_fixed]


async def test_what_comes_back_as_it_was_is_no_fix():
    """In a test photo of Dec 23 an arena was said to be cleared. It looked the same before and after, and an AI still
    knew it."""
    heard = []

    async def listen(event):
        heard.append(event["type"])

    still = AttackResult(Status.OK, clues=[PALMS])
    out = await Asked([PALMS], still, scorer=Scorer(HERE), editor=Watched(shows=False)).fix(level="strong", on_event=listen)
    assert (out.fixes, left(out)) == ([], [("vegetation", "still_found")]) and "fixed" not in heard
    # The app says so beside a pass, too: another AI may get further with it.
    out = await Asked([PALMS], CLEAN, editor=Watched(shows=False)).fix(level="strong")
    assert out.after.verdict.passed and (out.fixes, left(out)) == ([], [("vegetation", "still_found")])


async def test_a_later_try_that_changes_nothing_takes_no_fix_back():
    class Once(Watched):
        async def edit(self, *args, **kw):
            self.shows = not self.asked
            return await super().edit(*args, **kw)

    ed = Once()
    planner = Stubborn(("vegetation", TREES, "swap"))
    out = await Asked([PALMS], FITS, scorer=Scorer(HERE), planner=planner, editor=ed).fix(level="max")
    assert len(ed.asked) > 1 and [f.kind for f in out.fixes] == ["vegetation"]


@pytest.mark.parametrize("shows", [True, False])
async def test_a_tile_that_nobody_named_is_only_mentioned_if_it_changed(shows):
    class Tiles(FakePlanner):
        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            return Plan(Status.OK, [EditStep("other", HILLS, "swap", 1.0, unnamed=True)])

    out = await Asked([PALMS], CLEAN, planner=Tiles(), editor=Watched(shows=shows)).fix(level="strong")
    assert sorted(f.kind for f in out.fixes) == ["other", "vegetation"] * shows
    assert left(out) == [("vegetation", "still_found")] * (not shows)


@pytest.mark.parametrize(
    ("wide", "high", "changed"),
    [
        (1.0, 0.03, True),  # a wire right across it
        (0.5, 0.5, True),
        (0.27, 0.14, False),  # a stain is gone, and the wall is still that wall
        (0.1, 0.1, False),
    ],
)
async def test_a_stain_less_is_no_other_wall(wide, high, changed):
    wall = ClueFinding("landmark", None, Box(0.2, 0.3, 0.8, 0.8))

    class Blots(Watched):
        async def edit(self, rgb, edits, decoy, letters=()):
            part = []
            for e in edits:
                x0, y0, x1, y1 = e.box.as_list()
                part.append(replace(e, box=Box(x0, y0, x0 + wide * (x1 - x0), y0 + high * (y1 - y0))))
            return await super().edit(rgb, part, decoy, letters)

    ed = Blots()
    out = await Asked([wall], CLEAN, editor=ed).fix(level="strong")
    assert [f.kind for f in out.fixes] == ["landmark"] * changed
    assert ed.asked == [[("landmark", False)]] + [[("landmark", True)]] * (not changed)


async def test_a_code_is_taken_off_however_often_it_comes_back():
    code = ClueFinding("qr_code", None, SIGN)
    ed = Watched()
    asked = Asked([code], AttackResult(Status.OK, clues=[ClueFinding("qr_code", "x", SIGN)]), editor=ed)
    out = await asked.fix()
    assert ed.asked == [[("qr_code", False)]] * 3 and "readable_code" in out.after.verdict.reasons


@pytest.mark.parametrize(("level", "rounds"), [("normal", 1), ("max", 2)])
async def test_past_its_share_of_the_day_a_photo_goes_back_with_the_verdict_it_has(level, rounds):
    ed = Watched(usd=0.3)
    parts = [("qr_code", SIGN, "remove")]
    code = AttackResult(Status.OK, clues=[ClueFinding("qr_code", "x", SIGN)])
    asked = Asked(code.clues, code, planner=Stubborn(*parts), editor=ed, fix_max_usd=0.25)
    out = await asked.fix(level=level)
    assert (out.rounds, out.stopped) == (rounds, "photo_budget") and LEVELS["max"].money == 2
    assert not out.after.verdict.passed and out.after.verdict.reasons == ["readable_code"]
    # 0 leaves only the day's limit.
    asked = Asked(code.clues, code, planner=Stubborn(*parts), editor=Watched(usd=0.3), fix_max_usd=0)
    assert (await asked.fix(level=level)).rounds == 1 + (LEVELS[level].extra_rounds or 2)


@pytest.mark.parametrize(("seconds", "rounds", "stopped"), [(0.001, 1, "photo_time"), (60, 3, ""), (0, 3, "")])
async def test_a_fix_that_takes_too_long_goes_back_with_the_verdict_it_has(seconds, rounds, stopped):
    # The server is cut off after ten minutes, and then nothing comes back for all that was paid.
    code = AttackResult(Status.OK, clues=[ClueFinding("qr_code", "x", SIGN)])
    planner = Stubborn(("qr_code", SIGN, "remove"))
    out = await Asked(code.clues, code, planner=planner, editor=Watched(), fix_max_s=seconds).fix()
    assert (out.rounds, out.stopped, len(out.fixes)) == (rounds, stopped, 1)
    assert not out.after.verdict.passed and out.after.verdict.reasons == ["readable_code"]


# --- trees, hills and houses on Normal (owner, Dec 21) --------------------------------------


async def scenery(*after, first=(STREET, PALMS), scorer=None, planner=None, settings=None, **kw):
    """What each edit was for, in order, and the outcome."""
    ed = Watched()
    asked = Asked(first, *after, scorer=scorer, planner=planner, editor=ed, **(settings or {}))
    out = await asked.fix(**kw)
    return [kind for call in ed.asked for kind, _ in call], out


BOTH = ["street_sign", "vegetation"]


async def test_trees_stay_in_a_photo_that_passes_with_them():
    edits, out = await scenery(CLEAN)
    assert out.after.verdict.passed and (out.rounds, out.not_fixed) == (1, [])
    assert edits == [f.kind for f in out.fixes] == ["street_sign"]


@pytest.mark.parametrize("again", [FITS, CLEAN])  # also when the second look doesn't mention them any more
async def test_trees_change_in_the_second_round_of_a_photo_that_does_not_pass(again):
    edits, out = await scenery(again, CLEAN, scorer=Scorer(HERE))
    assert edits == BOTH and not out.after.verdict.passed


async def test_a_check_without_an_answer_is_not_a_pass():
    edits, out = await scenery(AttackResult(Status.ERROR))
    assert edits == BOTH and (out.rounds, out.stopped) == (2, "attacker_error")
    edits, out = await scenery(CLEAN, scorer=Scorer(ELSEWHERE, failures=2))
    assert edits == BOTH and out.after.verdict.passed  # the check after the second round did answer


NO_SCORE = [({"lat": None, "lon": None}, "no_location"), ({"claim": Allowance(0)}, NO_CHECKS_LEFT)]


@pytest.mark.parametrize(("sent", "why"), NO_SCORE)
@pytest.mark.parametrize("fits", [HERE, ELSEWHERE])  # whether it fits the place shows in nothing that happens
async def test_trees_stay_in_a_photo_without_a_score_if_nothing_is_left_to_search_for(sent, why, fits):
    edits, out = await scenery(CLEAN, scorer=Scorer(fits), **sent)
    assert edits == ["street_sign"] and out.after.verdict.reasons == [why]
    asked = Asked([PALMS], scorer=Scorer(fits))
    out = await asked.fix(**sent)
    assert out.after.verdict.reasons == [why] and asked.photos == [out.photo] and asked.calls == {"look": 1}


@pytest.mark.parametrize(("sent", "why"), NO_SCORE)
async def test_trees_change_in_a_photo_without_a_score_that_can_still_be_searched_for(sent, why):
    edits, out = await scenery(CLEAN, scorer=Tells(PALMS), **sent)
    assert edits == BOTH and out.after.verdict.reasons == [why, "searchable_town"]
    edits, _ = await scenery(CLEAN, first=[PALMS], scorer=Tells(PALMS), **sent)
    assert edits == ["vegetation"]


async def test_trees_do_not_wait_for_a_round_that_will_not_come_or_on_strong():
    for kw in ({"settings": {"fix_extra_rounds": 0}}, {"settings": {"scenery_last": False}}, {"level": "strong"}):
        edits, out = await scenery(CLEAN, **kw)
        assert sorted(edits) == BOTH and out.rounds == 1
    edits, _ = await scenery(CLEAN, first=[PALMS], settings={"scenery_last": False})
    assert edits == ["vegetation"]


@pytest.mark.parametrize("kind", ["yard_decor", "tower", "landmark"])
async def test_an_ornament_a_tower_or_a_landmark_never_stays_for_that(kind):
    thing = ClueFinding(kind, None, HILLS)
    assert (await scenery(CLEAN, first=[thing]))[0] == [kind]
    edits, out = await scenery(CLEAN, first=[STREET, PALMS, thing])
    assert sorted(edits) == sorted(["street_sign", kind]) and out.after.verdict.passed


@pytest.mark.parametrize("compare", [True, False])
async def test_a_photo_that_no_edit_reached_is_not_looked_at_twice(compare):
    # Decisions has nothing against the tower, so it stays.
    asked = Asked([ClueFinding("tower", None, HILLS)], planner=Stubborn())
    out = await asked.fix(compare=compare)
    assert out.after.verdict.passed and out.stopped == "nothing_to_edit" and asked.photos == [out.photo]
    assert asked.calls == {"look": 1, "plan": 1}


@pytest.mark.parametrize("compare", [True, False])
async def test_when_only_trees_are_left_to_change_the_photo_is_checked_as_it_came(compare):
    first = [ClueFinding("tower", None, HILLS), PALMS]
    asked = Asked(first, planner=Stubborn(("vegetation", TREES, "swap")))
    out = await asked.fix(compare=compare)
    assert out.after.verdict.passed and out.fixes == [] and asked.photos == [out.photo]
    assert asked.calls == {"look": 1, "plan": 1}
    edits, out = await scenery(FITS, first=first, scorer=Scorer(HERE), planner=Stubborn(("vegetation", TREES, "swap")))
    assert edits == ["vegetation"] * MAX_TRIES
