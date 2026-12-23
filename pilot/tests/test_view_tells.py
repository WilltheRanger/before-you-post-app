"""No picture is bought for the scene where it can't get the photo past the check.

Normal keeps the view. Once what it leaves in gives the town away, only what can be read changes, and the rest is for
Strong. Whether it does, Decisions says about a copy on which everything is covered that would change. Strong changes
the scene in two rounds, and what can be read in every round."""

import numpy as np
import pytest

from byp.fix.edit_loop import LEVELS, VIEW_TELLS
from byp.fix.layers import covered
from byp.images import Box
from byp.providers.base import AttackResult, ClueFinding, ScoreResult, Status
from byp.rules import view_tells

from .test_cost import BOTH, CLEAN, FITS, NO_SCORE, PALMS, STREET, TREES, Asked, Tells, Watched, is_covered, scenery
from .test_searchable import rule, score
from .test_view import Changes, found
from .test_weekly import Allowance

PLATE = ClueFinding("license_plate", "ABC 1234", Box(0.6, 0.85, 0.7, 0.9))


# --- the rule ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("town", "spot", "tells"),
    [(0.9, 0.1, True), (0.6, 0.0, True), (0.1, 0.65, True), (0.59, 0.59, False), (0.5, 0.0, False), (0.0, 0.0, False)],
)
def test_a_view_tells_if_decisions_is_sure_enough_that_the_town_can_be_found(town, spot, tells):
    said = score(town=town, spot=spot)
    assert view_tells(said, 0.6) is tells
    # What this gives up on would never have passed. A close call isn't given up on.
    assert not tells or "searchable_town" in rule(said).reasons


def test_no_answer_never_gives_a_photo_up():
    sure = {"searchable_town": 0.9, "searchable_spot": 0.9}
    assert view_tells(ScoreResult(Status.OK, checklist=sure), 0.6)
    for status in (Status.ERROR, Status.REFUSED, Status.BLOCKED):
        assert not view_tells(ScoreResult(status, checklist=sure), 0.6)
    for missing in sure:
        assert not view_tells(ScoreResult(Status.OK, checklist={q: p for q, p in sure.items() if q != missing}), 0.6)
    assert not view_tells(None, 0.6) and not view_tells(ScoreResult(Status.OK, checklist=sure), 0)


# --- the copy that is asked about ----------------------------------------------------------


def test_the_copy_has_each_part_covered_as_far_as_a_patch_reaches_and_nothing_else():
    photo = np.random.default_rng(0).integers(0, 90, (300, 400, 3), np.uint8)
    was, part = photo.copy(), Box(0.25, 0.2, 0.5, 0.4)
    copy = covered(photo, [part, Box(0.9, 0.9, 1.0, 1.0)])
    assert (photo == was).all() and (copy[60:120, 100:200] == 128).all() and (copy[-30:, -40:] == 128).all()
    grey = (copy == 128).all(axis=2)
    assert (copy[~grey] == photo[~grey]).all() and 0.06 < grey.mean() < 0.2
    assert not grey[:, 230:330].any() and (covered(photo, []) == photo).all()


class Notes(Tells):
    """Remembers each picture and what came with it."""

    def __init__(self, *clues, **kw):
        super().__init__(*clues, **kw)
        self.asked = []

    async def score(self, image_jpeg, **kw):
        self.asked.append((image_jpeg, kw))
        return await super().score(image_jpeg, **kw)


async def test_decisions_is_asked_about_no_place_and_nobody_else_sees_the_copy():
    notes, have = Notes(), Allowance(1)
    asked = Asked([STREET, PALMS], FITS, scorer=notes, planner=Changes(), editor=Watched())
    out = await asked.fix(claim=have, compare=True)
    copies = [(picture, kw) for picture, kw in notes.asked if is_covered(picture, TREES)]
    assert len(copies) == 1 and len(notes.asked) == 3
    _, kw = copies[0]
    assert (kw["towns"], kw["true_town"], kw["streets"], kw["true_street"], kw["ocr_texts"]) == ([], None, [], None, [])
    # So it uses up none of the photo's weekly results, and it is neither checked nor handed back.
    assert have.asked == 1 and not any(is_covered(p, TREES) for p in [*asked.photos, out.photo])


# --- Normal ----------------------------------------------------------------------------------


@pytest.mark.parametrize("sent", [{}, *(sent for sent, _ in NO_SCORE)])
async def test_trees_stay_if_the_town_can_be_found_without_them(sent):
    edits, out = await scenery(FITS, scorer=Tells(), **sent)
    assert edits == ["street_sign"] and out.stopped == VIEW_TELLS and not out.after.verdict.passed
    assert [(n.kind, n.reason) for n in out.not_fixed] == [("vegetation", "still_found")]


@pytest.mark.parametrize(
    ("scorer", "settings"),
    [
        (Tells(PALMS), {}),  # the trees are what gives it away
        (Tells(sure=0.55), {}),  # a close call
        (Tells(), {"view_tells_cutoff": 0}),  # switched off
    ],
)
async def test_otherwise_they_change(scorer, settings):
    edits, out = await scenery(FITS, scorer=scorer, settings=settings)
    assert edits[:2] == BOTH and out.stopped != VIEW_TELLS


async def test_they_change_if_decisions_does_not_answer():
    class Silent(Tells):
        async def score(self, image_jpeg, **kw):
            if is_covered(image_jpeg, TREES):
                return ScoreResult(Status.ERROR, detail="http_503")
            return await super().score(image_jpeg, **kw)

    edits, out = await scenery(FITS, scorer=Silent())
    assert edits[:2] == BOTH and out.stopped != VIEW_TELLS


async def test_what_can_be_read_changes_all_the_same():
    edits, out = await scenery(found(PALMS, PLATE), FITS, scorer=Tells())
    assert edits == ["street_sign", "license_plate"] and (out.rounds, out.stopped) == (3, VIEW_TELLS)


async def test_it_is_only_asked_where_decisions_is_the_attack():
    notes = Notes()
    asked = Asked([PALMS], scorer=notes, attack_mode="flash")
    photo = np.zeros((60, 80, 3), np.uint8)
    assert await asked.loop._view_tells(photo, [TREES], "photo") == (False, 0.0) and not notes.asked


# --- a caller that goes on to Strong ---------------------------------------------------------


@pytest.mark.parametrize("compare", [True, False])
@pytest.mark.parametrize("sent", [{}, *(sent for sent, _ in NO_SCORE)])
async def test_a_photo_that_cannot_pass_goes_back_before_anything_is_painted(sent, compare):
    asked = Asked([STREET, PALMS], scorer=Tells())
    out = await asked.fix(give_up=True, compare=compare, **sent)
    assert asked.calls == {"look": 1} and asked.photos == [out.photo]
    assert (out.stopped, out.rounds, out.fixes) == (VIEW_TELLS, 1, []) and not out.after.verdict.passed
    assert "readable_location_text" in out.after.verdict.reasons


async def test_or_as_soon_as_it_is_clear():
    # The trees gave it away as well, until they were covered. A tower that the next look finds does so on its own.
    class Later(Tells):
        async def score(self, image_jpeg, **kw):
            self.boxes = self.boxes if len(asked.photos) < 2 else []
            return await super().score(image_jpeg, **kw)

    ed = Watched()
    asked = Asked([STREET, PALMS], found(PALMS, PLATE), scorer=Later(PALMS), planner=Changes(), editor=ed)
    out = await asked.fix(give_up=True)
    assert [kind for call in ed.asked for kind, _ in call] == ["street_sign"]
    assert (out.stopped, out.rounds) == (VIEW_TELLS, 2) and not out.after.verdict.passed


@pytest.mark.parametrize("scorer", [Tells(PALMS), None])
async def test_a_photo_that_can_pass_is_fixed_as_ever(scorer):
    (edits, out), (as_ever, also) = [await scenery(CLEAN, scorer=scorer, give_up=yes) for yes in (True, False)]
    assert edits == as_ever and edits[0] == "street_sign" and (out.photo, out.stopped) == (also.photo, also.stopped)


async def test_a_photo_that_does_not_show_its_town_is_not_given_up_and_nothing_is_asked():
    # It fails because its sign can be read. Covered or not, there is no town to be found in it.
    class Confused(Notes):
        async def score(self, image_jpeg, **kw):
            self.sure = 0.9 if is_covered(image_jpeg, TREES) else 0.0
            return await super().score(image_jpeg, **kw)

    confused = Confused()
    edits, out = await scenery(CLEAN, scorer=confused, give_up=True)
    assert edits == ["street_sign"] and out.after.verdict.passed
    assert not any(is_covered(picture, TREES) for picture, _ in confused.asked)


# --- Strong ------------------------------------------------------------------------------------


@pytest.mark.parametrize(("level", "rounds"), [("strong", 2), ("max", 4)])
async def test_strong_changes_the_scene_twice_and_what_can_be_read_in_every_round(level, rounds):
    # Every look finds another ornament, and another plate.
    def new(i):
        x = 0.05 + 0.18 * i
        return [ClueFinding("yard_decor", None, Box(x, 0.1, x + 0.1, 0.2)), ClueFinding("license_plate", None, Box(x, 0.7, x + 0.08, 0.74))]

    notes, ed = Notes(), Watched()
    looks = [AttackResult(Status.OK, clues=new(i)) for i in range(1, 5)]
    asked = Asked(new(0), *looks, scorer=notes, editor=ed, planner=Changes(), edit_grid=0, fix_max_usd=0)
    out = await asked.fix(level=level)
    edits = [kind for call in ed.asked for kind, _ in call]
    assert edits.count("yard_decor") == rounds and edits.count("license_plate") == out.rounds == 1 + (LEVELS[level].extra_rounds or 2)
    # It changes the view, so there is nothing to ask about what it leaves in.
    assert len(notes.asked) == out.rounds
