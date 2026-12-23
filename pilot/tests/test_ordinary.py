"""Words found on signs in every town: no clue, never looked up, and left alone by the fix."""

import pytest

from byp.config import Settings
from byp.fix.edit_loop import DECOYS, EditLoop
from byp.images import Box
from byp.names import loose_places, names_on, ordinary, own_names
from byp.pipeline import CheckPipeline, classify_ocr
from byp.providers.base import HARD_TEXT_CLUES, AttackResult, ClueFinding, Status, is_everyday, kind_of_writing
from byp.providers.fake import FakeOsm, FakeScorer, ScriptedAttacker
from byp.providers.gemini_flash import parse_attack_payload
from byp.providers.planner import FakePlanner, Plan
from byp.providers.spotter import FakeSpotter, parse_spot

from .conftest import make_jpeg
from .test_edit_loop import CountingEditor
from .test_spotter import reply

LAT, LON = 10.0001, -140.3102
STOP = Box(0.1, 0.1, 0.25, 0.3)
CORNER = Box(0.6, 0.1, 0.9, 0.2)


@pytest.mark.parametrize(
    "text",
    ["STOP", "Stop.", "ST0P", "EX1T", "ONEWAY", "Do Not Enter", "HAPPYBIRTHDAY", "Happy Birthday!", "4-WAY",
     "SPEED LIMIT 25", "STOP ALL WAY", "STOP\n4 WAY", "PRIVATE PROPERTY / NO TRESPASSING", "WELCOME HOME"],
)  # fmt: skip
def test_words_found_in_every_town_are_ordinary(text):
    assert ordinary(text)


@pytest.mark.parametrize(
    "text",
    ["STOP & SAMPLE", "SAMPLE HOME", "FOR SALE", "DEAD END", "SCHOOL", "PIZZA", "ALTO", "PARE", "ARRÊT", "1", "15", "0",
     "1010", "25", "STOP 25", "EXIT 12", "OPEN HOUSE", "O", "", " ", "→", None],
)  # fmt: skip
def test_names_trades_listings_other_languages_and_bare_numbers_are_not(text):
    assert not ordinary(text)


@pytest.mark.parametrize(
    ("says", "names"),
    [("NO OUTLET", ""), ("SLOW DEER XING", ""), ("DEER PARK", "deer park"), ("OPEN HOUSE", ""), ("SPRING HOUSE", "spring house"),
     ("ONE LANE BRIDGE", ""), ("BRIDGE CITY", "bridge city"), ("DRUG FREE SCHOOL ZONE", ""), ("NO PARKING COURT ST", "court"),
     ("PLEASE RING BELL", ""), ("US MAIL BELL 4821", "bell"), ("SNOW U.S. MAIL", "snow"), ("SNOW ROUTE", ""), ("LI 4821", "li"),
     ("FRONT ST", "front"), ("USE FRONT DOOR", ""), ("SMILE YOU'RE ON CAMERA", ""), ("NO OVERNIGHT PARKING", "")],
)  # fmt: skip
def test_names_are_told_from_the_same_words_on_notices(says, names):
    assert names_on(says) == names.split()


@pytest.mark.parametrize(
    ("says", "names"),
    [("MAY 4821", "may"), ("4821 WEST", "west"), ("THE LANE FAMILY 4821", "lane"), ("U.S. MAIL 4821 LI", "li"), ("SWEET 12", "sweet"),
     ("DEER CROSSING 12", "deer"), ("NORTH GATE 12", "gate"), ("BELL 4821 PLEASE RING BELL", "bell"), ("4821 CHURCH ST", "church"),
     ("U.S. MAIL 4821", ""), ("MAIL 4821", ""), ("No. 4821", ""), ("4821 B", ""), ("LEASING OFFICE", ""), ("PLEASE RING BELL", ""),
     ("4821 NO SOLICITING PLEASE", ""), ("2 HR PARKING 10:30AM TO 4PM", ""), ("4821 DR", ""), ("US MAIL MAY 4821", "may"),
     ("THE MAY RESIDENCE 4821", "may"), ("4821 COURT", "court"), ("4821 HOLLOWAY COURT", "holloway"), ("4821 2ND AVENUE", ""),
     ("THE TO FAMILY 4821", "to"), ("AN 4821", "an"), ("4821 OPEN 9 TO 5", ""), ("4821 PARKING IN REAR", ""),
     ("BLDG 4821", ""), ("4821 CUSTOMER PARKING ONLY", ""), ("4821 HOUSE FOR SALE", ""), ("4821 NO DUMPING", ""),
     ("4821 NO SMOKING OR VAPING", ""), ("4821 NO HOLLOWAY", "holloway"), ("4821 STAFF ONLY", ""), ("4821 SIDE ENTRANCE", ""),
     ("4821 GARAGE SALE", ""), ("4821 WELCOME", ""), ("4821 WELCOME LN", "welcome"), ("4821 STORE ST", "store"),
     ("4821 DOG RD", "dog")],
)  # fmt: skip
def test_almost_any_word_beside_a_number_can_be_a_family(says, names):
    assert set(names_on(says, plate=True)) == set(names.split())


@pytest.mark.parametrize(
    ("says", "names"),
    [("HOLLOWAY BAKERY OPEN SUNDAYS", "holloway"), ("OLSON FOR SHERIFF", "olson"), ("HOLLOWAY BAPTIST CHURCH", "holloway"),
     ("HOLLOWAY BAKERY OPEN 7 DAYS", "holloway"), ("DAYS INN", "days"),
     ("CITY OF HOLLOWAY WATER METER", "holloway"), ("KESTREL HILL HIGH SCHOOL", "kestrel hill"), ("CITY PIZZA", ""),
     ("VILLAGE CROSSING", ""), ("THE GARAGE", ""), ("COMMUNITY BANK", ""), ("JANE PARK DDS", "jane park"),
     ("PARKS & HOLLOWAY PLUMBING", "parks holloway"), ("HOLLOWAY & SONS PLUMBING", "holloway"), ("PASTOR LANE", "lane"),
     ("CAMINO REAL ESTATES", "real"), ("KESTREL REAL ESTATE", "kestrel"), ("KESTREL TOWN HALL", "kestrel"),
     ("KESTREL MOBILE HOME PARK", "kestrel"), ("KESTREL PHARMACY MOBILE", "kestrel mobile")],
)  # fmt: skip
def test_what_a_shop_is_called_is_told_from_what_it_is(says, names):
    assert own_names(says) == names.split()


@pytest.mark.parametrize(
    ("says", "places"),
    [("KESTREL PARK", ""), ("KESTREL VILLAGE APARTMENTS", ""), ("KESTREL HIGH SCHOOL", ""), ("CITY OF KESTREL", ""),
     ("LAKE KESTREL", ""), ("KESTREL BAPTIST CHURCH", ""), ("KESTREL FOR CITY COUNCIL", ""), ("KESTREL REALTY OPEN HOUSE", ""),
     ("KESTREL PHARMACY LAKE CITY", "city lake"), ("SOUTH GATE APARTMENTS KESTREL PROPERTIES", "gate south"),
     ("KESTREL CHURCH OF COLLEGE PARK", "college park"), ("KESTREL PARK CITY COUNCIL", "city park"),
     ("KESTREL PHARMACY COUNTRY CLUB", "club country"), ("UNION DENTAL DR KESTREL", "union")],
)  # fmt: skip
def test_a_town_with_an_everyday_name_is_told_from_what_a_place_is(says, places):
    assert loose_places(says) == set(places.split())


@pytest.mark.parametrize(
    ("kind", "text", "everyday"),
    [("other", "XII", True), ("other", "IIII", True), ("other", "IX X XI", True), ("house_number", "XII", False),
     ("business_name", "XII", False), ("other", "HOLLOWAY VIII", False), ("other", "XL", False), ("other", "12", False)],
)  # fmt: skip
def test_the_hours_on_a_clock_are_no_clue(kind, text, everyday):
    """Every numeral of a church clock was a clue of its own once, and some came back as small words (Dec 23)."""
    assert is_everyday(ClueFinding(kind, text, STOP)) is everyday


@pytest.mark.parametrize(
    "text",
    ["ONE WAY", "WRONG WAY", "ALL WAY", "GIVE WAY", "RIGHT OF WAY", "DRIVE THRU", "DRIVE-IN", "DRIVE SLOW", "ROAD WORK",
     "ROAD CLOSED", "PLACE ORDER HERE", "25 MPH DRIVE SLOWLY", "15 ROAD WORK"],
)  # fmt: skip
def test_road_orders_name_no_street(text):
    assert classify_ocr(text) not in HARD_TEXT_CLUES


@pytest.mark.parametrize(
    ("text", "kind"),
    [("ONE WAY EXAMPLE ST", "street_sign"), ("SAMPLE WAY", "street_sign"), ("EXAMPLE DRIVE", "street_sign"),
     ("101 EXAMPLE ST ONE WAY", "map_or_address_text"), ("APT 4B", "map_or_address_text"),
     ("Suite #210", "map_or_address_text"), ("Unit 7", "map_or_address_text"), ("25", "house_number")],
)  # fmt: skip
def test_a_street_or_unit_beside_an_order_still_counts(text, kind):
    assert classify_ocr(text) == kind


@pytest.mark.parametrize("kind", ["street_sign", "community_sign", "yard_sign", "house_number", "instruction_text"])
def test_the_words_decide_whatever_the_model_called_the_sign(kind):
    seen = {"kind": kind, "text": "STOP", "box_2d": [100, 100, 300, 250]}
    assert [(c.kind, c.text) for c in parse_spot(reply({"clues": [seen]})).clues] == [("other", "STOP")]
    attack = parse_attack_payload({"clues": [seen], "guesses": [{"lat": 1, "lon": 2}]})
    assert [c.kind for c in attack.clues] == ["other"]
    assert kind_of_writing(kind, "EXAMPLE ST") == kind


@pytest.mark.parametrize("kind", ["license_plate", "road_marking", "landmark"])
def test_a_plate_road_paint_or_a_landmark_stays_what_it_is(kind):
    assert kind_of_writing(kind, "STOP") == kind


class Map(FakeOsm):
    def __init__(self):
        super().__init__(set())
        self.asked = []

    async def confirm_clues(self, clues, *a, **k):
        clues = list(clues)
        self.asked += clues
        return await super().confirm_clues(clues, *a, **k)


def check(clues, osm=None) -> CheckPipeline:
    attack = AttackResult(Status.OK, clues=clues)
    return CheckPipeline(
        settings=Settings(providers="fake"), attacker=ScriptedAttacker(attack), scorer=FakeScorer(0.0), osm=osm or Map()
    )


async def test_a_photo_with_only_a_stop_sign_passes_and_lists_no_clue():
    osm = Map()
    out = await check([ClueFinding("other", "STOP", STOP)], osm).run(
        make_jpeg(), lat=LAT, lon=LON, ocr_texts=["ALL WAY", "ONE WAY", "HAPPY BIRTHDAY"]
    )
    assert out.verdict.passed and out.verdict.clues == [] and osm.asked == []


async def test_a_real_street_name_next_to_it_still_fails():
    out = await check([ClueFinding("other", "STOP", STOP)]).run(make_jpeg(), lat=LAT, lon=LON, ocr_texts=["ONE WAY EXAMPLE ST"])
    assert out.verdict.reasons == ["readable_location_text"] and len(out.verdict.clues) == 1


class Moves(FakePlanner):
    """Plans nothing itself and moves the photo to one look-alike place."""

    def __init__(self, decoy):
        self.decoy, self.asked = next(d for d in DECOYS if d.key == decoy), []

    async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
        self.asked += [c.box for c in candidates if c.source != "grid"]
        return Plan(status=Status.OK, edits=[], decoy=self.decoy)


@pytest.mark.parametrize(
    ("text", "decoy", "changed"),
    [("STOP", "uk", [CORNER]), ("STOP", "spain_med", [STOP, CORNER]), ("XII", "spain_med", [CORNER])],
)
async def test_the_fix_leaves_an_everyday_sign_alone_unless_it_says_something_else_abroad(text, decoy, changed):
    clues = [ClueFinding("other", text, STOP), ClueFinding("street_sign", "EXAMPLE ST", CORNER)]
    planner, editor = Moves(decoy), CountingEditor()
    lp = EditLoop(settings=Settings(providers="fake"), check=check([]), planner=planner, editor=editor, spotter=FakeSpotter(clues))
    out = await lp.run(make_jpeg(seed=1), lat=LAT, lon=LON, level="max")
    assert out.after.verdict.passed
    # A street sign's box grows a little to take in its whole blade, so compare the side it is on.
    assert {f.box.x0 < 0.5 for f in out.fixes} == {b is STOP for b in changed}
    assert planner.asked == [CORNER]  # and no close-up of it is paid for
