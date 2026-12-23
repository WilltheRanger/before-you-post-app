"""A photo sent without a location gets the same fix, and no score.

The app only has a location for a photo taken where the person stands. Everything else, such as a photo
from a trip, comes without one: nothing may be looked up on a map then, and nothing may be scored.
"""

import base64
import json
import logging
import random

import httpx
import pytest

from byp.business import Match
from byp.config import Settings
from byp.fix.cast import Cast
from byp.fix.edit_loop import EditLoop
from byp.fix.standins import EVERY_TOWN, slip_of
from byp.geo import Band
from byp.images import Box
from byp.names import street
from byp.pipeline import CheckPipeline
from byp.providers.base import AttackResult, ClueFinding, ScoreResult, Status
from byp.providers.fake import FakeOsm, FakeScorer
from byp.providers.planner import FakePlanner
from byp.providers.spotter import FakeSpotter
from byp.rules import CheckedClue

from .conftest import make_jpeg
from .test_edit_loop import FORM, CountingEditor, SequenceAttacker, client, post
from .test_searchable import rule, score
from .test_store import FakeRest, store

LAT, LON = 10.0001, -140.3102
RED = (220, 30, 30)
CORNER, NUMBER, SHOP = Box(0.1, 0.1, 0.4, 0.2), Box(0.6, 0.5, 0.7, 0.6), Box(0.5, 0.7, 0.8, 0.8)
CLEAN = AttackResult(Status.OK)
NOWHERE = {k: v for k, v in FORM.items() if k not in ("lat", "lon")}


def send(c, img: bytes, **form):
    return c.post("/v1/fix", files={"image": ("p.jpg", img, "image/jpeg")}, data={**NOWHERE, **form})


def sign(text, box=CORNER, kind="street_sign") -> ClueFinding:
    return ClueFinding(kind, text, box)


# --- the rule -----------------------------------------------------------


def test_no_location_is_unknown_and_the_only_thing_wrong():
    v = rule(ScoreResult(Status.OK, checklist=score().checklist), unscored="no_location", require_street=True)
    assert (v.band, v.passed, v.reasons, v.problems, v.scored) == (Band.UNKNOWN, False, ["no_location"], [], False)
    assert rule().scored and rule(score(town=0.9)).problems == ["searchable_town"]


def test_nothing_that_depends_on_a_place_comes_through():
    # Whatever the map or the choices said, an unscored answer can't be used to try a photo against a place.
    here = CheckedClue("business_name", SHOP, has_text=True, confirmed=True, warning_only=False, business=Match.NEAR)
    gone = CheckedClue("business_name", SHOP, has_text=True, confirmed=False, warning_only=False, business=Match.MISS)
    leaky, clean = score(p_town=0.9, p_street=0.9), score()
    seen = [rule(sc, [c], unscored="no_location") for sc in (leaky, clean) for c in (here, gone)]
    for v in seen:
        assert (v.band, v.reasons) == (Band.UNKNOWN, ["no_location", "name_lookup_unknown"])
        assert v.town_near_chance is v.street_near_chance is v.clues[0].confirmed is None


@pytest.mark.parametrize(
    ("given", "reason"),
    [
        ({"clues": [CheckedClue("street_sign", CORNER, True, None, False)]}, "readable_location_text"),
        ({"clues": [CheckedClue("license_plate", CORNER, True, None, False)]}, "readable_code"),
        ({"clues": [CheckedClue("instruction_text", CORNER, True, None, False)]}, "instruction_text"),
        ({"gps": True}, "gps_in_file"),
        ({"sc": score(town=0.9)}, "searchable_town"),
        ({"sc": score(yard_sign=0.9)}, "checklist_yard_sign"),
        ({"sc": None}, "scorer_missing"),
        ({"finder": Status.BLOCKED}, "clue_finder_blocked"),
    ],
)
def test_what_the_photo_itself_still_shows_is_said(given, reason):
    v = rule(**given, unscored="no_location")
    assert v.band is Band.UNKNOWN and not v.passed
    assert v.reasons[0] == "no_location" and v.problems == [reason]


# --- the check and the fix ------------------------------------------------


class NoMap(FakeOsm):
    """Any question to it is a bug: there is no place to ask about."""

    def __getattribute__(self, name):
        if name.startswith("_") or name == "confirmed":
            return super().__getattribute__(name)
        raise AssertionError(f"asked the map: {name}")


class NoLookups:
    async def check(self, *a):
        raise AssertionError("looked up a business")


class Asked(FakeScorer):
    def __init__(self, **kw):
        super().__init__(0.0, **kw)
        self.places = []

    async def score(self, image_jpeg, **kw):
        self.places += [*kw["towns"], *kw["streets"]]
        return await super().score(image_jpeg, **kw)


class Plans(FakePlanner):
    async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
        self.decoys = decoys
        return await super().plan(rgb, candidates, decoys, grid_cutoff)


def fixer(first, *after, scorer=None, reader=None, seed=3) -> tuple[EditLoop, CountingEditor]:
    s = Settings(providers="fake")
    check = CheckPipeline(
        settings=s, attacker=SequenceAttacker(list(after)), scorer=scorer or Asked(), osm=NoMap(), business=NoLookups()
    )
    ed = CountingEditor()
    lp = EditLoop(
        settings=s,
        check=check,
        planner=Plans(),
        editor=ed,
        spotter=FakeSpotter(first),
        reader=reader,
        rng=random.Random(seed),
    )
    return lp, ed


async def nowhere(lp: EditLoop, seed: int, **kw):
    return await lp.run(make_jpeg(seed=seed), lat=None, lon=None, **kw)


async def test_the_same_fix_without_asking_about_any_place():
    clues = [sign("EXAMPLE ST"), sign("SAMPLE CAFE", SHOP, "business_name")]
    lp, ed = fixer(clues, CLEAN)
    out = await nowhere(lp, 1)
    assert (out.after.verdict.reasons, out.rounds, out.not_fixed) == (["no_location"], 1, [])
    assert {(f.kind, f.action) for f in out.fixes} == {("street_sign", "swapped"), ("business_name", "swapped")}
    assert lp.check.scorer.places == []
    # The look-alike place could be the very region the photo is from, so none is offered.
    assert lp.planner.decoys == []


async def test_a_guess_attacker_can_not_do_without_a_location():
    s = Settings(providers="fake", attack_mode="flash")
    pipe = CheckPipeline(settings=s, attacker=SequenceAttacker([CLEAN]), scorer=FakeScorer(0.0), osm=NoMap())
    with pytest.raises(ValueError, match="location"):
        await pipe.run(make_jpeg(seed=2), lat=None, lon=None)


async def test_what_can_still_be_searched_for_takes_more_rounds_and_is_reported():
    class Searchable(Asked):
        async def score(self, image_jpeg, **kw):
            out = await super().score(image_jpeg, **kw)
            return ScoreResult(out.status, checklist={**out.checklist, "searchable_town": 0.9})

    left = AttackResult(Status.OK, clues=[sign("SAMPLE FAIR", SHOP, "yard_sign")])
    lp, ed = fixer([sign("EXAMPLE ST")], left, scorer=Searchable())
    out = await nowhere(lp, 3)
    # Nobody can look the name up, so it counts as one that may lead somewhere.
    assert out.after.verdict.reasons == ["no_location", "name_lookup_unknown", "searchable_town"] and out.rounds == 3
    assert [(n.kind, n.reason) for n in out.not_fixed] == [("yard_sign", "still_found")]


async def test_a_check_that_gave_no_answer_does_not_repaint_the_photo():
    class Silent(Asked):
        async def score(self, image_jpeg, **kw):
            return ScoreResult(Status.ERROR, detail="http_503")

    lp, ed = fixer([sign("EXAMPLE ST")], CLEAN, scorer=Silent())
    out = await nowhere(lp, 4)
    assert (out.after.verdict.reasons, out.rounds) == (["no_location", "scorer_error"], 1)
    assert out.stopped == "check_unanswered"


# --- what goes on the signs -------------------------------------------------


def cast(*clues, seed=0) -> Cast:
    c = Cast(NoMap(), None, None, random.Random(seed))
    c.see(clues)
    return c


async def test_signs_get_names_thousands_of_towns_have_unlike_the_real_ones():
    ours = {n.upper() for n in EVERY_TOWN}
    assert len(ours) == 7
    seen = set()
    for seed in range(60):
        c = cast(sign("OAK ST / 2ND AVE"), sign("MAPEL ST", SHOP), seed=seed)
        names = {*await c.write("street_sign", CORNER), *await c.write("street_sign", SHOP)}
        assert names <= ours and len(names) == 3
        seen |= names
    assert seen == ours - {"OAK ST", "SECOND ST", "MAPLE ST"}


async def test_a_street_name_never_stands_beside_a_house_number():
    # "4821 Oak St" is somebody's address in some town.
    number = sign("350", NUMBER, "house_number")
    c = cast(sign("EXAMPLE ST"), number)
    assert (await c.write("street_sign", CORNER))[0] == "PRIVATE ROAD"
    assert (await c.write("house_number", NUMBER))[0].isdigit()
    # An address keeps only a number, and counts as one.
    c = cast(sign("350 EXAMPLE ST", NUMBER, "map_or_address_text"), sign("SAMPLE AVE"))
    assert (await c.write("map_or_address_text", NUMBER))[0].isdigit()
    assert (await c.write("street_sign", CORNER))[0] == "PRIVATE ROAD"
    # Found only after the sign got its name.
    c = cast(sign("EXAMPLE ST"))
    assert (await c.write("street_sign", CORNER))[0].title() in EVERY_TOWN
    c.see([number])
    assert await c.write("house_number", NUMBER) == ("WELCOME", "")


@pytest.mark.parametrize(
    ("read", "fine"),
    [("MAPEL ST", True), ("MAPLE", True), ("100 MAPLE ST", True), ("HOLLOWAY AVE", False), ("ELM ST", False)],
)
def test_a_name_that_cannot_be_looked_up_has_to_be_ours(read, fine):
    assert slip_of(read, "MAPLE ST", "OAK ST") is fine
    assert not slip_of(read, "MAIN ST", "")


class Reads:
    """Says ``now`` for the lettered sign, and ``before`` for the same sign in the original photo."""

    name = "reads"

    def __init__(self, now=None, before=""):
        self.now, self.before, self.calls = now, before, 0

    async def read(self, rgb, boxes, expected=()):
        self.calls += 1
        said = [self.before if not t else self.now or f"{t} {a}".strip() for t, a in expected]
        return Status.OK, said, 0.0


@pytest.mark.parametrize(("adds", "action"), [("", "swapped"), (" HOLLOWAY RD", "filled")])
async def test_a_stranger_on_a_lettered_sign_makes_it_plain(adds, action):
    class Adds(Reads):
        async def read(self, rgb, boxes, expected=()):
            status, said, cost = await super().read(rgb, boxes, expected)
            return status, [s + adds for s in said], cost

    lp, ed = fixer([sign("EXAMPLE ST")], CLEAN, reader=Adds())
    out = await nowhere(lp, 5)
    assert [f.action for f in out.fixes] == [action]


@pytest.mark.parametrize("lat", [None, LAT])
async def test_our_name_is_not_trusted_on_a_sign_nobody_had_read(lat):
    """The clue finder saw a sign but couldn't read it. If the original turns out to carry the very name we
    picked (a street the map doesn't know, or no map), the sign still says where it is."""

    class SaysOurs(Reads):
        async def read(self, rgb, boxes, expected=()):
            if expected and expected[0][0]:
                self.before = self.before or expected[0][0]  # the first name we picked is the real one
                self.names.append(expected[0][0])
            return await super().read(rgb, boxes, expected)

    reader = SaysOurs()
    reader.names = []
    lp, ed = fixer([sign(None)], CLEAN, reader=reader)
    if lat is not None:
        lp.check.osm = FakeOsm(set())
    out = await lp.run(make_jpeg(seed=6), lat=lat, lon=lat and LON)
    first, second = reader.names
    assert street(first).core != street(second).core
    assert [f.action for f in out.fixes] == ["swapped"]


# --- the endpoint ----------------------------------------------------------


def test_a_photo_without_a_location_is_fixed_and_not_scored():
    c = client()
    body = send(c, make_jpeg(RED, seed=11), compare="true").json()
    assert body["before"] is None
    after = body["after"]
    assert (after["band"], after["passed"], after["reasons"]) == ("unknown", False, ["no_location"])
    assert after["near_chance"] == {"town": None, "street": None} and after["clues"] == []
    assert {f["kind"] for f in body["fixes"]} == {"house_number", "street_sign"} and body["not_fixed"] == []
    assert set(body) == set(post(c, make_jpeg(RED, seed=12)).json())  # nothing new for the app to learn


def test_the_same_steps_are_streamed():
    r = send(client(), make_jpeg(RED, seed=13), stream="true")
    lines = [json.loads(x) for x in r.text.splitlines() if x]
    assert [x["type"] for x in lines] == ["found", "fixed", "fixed", "checking", "result"]
    assert lines[-1]["after"]["reasons"] == ["no_location"]


@pytest.mark.parametrize("form", [{"lat": str(LAT)}, {"lon": str(LON)}, {"lat": "", "lon": str(LON)}, {"lat": "nan", "lon": "0"}])
def test_half_a_location_is_refused(form):
    assert send(client(), make_jpeg(seed=14), **form).status_code == 400


@pytest.mark.parametrize("off", [{"fix_engine": "fill"}, {"attack_mode": "flash"}, {"server_fix": False}])
def test_the_app_can_ask_whether_it_works(off):
    from fastapi.testclient import TestClient

    from byp.app import create_app

    def server(**kw):
        return TestClient(create_app(Settings(providers="fake", **kw)))

    assert server().get("/healthz").json()["anywhere"] is True
    c = server(**off)
    assert c.get("/healthz").json()["anywhere"] is False
    assert send(c, make_jpeg(seed=15)).status_code == (400 if off.get("server_fix", True) else 404)


def test_the_other_routes_still_need_a_location():
    c = client(score_endpoint=True)
    for route in ("/v1/check", "/v1/score"):
        r = c.post(route, files={"image": ("p.jpg", make_jpeg(seed=16), "image/jpeg")}, data=NOWHERE)
        assert r.status_code == 422


def test_it_uses_no_weekly_check_but_counts_for_the_hourly_limit():
    c, img = client(checks_per_client_per_hour=4), make_jpeg(RED, seed=17)
    assert send(c, img).status_code == send(c, img).status_code == 200
    assert post(c, img, compare="true").json()["before"]  # both of the photo's checks are still there
    assert send(c, img).status_code == 200  # the fourth request this hour
    assert send(c, img).status_code == 429


@pytest.mark.parametrize(("form", "code"), [({"consent": "false"}, 400), ({"consent_original": "false"}, 400), ({"age_18_plus": "false"}, 403)])
def test_consent_and_age_are_still_required(form, code):
    assert send(client(), make_jpeg(seed=18), **form).status_code == code


def test_it_is_neither_stored_nor_counted_as_a_failed_check(caplog):
    from fastapi.testclient import TestClient

    from byp.app import create_app

    rest = FakeRest()
    c = TestClient(create_app(Settings(providers="fake"), store=store(rest)))
    caplog.set_level(logging.INFO)
    assert send(c, make_jpeg(RED, seed=19)).status_code == 200
    # the database hears of the day's calls and dollars, and of nothing else
    assert {fn for fn, *_ in rest.calls} == {"note_daily_use"} and "unscored=no_location" in caplog.text
    assert post(c, make_jpeg(RED, seed=20)).status_code == 200
    assert rest.counts == {("far", True, True): 1} and "unscored=-" in caplog.text


def test_our_own_fixed_photo_can_be_fixed_again():
    """It carries no GPS any more, so the app sends it without a location, and the signs we made up are
    just signs: they get new names instead of a bad verdict."""
    c = client()
    first = post(c, make_jpeg(RED, seed=21)).json()
    again = send(c, base64.b64decode(first["photo"].split(",")[1])).json()
    assert again["after"]["reasons"] == ["no_location"] and again["hidden_data"] == []
    assert {f["kind"] for f in again["fixes"]} == {"house_number", "street_sign"}


async def test_the_scorer_only_gets_the_questions_about_the_photo_itself():
    from byp.prompts import PHOTO_CHECKLIST, SEARCHABLE_QUESTIONS
    from byp.providers.decisions import DecisionScorer

    seen = {}

    def reply(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content)["questions"])
        return httpx.Response(200, json={"answers": {q: {"noul": 0.01} for q in seen}})

    live = DecisionScorer(api_key="dummy", model="m", client=httpx.AsyncClient(transport=httpx.MockTransport(reply)))
    s = Settings(providers="fake")
    pipe = CheckPipeline(settings=s, attacker=SequenceAttacker([CLEAN]), scorer=live, osm=NoMap())
    out = await pipe.run(make_jpeg(seed=22), lat=None, lon=None)
    assert out.verdict.reasons == ["no_location"]
    assert set(seen) == {f"chk_{q}" for q in {**PHOTO_CHECKLIST, **SEARCHABLE_QUESTIONS}}
