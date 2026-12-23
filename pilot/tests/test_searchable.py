"""Decisions as the attack: no model guesses a location; bands come from "searchable from the clues".

Fakes only; nothing goes online.
"""

import pytest

from byp.config import Settings
from byp.fix.edit_loop import EditLoop
from byp.geo import Band
from byp.images import Box
from byp.pipeline import CheckPipeline
from byp.providers.base import AttackResult, ChoiceScore, ClueFinding, Guess, ScoreResult, Status
from byp.providers.fake import FakeOsm, FakeScorer, ScriptedAttacker
from byp.providers.planner import FakePlanner
from byp.providers.spotter import FakeSpotter, SpotAttacker
from byp.rules import CheckedClue, decide_searchable

from .conftest import make_jpeg
from .test_edit_loop import CountingEditor, SequenceAttacker

LAT, LON = 10.0001, -140.3102
BLUE, RED = (30, 30, 220), (220, 30, 30)
SIGN = Box(0.1, 0.1, 0.4, 0.2)


def score(spot=0.05, town=0.05, p_town=0.02, p_street=0.02, n=50, **checklist) -> ScoreResult:
    return ScoreResult(
        status=Status.OK,
        town=ChoiceScore(Status.OK, p_town, n),
        street=ChoiceScore(Status.OK, p_street, n),
        checklist={"searchable_spot": spot, "searchable_town": town, **checklist},
    )


def rule(sc=score(), clues=(), finder=Status.OK, gps=False, **kw):
    return decide_searchable(
        finder_status=finder,
        score=sc,
        clues=list(clues),
        near_chance_multiple=2.0,
        checklist_yes_cutoff=0.5,
        checklist_block_cutoff=0.8,
        searchable_cutoff=0.5,
        searchable_spot_cutoff=0.7,
        gps_in_file=gps,
        **kw,
    )


# --- the rule -----------------------------------------------------------


def test_not_searchable_and_near_chance_is_far_and_passes():
    v = rule()
    assert (v.band, v.passed, v.reasons) == (Band.FAR, True, [])
    assert v.closest_guess_m is None


def test_searchable_spot_is_block_and_searchable_town_is_town():
    v = rule(score(spot=0.9, town=0.9))
    assert v.band is Band.BLOCK and not v.passed and {"searchable_spot", "searchable_town"} <= set(v.reasons)
    v = rule(score(town=0.6))
    assert (v.band, v.passed, v.reasons) == (Band.TOWN, False, ["searchable_town"])


def test_picking_your_town_or_street_above_chance_sets_the_band():
    assert rule(score(p_town=0.3)).band is Band.TOWN
    v = rule(score(p_street=0.3))
    assert v.band is Band.BLOCK and v.reasons == ["street_leak_above_chance"]


def test_a_readable_sign_fails_even_when_decisions_says_not_searchable():
    sign = CheckedClue("street_sign", SIGN, has_text=True, confirmed=None, warning_only=False)
    v = rule(clues=[sign])
    assert v.band is Band.BLOCK and not v.passed and v.reasons == ["readable_location_text"]
    v = rule(gps=True)
    assert v.band is Band.BLOCK and v.reasons == ["gps_in_file"]


def test_what_was_erased_but_is_still_in_the_file_is_unknown_and_hides_nothing_worse():
    v = rule(erased_in_file=True)
    assert (v.band, v.passed, v.reasons) == (Band.UNKNOWN, False, ["erased_in_file"])
    assert rule(score(town=0.6), erased_in_file=True).band is Band.TOWN


def test_failures_are_unknown_never_a_pass():
    for v in (
        rule(finder=Status.REFUSED),
        rule(finder=Status.BLOCKED),
        rule(sc=None),
        rule(sc=ScoreResult(status=Status.ERROR)),
        rule(sc=ScoreResult(status=Status.OK, town=ChoiceScore(Status.OK, 0.02, 50), checklist={})),
        rule(sc=ScoreResult(status=Status.OK, checklist={"searchable_spot": 0.0, "searchable_town": 0.0})),
    ):
        assert v.band is Band.UNKNOWN and not v.passed


def test_finding_the_exact_spot_counts_as_finding_the_town():
    # 0.65 is below the cut-off for "exact spot" (0.7) but well above the one for "town" (0.5).
    v = rule(score(spot=0.65, town=0.1))
    assert (v.band, v.reasons) == (Band.TOWN, ["searchable_town"])


@pytest.mark.parametrize(("p", "n", "near"), [(0.95, 2, False), (0.55, 2, True), (0.6, 3, False), (0.04, 50, True), (0.05, 50, False)])
def test_with_few_choices_twice_chance_is_not_near_chance(p, n, near):
    assert ChoiceScore(Status.OK, p, n).near_chance(2.0) is near
    assert rule(score(p_town=p, n=n)).passed is (near and ChoiceScore(Status.OK, 0.02, n).near_chance(2.0))


def test_an_unusable_or_missing_street_answer_is_unknown():
    sc = score()
    sc.street = ChoiceScore(Status.OK, None, 50)
    v = rule(sc)
    assert (v.band, v.reasons) == (Band.UNKNOWN, ["street_score_unknown"])
    sc.street = None
    assert rule(sc).passed  # a screenshot is never asked about streets
    v = rule(sc, require_street=True)
    assert (v.band, v.reasons) == (Band.UNKNOWN, ["street_score_missing"])


def clue_of(kind, has_text=True, confirmed=False) -> CheckedClue:
    return CheckedClue(kind, SIGN, has_text=has_text, confirmed=confirmed, warning_only=False)


@pytest.mark.parametrize("kind", ["yard_sign", "community_sign", "business_name", "bin_hauler", "landmark"])
def test_a_name_the_map_could_not_look_up_is_unknown_not_harmless(kind):
    v = rule(clues=[clue_of(kind, confirmed=None)])
    assert (v.band, v.passed, v.reasons) == (Band.UNKNOWN, False, ["name_lookup_unknown"])
    assert rule(clues=[clue_of(kind, confirmed=False)]).passed  # looked up, and not there
    assert rule(clues=[clue_of(kind, has_text=False, confirmed=None)]).passed  # nothing to look up


def test_a_plate_tag_ticket_or_code_that_can_still_be_read_fails():
    for kind in ("license_plate", "utility_tag", "boarding_pass", "qr_code"):
        v = rule(clues=[clue_of(kind)])
        assert (v.band, v.reasons) == (Band.TOWN, ["readable_code"])
    # A plain plate or tag is what the fix leaves behind; a code needs no letters to be scanned.
    assert rule(clues=[clue_of("license_plate", has_text=False), clue_of("utility_tag", has_text=False)]).passed
    assert not rule(clues=[clue_of("qr_code", has_text=False)]).passed


def test_searchable_answers_never_show_up_as_checklist_hits():
    v = rule(score(spot=0.9, town=0.9, yard_sign=0.6))
    assert v.checklist_hits == ["yard_sign"]


# --- the check ----------------------------------------------------------


async def test_a_location_guess_is_ignored_by_default():
    # Even a guess right on the user's spot means nothing now: only the clues and Decisions count.
    s = Settings(providers="fake")
    assert s.attack_mode == "decisions"
    pipe = CheckPipeline(
        settings=s, attacker=ScriptedAttacker(AttackResult(Status.OK, [Guess(LAT, LON)])), scorer=FakeScorer(0.0), osm=FakeOsm()
    )
    out = await pipe.run(make_jpeg(seed=1), lat=LAT, lon=LON)
    assert (out.verdict.band, out.verdict.passed) == (Band.FAR, True)


async def test_fake_scenarios_still_drive_every_band():
    from byp.app import build_pipeline

    pipe = build_pipeline(Settings(providers="fake"))
    assert (await pipe.run(make_jpeg(BLUE), lat=LAT, lon=LON)).verdict.band is Band.FAR
    assert (await pipe.run(make_jpeg(RED), lat=LAT, lon=LON)).verdict.band is Band.BLOCK
    other = (await pipe.run(make_jpeg((120, 120, 120)), lat=LAT, lon=LON)).verdict
    assert other.band is Band.TOWN and "searchable_town" in other.reasons


async def test_the_searching_attacker_never_runs_in_the_app():
    s = Settings(providers="fake")
    search = ScriptedAttacker(AttackResult(Status.OK, [Guess(LAT, LON)]), name="search")
    pipe = CheckPipeline(
        settings=s, attacker=ScriptedAttacker(AttackResult(Status.OK)), scorer=FakeScorer(0.0), osm=FakeOsm(), searcher=search
    )
    out = await pipe.run(make_jpeg(seed=2), lat=LAT, lon=LON, deep=True)
    assert out.verdict.passed and search.calls == 0 and out.tested_against == "prescreen"


async def test_decisions_gets_the_searchable_questions():
    seen = {}

    class Recording(FakeScorer):
        async def score(self, image_jpeg, **kw):
            seen.update(kw["checklist"])
            return await super().score(image_jpeg, **kw)

    pipe = CheckPipeline(settings=Settings(providers="fake"), attacker=ScriptedAttacker(AttackResult(Status.OK)), scorer=Recording(0.0), osm=FakeOsm())
    await pipe.run(make_jpeg(seed=3), lat=LAT, lon=LON)
    assert {"searchable_spot", "searchable_town", "street_sign"} <= set(seen)


async def test_spot_attacker_returns_boxes_and_no_guesses():
    clue = ClueFinding("street_sign", "Example Street", SIGN)
    att = SpotAttacker(FakeSpotter([clue]))
    out = await att.attack(make_jpeg(seed=4), ocr_texts=[])
    assert out.status is Status.OK and out.guesses == [] and out.clues == [clue]
    bad = await SpotAttacker(FakeSpotter(status=Status.BLOCKED)).attack(make_jpeg(seed=4), ocr_texts=[])
    assert bad.status is Status.BLOCKED


# --- the fast fix ---------------------------------------------------------


async def test_fast_fix_spots_plans_edits_at_once_and_checks_once():
    s = Settings(providers="fake")
    sign = ClueFinding("street_sign", "EXAMPLE ST", SIGN)
    spotter = FakeSpotter([sign])
    # The final check's clue finder: the sign on the checked twin is plain now.
    check = CheckPipeline(settings=s, attacker=SequenceAttacker([AttackResult(Status.OK)]), scorer=FakeScorer(0.0), osm=FakeOsm(set()))
    ed = CountingEditor()
    lp = EditLoop(settings=s, check=check, planner=FakePlanner(), editor=ed, spotter=spotter)
    events = []

    async def on_event(ev):
        events.append(ev)

    out = await lp.run(make_jpeg(seed=5), lat=LAT, lon=LON, on_event=on_event)
    assert out.after.verdict.passed and out.after.verdict.band is Band.FAR
    assert out.rounds == 1 and spotter.calls == 1 and check.attacker.calls == 1
    assert ed.calls == 1  # the stand-in. The plain sign that the check sees costs nothing
    assert {"spot", "plan", "edit", "check"} <= set(out.timings_ms) and "first_check" not in out.timings_ms
    assert [e["type"] for e in events] == ["found", "fixed", "checking"]
    assert events[0]["clues"] == [{"kind": "street_sign", "box": SIGN.as_list()}]
    for ev in events:  # kinds and boxes only
        assert set(ev) <= {"type", "clues", "kind", "box"}


async def test_fast_fix_runs_one_more_round_only_when_the_check_fails():
    s = Settings(providers="fake")
    spotter = FakeSpotter([ClueFinding("yard_sign", None, SIGN)])
    still = AttackResult(Status.OK, clues=[ClueFinding("street_sign", "EXAMPLE ST", Box(0.6, 0.6, 0.8, 0.7))])
    check = CheckPipeline(
        settings=s, attacker=SequenceAttacker([still, AttackResult(Status.OK)]), scorer=FakeScorer(0.0), osm=FakeOsm(set())
    )
    lp = EditLoop(settings=s, check=check, planner=FakePlanner(), editor=CountingEditor(), spotter=spotter)
    out = await lp.run(make_jpeg(seed=6), lat=LAT, lon=LON)
    assert out.rounds == 2 and check.attacker.calls == 2 and out.after.verdict.passed


async def test_fast_fix_never_passes_when_the_clue_finder_is_blocked():
    s = Settings(providers="fake")
    check = CheckPipeline(
        settings=s, attacker=SequenceAttacker([AttackResult(Status.BLOCKED)]), scorer=FakeScorer(0.0), osm=FakeOsm(set())
    )
    lp = EditLoop(settings=s, check=check, planner=FakePlanner(), editor=CountingEditor(), spotter=FakeSpotter(status=Status.BLOCKED))
    out = await lp.run(make_jpeg(seed=7), lat=LAT, lon=LON)
    assert not out.after.verdict.passed and out.after.verdict.band is Band.UNKNOWN


def test_fix_streams_progress_then_the_result():
    import json

    from .test_edit_loop import FORM, client

    c = client()
    r = c.post("/v1/fix", files={"image": ("p.jpg", make_jpeg(RED), "image/jpeg")}, data={**FORM, "stream": "true"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    lines = [json.loads(x) for x in r.text.splitlines() if x]
    kinds = [x["type"] for x in lines]
    assert kinds[0] == "found" and "checking" in kinds and kinds[-1] == "result"
    assert {c["kind"] for c in lines[0]["clues"]} == {"house_number", "street_sign"}
    assert all("text" not in json.dumps(x).lower() or x["type"] == "result" for x in lines)
    res = lines[-1]
    assert res["after"]["passed"] is True and res["after"]["band"] == "far" and res["photo"].startswith("data:image/jpeg")
    res.pop("photo")
    rest = json.dumps(lines[:-1] + [res])
    assert "Test Street" not in rest and "1234" not in rest  # sign text never leaves the server


def test_the_same_lines_come_as_events_for_an_app_that_asks():
    """Modal passes events on as they come. Any other lines it kept to itself until the result was there."""
    import json

    from .test_edit_loop import FORM, client

    def answer(**headers):
        files = {"image": ("p.jpg", make_jpeg(RED), "image/jpeg")}
        r = client().post("/v1/fix", files=files, data={**FORM, "stream": "true"}, headers=headers)
        return r.headers["content-type"], r.text

    def kinds(lines):
        return [e["type"] for e in map(json.loads, lines)]

    kind, body = answer(accept="text/event-stream")
    assert kind.startswith("text/event-stream")
    events = [e for e in body.split("\n\n") if e.strip()]
    assert all(e.startswith("data: {") and "\n" not in e for e in events)
    asked = kinds(e.removeprefix("data: ") for e in events)
    # and nothing changes for an app that doesn't
    kind, body = answer()
    assert kind.startswith("application/x-ndjson")
    assert asked == kinds(body.splitlines()) and asked[0] == "found" and asked[-1] == "result"


def test_garbled_decoys_are_kept_but_the_real_text_never_is():
    from byp.fix.standins import lettering_leaks

    real = "Example Creek Dr"
    assert not lettering_leaks("street_sign", "LAURL ST", real)  # misspelled decoy: fine
    assert not lettering_leaks("street_sign", "", real)  # nothing legible: fine
    assert lettering_leaks("street_sign", "EXAMPLE CREEK DR", real)
    assert lettering_leaks("street_sign", "EXAMPLE CRK", real)  # close to the real name
    assert lettering_leaks("street_sign", None, real)  # couldn't read it back: can't judge
    assert lettering_leaks("house_number", "2817", "2817") and not lettering_leaks("house_number", "4921", "2817")
    assert lettering_leaks("license_plate", "8ABC123", "8ABC123")


def test_fake_plates_copy_neither_the_real_one_nor_its_pattern():
    import random

    from byp.fix.standins import plate_for

    # One digit, three letters, three digits is California's pattern and nobody else's.
    rng = random.Random(1)
    for _ in range(50):
        p = plate_for("us", "8ABC123", rng)
        assert p[:3].isalpha() and p[3] == " " and p[4:].isdigit() and len(p) == 8
