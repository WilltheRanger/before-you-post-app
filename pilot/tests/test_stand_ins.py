"""Stand-ins that point nowhere, also when a clue turns up late, a plate was only read in part or the map is down."""

import asyncio
import random

import numpy as np
import pytest

from byp.config import Settings
from byp.fix.cast import Cast
from byp.fix.edit_loop import EditLoop
from byp.fix.regions import Region
from byp.fix.standins import EVERY_TOWN, fake_house_number, lettering_leaks, plate_for
from byp.images import Box
from byp.osm import EitherMap
from byp.osm import Map as RealMap
from byp.pipeline import CheckPipeline
from byp.providers.base import AttackResult, ClueFinding, Status
from byp.providers.editor import EditResult
from byp.providers.fake import FakeOsm, FakeScorer
from byp.providers.planner import FakePlanner
from byp.providers.spotter import FakeSpotter

from .conftest import make_jpeg
from .test_bare import opened
from .test_edit_loop import CountingEditor, SequenceAttacker

LAT, LON = 10.0001, -140.3102
CORNER, LABEL = Box(0.1, 0.1, 0.3, 0.14), Box(0.6, 0.6, 0.8, 0.66)


async def test_an_address_found_after_a_sign_got_its_name_gets_no_number():
    # "4821 Oak St" is somebody's address in some town, whichever of the two was found first.
    c = Cast(None, None, None, random.Random(0))
    c.see([ClueFinding("street_sign", "EXAMPLE ST", CORNER)])
    assert (await c.write("street_sign", CORNER))[0].title() in EVERY_TOWN
    c.see([ClueFinding("map_or_address_text", "350 EXAMPLE ST", LABEL)])
    text, also = await c.write("map_or_address_text", LABEL)
    assert text and not any(ch.isdigit() for ch in text + also)


class Counted(random.Random):
    """Gives up on a search that would never end."""

    draws = 0

    def choice(self, seq):
        self.draws += 1
        assert self.draws < 50_000, "nothing found"
        return super().choice(seq)

    def randrange(self, *a):
        self.draws += 1
        assert self.draws < 50_000, "nothing found"
        return super().randrange(*a)


@pytest.mark.parametrize("read", ["12²", "①", "፩"])
def test_a_digit_that_is_no_plain_one_still_gets_a_made_up_number(read):
    made = fake_house_number(read, random.Random(0))
    assert made.isdecimal() and not lettering_leaks("house_number", made, read)


async def test_a_wall_of_letterboxes_uses_up_every_number_of_two_digits():
    c = Cast(None, LAT, LON, Counted(0))
    boxes = [Box(0.1 * (n % 10), 0.1 * (n // 10), 0.1 * (n % 10) + 0.05, 0.1 * (n // 10) + 0.05) for n in range(100)]
    whole = Box(0, 0, 1, 1)
    c.see([*(ClueFinding("house_number", f"{n:02}", b) for n, b in enumerate(boxes)), ClueFinding("license_plate", None, whole)])
    made = [(await c.write("house_number", b))[0] for b in boxes]
    numbers = [text for text in made if text.isdecimal()]
    assert len(numbers) == len(set(numbers)) > 50 and all(made)
    assert not any(lettering_leaks("house_number", text, f"{n:02}") for n, text in enumerate(made))
    # Whatever is made up for something around all of them has two digits of one of them next to each other.
    assert all([(await c.write(kind, whole))[0] for kind in ("house_number", "license_plate")])


@pytest.mark.parametrize("read", ["CA", "CA 12", "7CA"])
def test_a_plate_read_as_the_letters_every_plate_there_has_still_gets_a_stand_in(read):
    # Plates around Cape Town all begin with CA. One from elsewhere, read only as far as "CA 12", shares that
    # with each of them.
    made = plate_for("za", read, Counted(0))
    assert not lettering_leaks("license_plate", made, read)


class Map(FakeOsm):
    """Says ``found`` about any name it is asked for. None: it can't be reached."""

    def __init__(self, found):
        super().__init__(set())
        self.found = found

    async def confirm_clue(self, *a, **k):
        return self.found


def as_it_came(rgb):
    """Whether this is the photo that every test here sends, before anything was changed."""
    return np.array_equal(rgb, opened(make_jpeg(seed=1)))


class Reads:
    """Reads our own text back as it was lettered, ``made_up`` where the image model chose the words, and what the sign
    ``said`` in the photo as it came."""

    name = "reads"

    def __init__(self, made_up, said="WRENFIELD ROWERS"):
        self.made_up, self.said = made_up, said

    async def read(self, rgb, boxes, expected=()):
        if as_it_came(rgb):
            return Status.OK, [self.said] * len(boxes), 0.0
        return Status.OK, [f"{t} {a}".strip() or self.made_up for t, a in expected], 0.0


async def reworded(reader, osm, lat=LAT, lon=LON, kind="yard_sign", finders=(), beside=(), says="WRENFIELD ROWERS", editor=None):
    """One sign that is no number or street name, lettered and read back."""
    s, ed = Settings(providers="fake"), editor or CountingEditor()
    check = CheckPipeline(settings=s, attacker=SequenceAttacker([AttackResult(Status.OK)]), scorer=FakeScorer(0.0), osm=osm)
    lp = EditLoop(
        settings=s,
        check=check,
        planner=FakePlanner(),
        editor=ed,
        spotter=FakeSpotter([ClueFinding(kind, says, LABEL), *beside]),
        reader=reader,
        finders=finders,
        rng=random.Random(3),
    )
    return await lp.run(make_jpeg(seed=1), lat=lat, lon=lon), [w.generic for w in ed.letters]


async def test_our_words_from_the_round_before_are_no_real_sign_that_came_back_as_it_was():
    """A number is found later and lettered together with the yard sign that it touches. The image model leaves that one
    alone, because our words were on it already. It was asked once more, and the sign could end up plain."""
    beside = Box(LABEL.x0, LABEL.y1 - 0.001, LABEL.x1, LABEL.y1 + 0.06)

    class OnlyTheNewOne(CountingEditor):
        async def edit(self, rgb, edits, decoy, letters=()):
            out, now = await super().edit(rgb, edits, decoy, letters), rgb.copy()
            for x0, y0, x1, y1 in (w.box.to_pixels(*rgb.shape[1::-1]) for w in letters if w.kind == "house_number" or self.calls == 1):
                now[y0:y1, x0:x1] = out.rgb[y0:y1, x0:x1]
            return EditResult(Status.OK, rgb=now)

    s, ed = Settings(providers="fake"), OnlyTheNewOne()
    looks = [AttackResult(Status.OK, clues=[ClueFinding("house_number", "4821", beside)]), AttackResult(Status.OK)]
    lp = EditLoop(
        settings=s,
        check=CheckPipeline(settings=s, attacker=SequenceAttacker(looks), scorer=FakeScorer(0.0), osm=Map(False)),
        planner=FakePlanner(),
        editor=ed,
        spotter=FakeSpotter([ClueFinding("yard_sign", "WRENFIELD ROWERS", LABEL)]),
        reader=Reads("OAKDALE GARDENERS"),
        rng=random.Random(3),
    )
    out = await lp.run(make_jpeg(seed=1), lat=LAT, lon=LON)
    assert (ed.calls, out.made_plain) == (2, 0)
    assert {(f.kind, f.action) for f in out.fixes} == {("yard_sign", "swapped"), ("house_number", "swapped")}


async def worded(made_up, osm, lat=LAT, lon=LON, kind="yard_sign"):
    """Who chose the words each time a sign was lettered: the image model (True), which wrote ``made_up``, or us."""
    return (await reworded(Reads(made_up), osm, lat, lon, kind))[1]


@pytest.mark.parametrize(("found", "ours"), [(False, False), (True, True), (None, True)], ids=["absent", "near", "map down"])
async def test_wording_the_image_model_made_up_stays_only_if_the_map_says_no_such_place_is_near(found, ours):
    # Lettered once in the model's own words and, unless the map vouches for them, once more in everyday ones of ours.
    assert await worded("OAKDALE GARDENERS", Map(found)) == ([True, False] if ours else [True])


@pytest.mark.parametrize(("said", "stays"), [("OPEN HOUSE KELLER RANCH", False), (None, False), ("OPEN HOUSE", True)])
async def test_a_name_among_the_models_words_is_looked_up_in_the_original(said, stays):
    """Nobody had read it before the edit, so it was taken for one that the image model made up."""
    out, lettered = await reworded(Reads("OPEN HOUSE KELLER RANCH", said), Map(False), says="OPEN HOUSE")
    assert lettered == [True, False][: 1 if stays else 2] and [f.action for f in out.fixes] == ["swapped"]


@pytest.mark.parametrize(
    "wording",
    [
        "YARD SALE 350 EXAMPLE ST",
        "35A EXAMPLE ROAD",
        "FOR SALE 12 CHURCH CLOSE",
        "FOR SALE 12 MARKET SQUARE",
        "FOR SALE 12 PUBLIC SQUARE",
        "SE VENDE CALLE EJEMPLO 8",
        "GARDENERS XX9 9XX",
        "GARDENERS CALL 555-010-0199",
        "GARDENERS CALL (555)010-0199",
        "GARDENERS CALL 5550100199",
        "GARDENERS 01632 960 199",
        "01 99 00 55 01",
        "EXAMPLE.COM",
        "EXAMPLE.CO.UK",
        "GARDENERS.EXAMPLE",
        "INFO @ GARDENERS",
    ],
)
async def test_no_address_phone_number_or_website_the_image_model_made_up_stays(wording):
    # The check doesn't see what we put on a sign, and these lead to somebody, wherever that is.
    for kind in ("yard_sign", "map_or_address_text"):
        assert await worded(wording, Map(False), kind=kind) == [True, False]
        assert await worded(wording, Map(False), None, None, kind) == [True, False]
    assert await worded("OAKDALE GARDENERS", Map(False), None, None) == [True]


@pytest.mark.parametrize(
    "wording",
    [
        "2 HOUR PARKING 8AM TO 6PM",
        "OPEN 24 HOURS WALK IN",
        "OPEN MON-FRI 9AM-6PM SAT 10AM-4PM",
        "SPEED LIMIT 15 ONE WAY",
        "SALE 50% OFF",
        "0AKDALE GARDENERS",
    ],
)
async def test_hours_prices_and_a_misread_letter_are_no_reason_to_letter_a_sign_again(wording):
    assert await worded(wording, Map(False)) == [True]


@pytest.mark.parametrize("google", ["GARDENERS", ""])
async def test_a_phone_number_that_only_our_own_reader_sees_does_not_stay(google):
    class Ours:
        name, looks = "ours", 0

        def find(self, rgb):
            self.looks += 1
            x0, y0, x1, y1 = LABEL.to_pixels(rgb.shape[1], rgb.shape[0])
            as_it_came, plain = self.looks == 1, rgb[y0:y1, x0:x1].std() < 2
            return [] if as_it_came or plain else [Region("map_or_address_text", LABEL, "CALL 01632 960 199")]

    out, tries = await reworded(Reads(google), Map(False), finders=[Ours()])
    # The second time it is still there, below our own words.
    assert (tries, out.made_plain) == ([True, False], 1)


class Beside(Reads):
    """Something from beside the yard sign shows on it: ``{}`` is our own house number."""

    number = ""

    async def read(self, rgb, boxes, expected=()):
        if as_it_came(rgb):
            return await super().read(rgb, boxes, expected)
        self.number = next((t for t, _ in expected if t.isdigit()), self.number)
        return Status.OK, [t if t.isdigit() else f"{t or 'OAKDALE GARDENERS'} {self.made_up.format(self.number)}" for t, _ in expected], 0.0


DOOR = ClueFinding("house_number", "4821", Box(0.62, 0.3, 0.7, 0.36))


@pytest.mark.parametrize(("beside", "again"), [("{}", 0), ("{:.3}", 0), ("SPEED LIMIT 25", 1)])
async def test_a_number_beside_a_sign_does_not_empty_that(beside, again):
    out, tries = await reworded(Beside(beside), Map(False), beside=[DOOR])
    # Beside the model's own name another number can be an address. It can't beside the words that we asked for.
    assert (tries.count(False), [f.action for f in out.fixes]) == (1 + again, ["swapped", "swapped"])


@pytest.mark.parametrize("street", ["OAK ST", "CHURCH CLOSE", "CALLE EJEMPLO"])
async def test_our_own_house_number_makes_an_address_with_a_street_of_the_models(street):
    class Address(Beside):
        async def read(self, rgb, boxes, expected=()):
            status, reads, usd = await super().read(rgb, boxes, expected)
            return status, [t or r for r, (t, _) in zip(reads, expected)], usd

    _, tries = await reworded(Address("{} " + street), Map(False), beside=[DOOR])
    assert tries.count(False) == 2  # the plate, and the yard sign once more in our words


BESIDE = "4821,48,HOLLOWAY RD,CHURCH CLOSE,2ND AVE,DUNMORE BAKERY,DEER PARK,BRIDGE CITY,BELL,WU 48,CR 26,AVENUE A,48 BATH AVE"


@pytest.mark.parametrize("beside", BESIDE.split(","))
@pytest.mark.parametrize(("it_was", "stays"), [("{} OAK ST", False), ("OAK ST {}.", False), (None, False), ("OAK ST", True)])
async def test_what_only_shows_beside_our_street_name_is_looked_up_in_the_original(beside, it_was, stays):
    """Neither of the first looks had found it, and the map doesn't know every street. The photo once passed with it,
    because the check got the whole sign in one colour."""

    class Both(Reads):
        async def read(self, rgb, boxes, expected=()):
            return Status.OK, [f"{beside} {t}" if t else it_was and it_was.format(beside) for t, _ in expected], 0.0

    out, lettered = await reworded(Both(""), Map(False), kind="street_sign", says="OAK ST")
    assert (len(lettered), [f.action for f in out.fixes]) == ((1, ["swapped"]) if stays else (2, ["filled"]))


@pytest.mark.parametrize("beside", ["MAY", "LI", "WEST", "THE PARK FAMILY", "HOLLOWAY"])
@pytest.mark.parametrize(("it_was", "stays"), [("{} 4821", False), ("4821", True)])
async def test_a_family_that_only_shows_beside_our_number_is_looked_up_too(beside, it_was, stays):
    class Both(Reads):
        async def read(self, rgb, boxes, expected=()):
            return Status.OK, [f"{beside} {t}" if t else it_was.format(beside) for t, _ in expected], 0.0

    out, lettered = await reworded(Both(""), Map(False), kind="house_number", says="4821")
    assert (len(lettered), [f.action for f in out.fixes]) == ((1, ["swapped"]) if stays else (2, ["filled"]))


@pytest.mark.parametrize("beside", ["MAY", "HOLLOWAY RD", "STAIRS"])
async def test_a_plate_that_turns_out_to_say_more_gets_all_of_it_lettered(beside):
    """The second time only its digits were changed again, so it ended up blank."""

    class Both(Reads):
        async def read(self, rgb, boxes, expected=()):
            only_digits = len(seen) == 1
            return Status.OK, [f"{t or 4821} {beside}" if only_digits or not t else t for t, _ in expected], 0.0

    class Notes(CountingEditor):
        async def edit(self, rgb, edits, decoy, letters=()):
            seen.append([w.kind for w in letters])
            return await super().edit(rgb, edits, decoy, letters)

    seen = []
    out, _ = await reworded(Both(""), Map(False), kind="house_number", says="4821", editor=Notes())
    assert (seen, [f.action for f in out.fixes]) == ([["house_number"], ["map_or_address_text"]], ["swapped"])


NOTICES = "MAIN OFFICE,FIRST FLOOR,NO SOLICITATION,PRIVATE PROPERTY,NO DUMPING,STAFF ONLY,SIDE ENTRANCE,GARAGE SALE"


@pytest.mark.parametrize("beside", NOTICES.split(","))
async def test_a_notice_beside_a_number_that_nobody_had_read_costs_no_second_picture(beside):
    class Digits(Reads):
        async def read(self, rgb, boxes, expected=()):
            return Status.OK, [f"{t or 4821} {beside}" for t, _ in expected], 0.0

    out, lettered = await reworded(Digits(""), Map(False), kind="house_number", says="4821")
    assert len(lettered) == 1 and [f.action for f in out.fixes] == ["swapped"]


@pytest.mark.parametrize("beside", ["OPEN 24 HOURS", "PO BOX 118", "BUILDING 12", "OFFICE HOURS 10 TO 4"])
async def test_a_plate_with_another_number_on_it_gets_all_of_it_lettered(beside):
    """The image model was asked to change its digits only, left the other number, and the plate ended up blank."""

    class Obeys(CountingEditor):
        async def edit(self, rgb, edits, decoy, letters=()):
            asked.extend(w.kind for w in letters)
            return await super().edit(rgb, edits, decoy, letters)

    class Whole(Reads):
        async def read(self, rgb, boxes, expected=()):
            rest = f" {beside}" if asked[-1:] == ["house_number"] else ""
            return Status.OK, [f"{t}{rest}" if t else f"4821 {beside}" for t, _ in expected], 0.0

    asked = []
    out, _ = await reworded(Whole(""), Map(False), kind="house_number", says=f"4821 {beside}", editor=Obeys())
    assert (asked, [f.action for f in out.fixes]) == (["map_or_address_text"], ["swapped"])


@pytest.mark.parametrize(("says", "made_up"), [
    ("SOUTH GATE APARTMENTS KESTREL PROPERTIES", "SOUTH GATE APARTMENTS FERNDELL PROPERTIES"),
    ("VILLAGE DENTAL JANE HOLLOWAY DDS", "VILLAGE DENTAL PETRA FERNDELL"),
    ("KESTREL PHARMACY LAKE CITY", "FERNDELL PHARMACY LAKE CITY"),
])  # fmt: skip
async def test_a_place_with_an_everyday_name_does_not_stay_beside_a_new_one(says, made_up):
    """The words of SOUTH GATE were taken for ones that only say what the place is, and the photo passed with them."""
    out, lettered = await reworded(Reads(made_up, said=says), Map(False), kind="business_name", says=says)
    assert len(lettered) == 2 and (out.made_plain or made_up not in str(lettered))


@pytest.mark.parametrize("hours", ["OPEN 24 HOURS", "OPEN 7 DAYS", "SUNDAY WORSHIP 10 AM", "OPEN 24/7"])
async def test_opening_hours_are_no_address_that_the_image_model_made_up(hours):
    reader = Reads(f"FERNDELL BAKERY {hours}", said=f"HOLLOWAY BAKERY {hours}")
    out, lettered = await reworded(reader, Map(False), kind="business_name", says=f"HOLLOWAY BAKERY {hours}")
    assert len(lettered) == 1 and [f.action for f in out.fixes] == ["swapped"]


@pytest.mark.parametrize("ours_sees", ["FERNDELL BAKERY", "BAKERY", None])
@pytest.mark.parametrize(("says", "made_up", "tries"), [
    ("HOLLOWAY BAKERY", "FERNDELL BAKERY", 1),
    ("BAKERY", "FERNDELL BAKERY", 1),  # the first look missed the name
    ("HOLLOWAY BAKERY", "HOLLOWAY BAKERY", 2),
    ("BAKERY", "HOLLOWAY BAKERY", 2),
])  # fmt: skip
async def test_a_shop_may_stay_a_bakery_under_another_name(says, made_up, tries, ours_sees):
    """It was lettered twice for the one word that we had told the image model to keep, and ended up as OPEN."""

    class Own:
        name = "own"

        def find(self, rgb):
            return [] if ours_sees is None or as_it_came(rgb) else [Region("business_name", LABEL, ours_sees)]

    reader = Reads(made_up, said="HOLLOWAY BAKERY")
    out, lettered = await reworded(reader, Map(False), kind="business_name", says=says, finders=[Own()] if tries == 1 else ())
    assert (len(lettered), [f.action for f in out.fixes]) == (tries, ["swapped"])


async def test_a_number_one_digit_from_ours_is_not_ours_misread():
    class Both(Reads):
        real = ""

        async def read(self, rgb, boxes, expected=()):
            ours = next((t for t, _ in expected if t), "")
            self.real = self.real or ours[:-1] + str((int(ours[-1]) + 5) % 10)
            return Status.OK, [f"{t} {self.real}" for t, _ in expected], 0.0

    out, lettered = await reworded(Both(""), Map(False), kind="house_number", says="4821")
    assert (len(lettered), [f.action for f in out.fixes]) == (2, ["filled"])


ANY_TOWN = "NO OUTLET,DEAD END,DO NOT ENTER,ONE WAY,STOP 4-WAY,BIKE LANE,SPEED LIMIT 25,SNOW ROUTE,DEER CROSSING"
ANY_TOWN += ",DRUG FREE ZONE,NARROW BRIDGE,WEIGHT LIMIT 10 TONS,BRIDGE ICES BEFORE ROAD,SLOW CHILDREN AT PLAY,STREET CLEANING"
ANY_TOWN += ",NO TURN AROUND,SPEED HUMPS AHEAD,NO THRU TRUCKS,VIOLATORS WILL BE TOWED,PRIVATE ROAD,2 HOUR PARKING 8AM TO 6PM"
ANY_TOWN += ",2 HR PARKING 10:30AM TO 4PM,PRIVATE RD"
ANY_DOOR = "PUSH,DOORBELL,NO SOLICITING,NO JUNK MAIL,BEWARE OF DOG,PARCELS,US MAIL,SMILE YOU ARE ON CAMERA,MERRY CHRISTMAS"
ANY_DOOR += ",PLEASE KNOCK,LEASING OFFICE,PLEASE REMOVE SHOES,ARMED RESPONSE,PLEASE RING BELL"


@pytest.mark.parametrize("together", [False, True])
@pytest.mark.parametrize(
    ("kind", "says", "plate"),
    [("street_sign", "OAK ST", p) for p in ANY_TOWN.split(",")] + [("house_number", "4821", p) for p in ANY_DOOR.split(",")],
)
async def test_what_hangs_beside_such_signs_in_any_town_does_not_empty_one(kind, says, plate, together):
    """Whether or not the first look read the two together."""

    class Both(Reads):
        async def read(self, rgb, boxes, expected=()):
            return Status.OK, [f"{plate} {t or says}" for t, _ in expected], 0.0

    out, lettered = await reworded(Both(""), Map(False), kind=kind, says=f"{says} {plate}" if together else says)
    assert (len(lettered), [f.action for f in out.fixes]) == (1, ["swapped"])


@pytest.mark.parametrize("kind", ["yard_sign", "house_number"])
@pytest.mark.parametrize("said", ["EXAMPLE ST", "5937 EXAMPLE"])
async def test_the_words_of_one_sign_do_not_stay_on_another(said, kind):
    class Mixed(Reads):
        async def read(self, rgb, boxes, expected=()):
            if as_it_came(rgb):
                return await super().read(rgb, boxes, expected)
            mixed = [(not t and kind == "yard_sign") or (t.isdigit() and kind == "house_number") for t, _ in expected]
            return Status.OK, [said if m else f"{t} {a}".strip() or "GARDENERS" for m, (t, a) in zip(mixed, expected)], 0.0

    signs = [ClueFinding("street_sign", "EXAMPLE ST", CORNER), ClueFinding("house_number", "4821", Box(0.1, 0.6, 0.2, 0.66))]
    out, tries = await reworded(Mixed(""), Map(False), beside=signs)
    # The yard sign gets our own words then. The plate has the street's real name on it twice, so it is made plain.
    assert (len(tries), out.made_plain) == (4, 1 if kind == "house_number" else 0)


@pytest.mark.parametrize("kind", ["yard_sign", "map_or_address_text"])
@pytest.mark.parametrize(
    ("wording", "found"),
    [
        ("OAKDALE GARDENERS", True),
        ("OAKDALE GARDENERS", None),
        ("OAKDALE YARD SALE NOTICE WELCOME", True),
        ("GARDENERS CALL 555-010-0199", False),
        ("YARD SALE 350 EXAMPLE ST", False),
    ],
)
async def test_wording_that_was_turned_down_goes_even_if_the_second_try_leaves_it(wording, found, kind):
    class Unmoved(Reads):
        async def read(self, rgb, boxes, expected=()):
            return Status.OK, [self.made_up] * len(boxes), 0.0

    out, tries = await reworded(Unmoved(wording), Map(found), kind=kind)
    assert (tries, [f.action for f in out.fixes], out.made_plain) == ([True, False], ["filled"], 1)


@pytest.mark.parametrize("kind", ["yard_sign", "business_name", "community_sign"])
async def test_our_own_words_stay_misspelled_while_the_map_is_silent(kind):
    class Slips(Reads):
        async def read(self, rgb, boxes, expected=()):
            return Status.OK, [t[:1] + t[2:] if t else self.made_up for t, _ in expected], 0.0

    out, tries = await reworded(Slips("OAKDALE GARDENERS"), Map(None), kind=kind)
    assert (tries, [f.action for f in out.fixes]) == ([True, False], ["swapped"])


async def test_the_image_model_makes_up_no_words_in_another_script():
    # They would tell the country, and the check never sees them.
    assert await worded("ΑΡΤΟΣ ΚΑΙ ΜΕΛΙ", Map(False)) == [True, False]
    for text, ours in (("ХЛЕБ И МЁД", True), ("パンとはちみつ", True), ("PÃO & MEL Nº 1", False), ("ＢＲＥＡＤ 口", False)):
        c = Cast(None, LAT, LON, random.Random(0))
        c.see([ClueFinding("business_name", text, LABEL)])
        assert bool(await c.write("business_name", LABEL)) is ours


@pytest.mark.parametrize(
    ("kind", "real", "left"),
    [("street_sign", "例町1丁目", "例町"), ("street_sign", "EXAMPLE ST", "ПРИМЕРНАЯ"), ("house_number", "4821", "٤٨٢١")],
    ids=["part of a name", "the same name", "the same number"],
)
async def test_what_is_left_in_another_script_beside_our_own_text_is_seen(kind, real, left):
    class Leaves(Reads):
        async def read(self, rgb, boxes, expected=()):
            status, read, cost = await super().read(rgb, boxes, expected)
            return status, [f"{text} {left}" for text in read], cost

    s, ed = Settings(providers="fake"), CountingEditor()
    check = CheckPipeline(
        settings=s, attacker=SequenceAttacker([AttackResult(Status.OK)]), scorer=FakeScorer(0.0), osm=Map(False)
    )
    lp = EditLoop(
        settings=s,
        check=check,
        planner=FakePlanner(),
        editor=ed,
        spotter=FakeSpotter([ClueFinding(kind, real, LABEL)]),
        reader=Leaves(""),
        rng=random.Random(3),
    )
    out = await lp.run(make_jpeg(seed=1), lat=LAT, lon=LON)
    assert (len(ed.letters), out.made_plain) == (2, 1)


async def test_long_wording_is_looked_up_to_its_end():
    class Estates(RealMap):
        async def _any(self, *a):
            return []

        async def _signs(self, *a):
            return set(), {"Riverbend Estates"}

        _towns = _streets = _street_names = _any

    wording = "FRESH BREAD AND CUT FLOWERS EVERY MORNING FROM THE GARDENERS BEHIND THE OLD STONE BRIDGE AT"
    assert await worded(wording, Estates()) == [True]
    assert await worded(f"{wording} RIVERBEND ESTATES", Estates()) == [True, False]


class Down(RealMap):
    """Can't be reached until ``up``."""

    def __init__(self):
        self.asked, self.up = asyncio.Event(), False

    async def _any(self, *a):
        self.asked.set()
        return [] if self.up else None

    _towns = _streets = _signs = _street_names = _any


async def test_a_map_known_to_be_down_buys_no_wording_that_would_have_to_be_looked_up():
    class Planner(FakePlanner):
        async def plan(self, *a, **k):
            await osm.asked.wait()  # the check of the photo as it came asks while the clues are looked for
            await asyncio.sleep(0)
            return await super().plan(*a, **k)

    osm, s, ed = Down(), Settings(providers="fake"), CountingEditor()
    check = CheckPipeline(
        settings=s, attacker=SequenceAttacker([AttackResult(Status.OK)]), scorer=FakeScorer(0.0), osm=EitherMap(osm, osm)
    )
    clue = ClueFinding("yard_sign", "WRENFIELD ROWERS", LABEL)
    lp = EditLoop(
        settings=s,
        check=check,
        planner=Planner(),
        editor=ed,
        spotter=FakeSpotter([clue]),
        reader=Reads("OAKDALE GARDENERS"),
        rng=random.Random(3),
    )
    out = await lp.run(make_jpeg(seed=1), lat=LAT, lon=LON, compare=True)
    assert [w.generic for w in ed.letters] == [False] and not out.after.verdict.passed


async def test_the_image_model_words_other_signs_again_once_the_map_answers():
    down = Down()
    osm = EitherMap(down)
    here, nowhere = Cast(osm, LAT, LON, random.Random(0)), Cast(osm, None, None, random.Random(0))
    assert await here.write("yard_sign", LABEL) is None  # nobody has asked it anything yet
    assert await osm.nearby_towns(LAT, LON, 50, 60_000) == (None, None)
    assert (await here.write("yard_sign", LABEL))[0]
    # Words that nobody looks up may be the model's own.
    assert await here.write("utility_tag", LABEL) is None and await nowhere.write("yard_sign", LABEL) is None
    down.up = True
    await osm.nearby_towns(LAT, LON, 50, 60_000)
    assert await here.write("yard_sign", LABEL) is None
