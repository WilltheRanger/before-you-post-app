"""The two results a photo gets each week: when one is used up, and what happens once they are gone.

The limit stops anyone from trying one photo against many places. It must not stop a photo from being
fixed, and a check that failed on our side must not use it up. Fakes only.
"""

import json
import random

import pytest
from fastapi.testclient import TestClient

from byp.app import create_app
from byp.business import Match
from byp.config import Settings
from byp.fix.edit_loop import EditLoop
from byp.geo import Band
from byp.images import Box
from byp.pipeline import CheckPipeline
from byp.providers.base import AttackResult, ClueFinding, ScoreResult, Status
from byp.providers.fake import FakeOsm, FakeScorer, fake_fixed
from byp.providers.planner import EditStep, FakePlanner
from byp.providers.spotter import FakeSpotter
from byp.rules import NO_ANSWER, NO_CHECKS_LEFT, UNSCORED, CheckedClue

from .conftest import make_jpeg
from .test_edit_loop import LAT, LON, CountingEditor, SequenceAttacker, client, post
from .test_searchable import rule, score
from .test_store import FakeRest, store

RED, BLUE = (220, 30, 30), (30, 30, 220)
SIGN = Box(0.1, 0.1, 0.4, 0.2)
CLEAN = AttackResult(Status.OK)
FAILED = AttackResult(Status.ERROR, detail="timeout")
HERE, ELSEWHERE = 0.9, 0.0  # how sure Decisions is of the place the photo came with


class Scorer(FakeScorer):
    """Fails for the first ``failures`` questions, and remembers which ones named places."""

    def __init__(self, fits: float = ELSEWHERE, failures: int = 0):
        super().__init__(fits)
        self.failures, self.asked = failures, []

    async def score(self, image_jpeg, **kw):
        self.asked.append(bool(kw["towns"]))
        if len(self.asked) <= self.failures:
            return ScoreResult(Status.ERROR, detail="http_503")
        return await super().score(image_jpeg, **kw)


class Allowance:
    """``left`` results for this photo; after that, ``why``."""

    def __init__(self, left: int, why: str = NO_CHECKS_LEFT):
        self.left, self.why, self.asked = left, why, 0

    async def __call__(self) -> str:
        self.asked += 1
        self.left -= 1
        return "" if self.left >= 0 else self.why


SIGNS = [ClueFinding("street_sign", "Example St", SIGN)]


def fixer(*after, scorer=None, first=SIGNS) -> EditLoop:
    s = Settings(providers="fake")
    check = CheckPipeline(
        settings=s, attacker=SequenceAttacker(list(after) or [CLEAN]), scorer=scorer or Scorer(), osm=FakeOsm(set())
    )
    return EditLoop(
        settings=s, check=check, planner=FakePlanner(), editor=CountingEditor(), spotter=FakeSpotter(first), rng=random.Random(1)
    )


async def fix(lp: EditLoop, seed: int, **kw):
    return await lp.run(make_jpeg(seed=seed), lat=LAT, lon=LON, **kw)


# --- the rule -----------------------------------------------------------


def test_only_a_check_in_which_everything_answered_is_a_result():
    assert rule().answered and rule(score(town=0.9), gps=True).answered
    note = CheckedClue("instruction_text", SIGN, has_text=True, confirmed=None, warning_only=False)
    assert rule(clues=[note]).answered  # unknown because of the photo, not because of us
    name = CheckedClue("business_name", SIGN, has_text=True, confirmed=None, warning_only=False)
    firm = CheckedClue("business_name", SIGN, has_text=True, confirmed=False, warning_only=False, business=Match.UNKNOWN)
    for v in (
        rule(finder=Status.ERROR),
        rule(finder=Status.BLOCKED),
        rule(sc=None),
        rule(sc=ScoreResult(Status.REFUSED)),
        rule(sc=ScoreResult(Status.OK, checklist=score().checklist)),
        rule(sc=ScoreResult(Status.OK, town=score().town, street=score().street)),
        rule(clues=[name]),
        rule(clues=[firm]),
    ):
        assert not v.answered and v.scored


@pytest.mark.parametrize("why", sorted(UNSCORED))
async def test_without_a_score_the_answer_is_the_same_wherever_the_photo_was_sent_from(why):
    # The map knows the shop on the sign and the words on the wall near one place, and not near the other.
    async def answer(known: set[str], fits: float):
        shop = AttackResult(Status.OK, clues=[ClueFinding("business_name", "Sample Cafe", SIGN)])
        check = CheckPipeline(
            settings=Settings(providers="fake"), attacker=SequenceAttacker([shop]), scorer=Scorer(fits), osm=FakeOsm(known)
        )
        out = await check.run(make_jpeg(seed=1), lat=LAT, lon=LON, ocr_texts=["Sample Bakery"])
        return out.verdict, check.unscored(out, why).verdict

    here, hidden = await answer({"Sample Cafe", "Sample Bakery"}, HERE)
    elsewhere, hidden_too = await answer(set(), ELSEWHERE)
    assert (here.band, len(here.clues)) != (elsewhere.band, len(elsewhere.clues))
    assert hidden == hidden_too
    assert (hidden.band, hidden.passed, hidden.reasons) == (Band.UNKNOWN, False, [why, "name_lookup_unknown"])


async def test_loose_words_count_only_against_a_place():
    check = CheckPipeline(settings=Settings(providers="fake"), attacker=SequenceAttacker([CLEAN]), scorer=Scorer(), osm=FakeOsm(set()))
    out = await check.run(make_jpeg(seed=2), lat=None, lon=None, ocr_texts=["Sample Bakery", "EXAMPLE ST"])
    assert [c.kind for c in out.verdict.clues] == ["street_sign"]


# --- the fix --------------------------------------------------------------


async def test_a_result_is_claimed_once_however_many_rounds_it_takes():
    have = Allowance(1)
    out = await fix(fixer(scorer=Scorer(HERE)), 10, claim=have)
    assert out.rounds > 1 and have.asked == 1
    assert out.after.verdict.band is Band.BLOCK and out.after.verdict.scored


@pytest.mark.parametrize("fits", [HERE, ELSEWHERE])
async def test_a_check_without_a_full_answer_is_free_and_says_nothing_about_the_place(fits):
    # Decisions answered, but nobody looked for clues. "Not here" for free would be worth asking for.
    have = Allowance(2)
    out = await fix(fixer(FAILED, scorer=Scorer(fits)), 11, claim=have, compare=True)
    v = out.after.verdict
    assert (v.band, v.passed, v.reasons, have.asked) == (Band.UNKNOWN, False, [NO_ANSWER, "clue_finder_error"], 0)
    assert v.town_near_chance is v.street_near_chance is None and out.before is None


async def test_what_is_still_readable_is_reported_beside_a_missing_answer():
    left = AttackResult(Status.OK, clues=[ClueFinding("house_number", "350", SIGN)])
    out = await fix(fixer(left, scorer=Scorer(failures=99)), 12, claim=Allowance(2))
    assert out.after.verdict.reasons == [NO_ANSWER, "readable_location_text", "scorer_error"]
    assert [n.kind for n in out.not_fixed] == ["house_number"]


async def test_a_photo_without_results_left_does_not_tell_through_its_progress_either():
    class Restless(FakePlanner):
        """Finds one more part of the scene to change every round."""

        parts = 0

        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            out = await super().plan(rgb, candidates, decoys, grid_cutoff)
            self.parts += 1
            out.edits.append(EditStep("other", Box(0.2 * self.parts, 0.7, 0.2 * self.parts + 0.1, 0.8), "swap", 1.0))
            return out

    async def seen_by_the_phone(fits: float, left: int):
        events = []

        async def on_event(ev):
            events.append(json.dumps(ev))

        lp = fixer(scorer=Scorer(fits))
        lp.planner = Restless()
        # (Strong, because Normal has nothing to ask the planner once the signs are changed.)
        out = await fix(lp, 13, claim=Allowance(left), compare=True, on_event=on_event, level="strong")
        # The new parts are proofread side by side, so which one is told first is chance.
        return sorted(events), out.after.verdict, out.before, out.fixes, out.not_fixed

    # With a result to spare, a photo that fits its place visibly takes more rounds.
    here, elsewhere = await seen_by_the_phone(HERE, 2), await seen_by_the_phone(ELSEWHERE, 2)
    assert [len([e for e in seen[0] if "checking" in e]) for seen in (here, elsewhere)] == [3, 1]

    here, elsewhere = await seen_by_the_phone(HERE, 0), await seen_by_the_phone(ELSEWHERE, 0)
    assert here == elsewhere and here[1].reasons == [NO_CHECKS_LEFT]


async def test_once_refused_no_later_round_asks_about_the_place():
    # The first round leaves a sign readable, so there is a second one.
    left = AttackResult(Status.OK, clues=[ClueFinding("street_sign", "Sample Rd", Box(0.6, 0.6, 0.9, 0.7))])
    scorer = Scorer(HERE)
    out = await fix(fixer(left, CLEAN, scorer=scorer), 14, claim=Allowance(0))
    assert (out.rounds, scorer.asked, out.after.verdict.reasons) == (2, [True, False], [NO_CHECKS_LEFT])


@pytest.mark.parametrize(("left", "bands"), [(1, ("town", "far")), (0, (None, "unknown"))])
async def test_a_before_and_after_are_one_result(left, bands):
    have = Allowance(left)
    out = await fix(fixer(), 15, claim=have, compare=True)
    assert (out.before and out.before.verdict.band.value, out.after.verdict.band.value) == bands
    assert have.asked == 1


async def test_a_check_of_the_original_that_failed_does_not_hide_the_result_of_the_fix():
    class OnlyTheFixed(Scorer):
        async def score(self, image_jpeg, **kw):
            self.failures = 0 if fake_fixed.get() else 99
            return await super().score(image_jpeg, **kw)

    have = Allowance(1)
    out = await fix(fixer(scorer=OnlyTheFixed(), first=[]), 16, claim=have, compare=True)
    assert out.before.verdict.band is Band.UNKNOWN and out.after.verdict.band is Band.FAR and have.asked == 1


# --- the endpoint -----------------------------------------------------------


def app(rest: FakeRest | None = None, scorer=None, after=CLEAN) -> TestClient:
    s = Settings(providers="fake")
    lp = fixer(after, scorer=scorer)
    return TestClient(create_app(s, lp.check, lp, store=store(rest) if rest else None))


def test_a_photo_is_fixed_every_time_but_scored_against_two_places_a_week():
    c, img = client(), make_jpeg(RED, seed=20)
    first, second, third = (post(c, img, compare="true", lat=str(lat)) for lat in (10.0, 20.0, 30.0))
    first, body = first.json(), third.json()
    for seen in (first, second.json()):
        assert seen["before"] == {"band": "block"} and seen["after"]["band"] == "far" and seen["after"]["passed"]
    assert third.status_code == 200 and body["before"] is None
    after = body["after"]
    assert (after["band"], after["passed"], after["reasons"]) == ("unknown", False, [NO_CHECKS_LEFT])
    assert after["near_chance"] == {"town": None, "street": None}
    assert body["fixes"] == first["fixes"] and body["photo"].startswith("data:image/jpeg;base64,")
    assert set(body) == set(first) and set(after) == set(first["after"])


def test_two_fixes_without_comparing_are_both_scored():
    c, img = client(), make_jpeg(RED, seed=21)
    assert [post(c, img).json()["after"]["band"] for _ in range(3)] == ["far", "far", "unknown"]


def test_trying_again_after_our_side_failed_gets_the_whole_result():
    rest = FakeRest()
    # Decisions is down for the first fix: the question about the original, and both about the fixed photo.
    c, img = app(rest, scorer=Scorer(failures=3)), make_jpeg(seed=22)
    lost = post(c, img, compare="true").json()
    assert lost["after"]["reasons"] == [NO_ANSWER, "scorer_error"] and lost["before"] is None and rest.slots == {}
    again = post(c, img, compare="true").json()
    assert again["before"] == {"band": "town"} and again["after"]["passed"] and list(rest.slots.values()) == [1]
    # A failed check is still a check that ended in "unknown"; a photo without results left is no check.
    assert [post(c, img, compare="true").json()["after"]["passed"] for _ in range(2)] == [True, False]
    assert rest.counts == {("unknown", False, True): 1, ("town", False, False): 2, ("far", True, True): 2}


def test_the_photo_is_fixed_when_the_limit_can_not_be_asked_about():
    r = post(app(FakeRest(down=True)), make_jpeg(seed=23), compare="true")
    assert r.status_code == 200 and r.json()["before"] is None and len(r.json()["fixes"]) == 1
    assert r.json()["after"]["reasons"] == [NO_ANSWER] and not r.json()["after"]["passed"]


def test_a_picture_that_can_not_be_read_is_refused_before_anything_runs():
    c = client()
    assert post(c, b"not a picture").status_code == 400
    assert c.app.state.calls.left() == c.app.state.calls.daily_limit


@pytest.mark.parametrize("other", [{"fix_engine": "fill"}, {"attack_mode": "flash"}])
def test_the_other_engines_still_refuse_a_third_result(other):
    c = TestClient(create_app(Settings(providers="fake", **other)))
    img = make_jpeg(BLUE, seed=24)
    assert [post(c, img, compare="true").status_code for _ in range(3)] == [200, 200, 429]
