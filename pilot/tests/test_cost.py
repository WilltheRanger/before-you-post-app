"""How many paid calls a photo takes, and that none is made for nothing.

An image edit costs about twenty times what a look does, so most of this is about edits. The whole
photos at the top are drawings, and a made-up Gemini answers from what is in them
(scripts/cost_of_a_fix.py). Nothing goes online.
"""

import random
from collections import Counter
from types import SimpleNamespace

import pytest

from byp.config import Settings
from byp.fix.edit_loop import LEVELS, MAX_TRIES, EditLoop
from byp.geo import Band
from byp.images import Box
from byp.pipeline import CheckPipeline
from byp.providers.base import AttackResult, ClueFinding, Status
from byp.providers.editor import EditResult, FakeEditor
from byp.providers.fake import FakeOsm, FakeScorer
from byp.providers.planner import EditStep, FakePlanner, Plan
from byp.providers.spotter import FakeSpotter
from byp.rules import NO_CHECKS_LEFT
from scripts.cost_of_a_fix import DRAWINGS, cost_of

from .conftest import make_jpeg
from .test_edit_loop import LAT, LON, SequenceAttacker
from .test_metadata import tagged_photo
from .test_weekly import ELSEWHERE, HERE, Allowance, Scorer

SIGN, TREES, HILLS = Box(0.1, 0.1, 0.35, 0.2), Box(0.5, 0.1, 0.9, 0.4), Box(0.05, 0.5, 0.45, 0.8)
CLEAN = AttackResult(Status.OK)
PALMS = ClueFinding("vegetation", None, TREES)
STREET = ClueFinding("street_sign", "EXAMPLE ST", SIGN)


# --- whole photos -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "level", "edits", "checks", "passed"),
    [
        ("nothing to fix", "normal", 0, 1, True),
        ("one house number", "normal", 1, 2, True),
        ("front porch", "normal", 4, 2, True),  # four signs and plates on three pictures, the scenery on one
        # Nothing helps: no picture is painted a third time in the hope that it will.
        ("shy image model", "normal", 4, 3, False),
        ("never passes", "max", 4, 3, False),
    ],
)
async def test_what_a_photo_takes(name, level, edits, checks, passed):
    bill = await cost_of(DRAWINGS[name], level)
    assert bill.edits == edits and bill.outcome.after.verdict.passed is passed
    # A check is five looks and one question. The one before the fix shares its looks with the fix.
    assert (bill.calls["look"], bill.calls["decision"]) == (5 * checks, checks)
    assert bill.calls["plan"] <= checks and bill.calls["proofread"] <= 1
    # What the server says a photo cost is what it was billed.
    assert bill.outcome.cost_usd == pytest.approx(bill.usd)


async def test_signs_on_one_sheet_and_looks_in_one_request_cost_less():
    now = await cost_of(DRAWINGS["front porch"])
    cheaper = await cost_of(DRAWINGS["front porch"], edit_sheet=True, looks_together=True, edit_thinking="minimal")
    assert cheaper.outcome.after.verdict.passed and cheaper.usd < 0.75 * now.usd
    assert (cheaper.edits, cheaper.calls["look"]) == (2, 2)
    assert {(f.kind, f.action) for f in cheaper.outcome.fixes} == {(f.kind, f.action) for f in now.outcome.fixes}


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

    async def fix(self, img: bytes | None = None, **kw):
        out = await self.loop.run(img or make_jpeg(seed=40), lat=LAT, lon=LON, **kw)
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
            return [SimpleNamespace(kind="street_sign", box=SIGN, text="EXAMPLE ST", conf=0.9)]

    asked = Asked([], finders=[Reads()])
    out = await asked.fix()
    assert asked.calls["edit"] >= 1 and [f.kind for f in out.fixes] == ["street_sign"]


async def test_a_look_that_failed_is_not_a_photo_without_clues():
    asked = Asked(FakeSpotter([], Status.ERROR), AttackResult(Status.ERROR))
    out = await asked.fix()
    assert not out.after.verdict.passed and out.after.verdict.band is Band.UNKNOWN
    assert len(asked.photos) > 1  # looked at again, on the photo that goes back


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
    assert here == elsewhere and here[1] == [NO_CHECKS_LEFT]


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


# --- scenery only if it has to change (off unless BYP_SCENERY_LAST) ----------------------


async def scenery_last(*after, scorer=None, first=(STREET, PALMS), **kw):
    ed = Watched()
    asked = Asked(first, *after, scorer=scorer, editor=ed, scenery_last=True)
    return ed.asked, await asked.fix(**kw)


async def test_trees_stay_when_the_photo_passes_without_its_signs():
    edits, out = await scenery_last(CLEAN)
    assert out.after.verdict.passed and out.rounds == 1 and edits == [[("street_sign", False)]]
    # As the server is set up today, both change at once.
    asked = Asked([STREET, PALMS], CLEAN)
    assert {f.kind for f in (await asked.fix()).fixes} == {"street_sign", "vegetation"}


async def test_trees_change_after_all_when_it_does_not_pass():
    edits, out = await scenery_last(FITS, CLEAN, scorer=Scorer(HERE))
    assert edits[:2] == [[("street_sign", False)], [("vegetation", False)]] and out.rounds >= 2


async def test_scenery_does_not_wait_when_there_is_nothing_else_or_for_strong():
    edits, _ = await scenery_last(CLEAN, first=[PALMS], scorer=Scorer(HERE))
    assert edits[0] == [("vegetation", False)]
    edits, _ = await scenery_last(CLEAN, level="strong")
    assert sorted(sum(edits, [])) == [("street_sign", False), ("vegetation", False)]
