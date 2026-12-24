"""One photo's stand-ins: consistent, unlike the real signs, and never a street near the user."""

import random
from collections import Counter

import pytest
from byp.fix.cast import SHORT_NAME, Cast
from byp.fix.edit_loop import DECOYS
from byp.fix.regions import is_notice
from byp.fix.standins import (
    US_STREETS,
    everyday_words,
    fake_house_number,
    lettering_leaks,
    plate_for,
    strange_names,
)
from byp.images import Box
from byp.names import close, ordinary, street, words
from byp.providers.base import ClueFinding
from byp.providers.fake import FakeOsm

LAT, LON = 10.0, -140.3
SPAIN = next(d for d in DECOYS if d.key == "spain_med")
A, B, C = Box(0.1, 0.1, 0.3, 0.14), Box(0.1, 0.16, 0.3, 0.2), Box(0.7, 0.6, 0.8, 0.63)


class Near(FakeOsm):
    """A map with these streets near the user (None: it can't be reached)."""

    def __init__(self, names):
        super().__init__()
        self.names, self.asked = names, 0

    async def streets_near(self, names, lat, lon, radius_m):
        self.asked += 1
        assert radius_m > 40_000  # 25 miles
        return self.names


def cast(*signs, near=frozenset(), seed=1, decoy=None, visit="") -> Cast:
    c = Cast(Near(near), LAT, LON, random.Random(seed), visit)
    c.see([ClueFinding(kind, text, box) for kind, text, box in signs])
    c.settle(decoy)
    return c


async def test_the_same_street_gets_the_same_name_on_every_sign():
    c = cast(("street_sign", "OAK ST", A), ("street_sign", "ELM AVE", B), ("street_sign", "Oak Street", C))
    (one, _), (two, _), (three, _) = [await c.write("street_sign", b) for b in (A, B, C)]
    assert one.lower() == three.lower() and street(one).core != street(two).core
    assert three == three.title() and one.isupper()  # each in its own sign's capitals
    assert c._osm.asked == 1  # one map question for the whole photo


async def test_the_two_signs_of_a_corner_post_agree():
    c = cast(("street_sign", "OAK ST", A), ("street_sign", "ELM AVE", B))
    (one, beside_one), (two, beside_two) = await c.write("street_sign", A), await c.write("street_sign", B)
    assert (one, two) == (beside_two, beside_one)
    # Also when neither could be read.
    c = cast(("street_sign", None, A), ("street_sign", None, B))
    (one, beside_one), (two, beside_two) = await c.write("street_sign", A), await c.write("street_sign", B)
    assert (one, two) == (beside_two, beside_one)


async def test_two_names_in_one_box_are_two_streets():
    c = cast(("street_sign", "OAK ST / ELM AVE", A), ("street_sign", "ELM AVE", C))
    one, two = await c.write("street_sign", A)
    assert street(one).core != street(two).core
    assert (await c.write("street_sign", C))[0] == two


@pytest.mark.parametrize("decoy", [None, SPAIN])
async def test_a_street_near_the_user_is_never_used(decoy):
    pool = SPAIN.names if decoy else US_STREETS
    free = {pool[3], pool[-1]}
    for seed in range(5):
        c = cast(("street_sign", "EXAMPLE CREEK DR", A), near=set(pool) - free, seed=seed, decoy=decoy)
        assert {n.lower() for n in await c.write("street_sign", A)} == {n.lower() for n in free}


@pytest.mark.parametrize("near", [None, set(US_STREETS)])
async def test_no_usable_name_gives_words_that_name_no_street(near):
    c = cast(("street_sign", "OAK ST", A), ("street_sign", "ELM AVE", C), near=near)
    assert await c.write("street_sign", A) == ("PRIVATE ROAD", "NO OUTLET")
    assert (await c.write("street_sign", C))[0] == "NO OUTLET"
    c = cast(("street_sign", "OAK ST", A), near=None, decoy=SPAIN)
    assert (await c.write("street_sign", A))[0] == "CAMINO PRIVADO"


async def test_names_like_the_real_ones_are_never_picked(monkeypatch):
    monkeypatch.setattr("byp.fix.cast.US_STREETS", ("Oak Dr", "Maple Ln", "Birch Ct"))
    for seed in range(20):
        c = cast(("street_sign", "OAK ST", A), ("yard_sign", "MAPLE AVE", C), seed=seed)
        assert street((await c.write("street_sign", A))[0]).core == "birch"


async def test_a_street_map_holds_nobody_else_up(monkeypatch):
    # When names ran low, each was compared with every street in the photo again, for every sign: 70 took 12 seconds.
    compared, rng = [], random.Random(0)
    monkeypatch.setattr("byp.fix.cast.close", lambda a, b: compared.append(a) or close(a, b))
    boxes = [Box(x / 10, y / 10, x / 10 + 0.08, y / 10 + 0.05) for x in range(10) for y in range(6)]
    names = ["".join(rng.choice("BDFGKLMNPRSTV") + rng.choice("AEIOU") for _ in range(3)) for _ in boxes]
    c = cast(*(("street_sign", f"{name} ST", box) for name, box in zip(names, boxes)))
    for box in boxes:
        await c.write("street_sign", box)
    assert len(compared) < len(US_STREETS) * 2 * len(boxes)  # each once, with the real names and the new ones


@pytest.mark.parametrize("in_a_visit", [False, True])
async def test_every_free_name_is_as_likely_as_any_other(in_a_visit):
    # A name that is taken first whenever it is free would say, each time another one is seen, that the user lives
    # near a street of that name.
    casts = [cast(("street_sign", "OAK ST", A), seed=i, visit=f"{i:032x}" if in_a_visit else "") for i in range(400)]
    seen = Counter([(await c.write("street_sign", A))[0] for c in casts])
    assert len(seen) > len(US_STREETS) / 2 and max(seen.values()) < 10


async def written(visit, *signs, seed, near=frozenset()):
    c = cast(*signs, seed=seed, near=near, visit=visit)
    return {text: (await c.write(kind, box))[0] for kind, text, box in signs}


SIGNS = ("street_sign", "OAK ST", A), ("street_sign", "ELM AVE", B), ("house_number", "4821", C)
CAR, SHOP = ("license_plate", "BCD 1234", Box(0.4, 0.8, 0.5, 0.83)), ("community_sign", "HARVEST WALK 5", Box(0.5, 0.1, 0.6, 0.2))
VISIT, ANOTHER = "0123456789abcdef" * 2, "f" * 32


async def test_the_photos_of_one_visit_agree():
    first = await written(VISIT, *SIGNS, CAR, seed=1)
    assert await written(VISIT, *SIGNS, CAR, seed=2) == first
    # In the next photo they are seen from the other side, one is gone, and other streets are near.
    here = {n for n in US_STREETS if n.upper() not in first.values()}
    near = set(random.Random(3).sample(sorted(here), len(here) // 2))
    second = await written(VISIT, CAR, SIGNS[2], SIGNS[0], seed=4, near=near)
    assert second.items() < first.items()
    for other in (await written(ANOTHER, *SIGNS, CAR, seed=1), await written("", *SIGNS, CAR, seed=1)):
        assert not set(other.values()) & set(first.values())


async def test_a_sign_nobody_could_read_is_not_the_same_sign_in_the_next_photo():
    signs = ("street_sign", None, A), ("house_number", None, C)
    seen = [await written(VISIT, *signs, seed=seed) for seed in range(12)]
    assert len({tuple(made.values()) for made in seen}) > 6


async def test_a_second_try_gets_other_words_in_a_visit_too():
    tries = set()
    for n in range(20):
        c = cast(SHOP, visit=f"{n:032x}")
        c._osm.silent = True  # the map gives no answer, so the first try gets everyday words as well
        tries.add((await c.write(SHOP[0], SHOP[2]))[0] == (await c.write(SHOP[0], SHOP[2], again=True))[0])
    assert False in tries


async def test_numbers_plates_and_addresses_agree_too():
    c = cast(
        ("house_number", "4821", A),
        ("house_number", "4821", B),
        ("map_or_address_text", "4821 OAK ST", C),
        ("street_sign", "OAK ST", Box(0.5, 0.1, 0.6, 0.13)),
        ("license_plate", "7ABC123", Box(0.1, 0.8, 0.2, 0.83)),
        ("license_plate", "7ABC 123", Box(0.5, 0.8, 0.6, 0.83)),
    )
    number, _ = await c.write("house_number", A)
    assert (await c.write("house_number", B))[0] == number
    sign, _ = await c.write("street_sign", Box(0.5, 0.1, 0.6, 0.13))
    assert (await c.write("map_or_address_text", C))[0] == f"{number} {sign}"
    plates = [(await c.write("license_plate", b))[0] for b in (Box(0.1, 0.8, 0.2, 0.83), Box(0.5, 0.8, 0.6, 0.83))]
    assert plates[0] == plates[1] != "7ABC123"


async def test_the_first_look_alike_place_stays():
    c = cast(("street_sign", "OAK ST", A), decoy=SPAIN)
    c.settle(next(d for d in DECOYS if d.key == "uk"))
    assert (await c.write("street_sign", A))[0].title() in {n.title() for n in SPAIN.names}


async def test_other_signs_are_reworded_first_and_get_everyday_words_on_a_second_try():
    c = cast(("yard_sign", "RIVERBEND FAIR", A))
    assert await c.write("yard_sign", A) is None
    text, _ = await c.write("yard_sign", A, again=True)
    assert text.isupper() and not lettering_leaks("yard_sign", text, "RIVERBEND FAIR")


SWEEPING = "NO PARKING THIS NEIGHBORHOOD THURSDAY 11AM TO 3PM STREET SWEEPING"


@pytest.mark.parametrize("kind", ["street_sign", "community_sign", "yard_sign"])
@pytest.mark.parametrize("decoy", [None, SPAIN])
@pytest.mark.parametrize("original", [SWEEPING, "No\nParking", "NO PARKING", "NO PARKING\nOAK ST"])
async def test_no_parking_keeps_its_words_and_loses_the_local_details(kind, decoy, original):
    c = cast((kind, original, A), ("street_sign", "OAK ST", C), decoy=decoy)
    for again in (False, True):
        text, also = await c.write(kind, A, again)
        assert (text, also) == ("NO PARKING", "")
        # The edit loop treats a parking notice mislabelled as a street as a community sign.
        written_kind = "community_sign" if kind == "street_sign" else kind
        assert ordinary(text) and not lettering_leaks(written_kind, text, original)
    if not decoy:
        assert (await c.write("street_sign", C))[0].split()[-1].title() in {n.split()[-1] for n in US_STREETS}


@pytest.mark.parametrize(
    "text, notice",
    [
        (SWEEPING, True),
        (SWEEPING.replace(" ", "\n"), True),
        ("TOW-AWAY ZONE", True),
        ("PERMIT PARKING ONLY", True),
        ("NO PARKING\nANY STREET\nIN THIS NEIGHBORHOOD", True),
        ("NO PARKING\nOAK ST", False),
        ("OAK ST NO PARKING", False),
        ("STREET SWEEPING LN", False),
        ("Parking Pl", False),
        ("OAK ST", False),
        ("RIVERBEND FAIR", False),
    ],
)
def test_a_notice_with_a_streets_name_on_it_is_still_a_street_sign(text, notice):
    assert is_notice(text) is notice


async def test_a_post_with_a_street_name_and_a_notice_keeps_a_street_name():
    c = cast(("street_sign", "OAK ST", A), ("yard_sign", SWEEPING, A))
    assert street((await c.write("street_sign", A))[0]).kind


@pytest.mark.parametrize(
    ("kind", "says"),
    [
        ("business_name", "KESTREL BAKERY"),
        ("business_name", "CHURCH"),  # a shop's name, whatever it is
        ("yard_sign", "WRENFIELD ROWERS"),
        ("street_sign", "OAK ST"),
        ("map_or_address_text", "4821 OAK ST"),
        ("house_number", "4821"),
    ],
)
@pytest.mark.parametrize("ban", [Box(0.4, 0.12, 0.54, 0.24), Box(0.4, 0.11, 0.48, 0.19)], ids=["at its edge", "inside"])
async def test_a_parking_ban_in_front_of_another_sign_is_a_sign_of_its_own(ban, kind, says):
    """Both were taken for a ban, or neither, and the photo couldn't be fixed."""
    sign = Box(0.1, 0.1, 0.5, 0.2)
    c = cast((kind, says, sign), ("community_sign", "NO PARKING THURSDAY", ban))
    assert c.no_parking(ban) and not c.no_parking(sign) and not c.notice(sign)
    assert (await c.write("community_sign", ban))[0] == "NO PARKING" != (await c.write(kind, sign) or [""])[0]


def test_a_parking_ban_that_was_read_in_pieces_is_one_ban():
    c = cast(("community_sign", "TOW AWAY ZONE 8AM 6PM", A), ("yard_sign", "NO PARKING", Box(0.1, 0.1, 0.3, 0.115)))
    assert c.no_parking(A)


@pytest.mark.parametrize("kind", ["house_number", "map_or_address_text"])
@pytest.mark.parametrize("real", ["4821 OAK ST", "4821\nOAK ST", "OAK ST 4821", "12A OAK ST", ("4821", "OAK ST")])
async def test_a_plate_with_its_street_on_it_gets_our_number_and_our_street(kind, real):
    """Asked for other digits, the image model left the street."""
    top, below = Box(0.1, 0.1, 0.3, 0.12), Box(0.12, 0.12, 0.28, 0.14)
    signs = [(kind, real, A)] if isinstance(real, str) else [(kind, None, A), (kind, real[0], top), ("street_sign", real[1], below)]
    c = cast(*signs, ("street_sign", "OAK ST", C))
    (made, _), (blade, _) = await c.write(kind, A), await c.write("street_sign", C)
    number, _, name = made.partition(" ")
    assert number.isdigit() and street(name).core == street(blade).core
    assert not any(lettering_leaks(kind, made, said) for said in c.readings(A))


@pytest.mark.parametrize("language", ["English", "Spanish"])
@pytest.mark.parametrize("kind", ["business_name", "yard_sign", "community_sign", "bin_hauler", "utility_tag"])
def test_our_everyday_words_are_not_the_ones_on_the_sign(kind, language):
    # (A bin in Spain has only one wording.)
    says = {everyday_words(kind, language, random.Random(n)) for n in range(30)}
    for real in says if len(says) > 1 else ():
        assert not any(set(words(everyday_words(kind, language, random.Random(n), real))) & set(words(real)) for n in range(30))


async def test_a_second_try_uses_a_short_name():
    long = {n for n in SPAIN.names if len(n) > SHORT_NAME}
    assert long and len(long) < len(SPAIN.names)
    for seed in range(10):
        c = cast(("street_sign", "OAK ST", A), decoy=SPAIN, seed=seed)
        first, _ = await c.write("street_sign", A)
        second, _ = await c.write("street_sign", A, again=True)
        assert len(second) <= SHORT_NAME and (second == first or len(first) > SHORT_NAME)
        address, _ = await cast(("house_number", "4821 OAK ST", A), decoy=SPAIN, seed=seed).write("house_number", A, again=True)
        assert len(address.partition(" ")[2]) <= SHORT_NAME


@pytest.mark.parametrize("kind", ["house_number", "street_sign"])
async def test_a_street_shown_twice_keeps_one_name(kind):
    """The second sign got a shorter one on its second try, so the photo had two names for one street."""
    says = "4821 OAK ST" if kind == "house_number" else "OAK ST"
    for seed in range(10):
        c = cast(("street_sign", "OAK ST", A), (kind, says, C), decoy=SPAIN, seed=seed)
        name, _ = await c.write("street_sign", A)
        await c.write(kind, C)
        again, _ = await c.write(kind, C, again=True)
        assert again.endswith(name)


def test_a_made_up_number_is_never_near_the_real_one():
    rng = random.Random(0)
    for real in ("4821", "17", "7", "350", "12045", "221B"):
        n = int("".join(c for c in real if c.isdigit()))
        for _ in range(3000):
            made = fake_house_number(real, rng)
            assert abs(int(made) - n) >= 10 ** (len(made) - 1) // 2
            assert not lettering_leaks("house_number", made, real)


def test_a_made_up_plate_shares_no_long_part_with_the_real_one():
    rng = random.Random(0)
    assert all(not lettering_leaks("license_plate", plate_for("us", "BCD1234", rng), "BCD1234") for _ in range(3000))


@pytest.mark.parametrize("place", [d for d in DECOYS if d.names], ids=lambda d: d.key)
def test_every_look_alike_place_has_names_to_spare(place):
    # With a dozen names, many of them also found near the user, few were left, and anyone who read
    # this code could guess them.
    assert len({street(n).core for n in place.names}) >= 25
    assert sum(len(n) <= SHORT_NAME for n in place.names) >= 3  # for second tries on small signs


@pytest.mark.parametrize(
    ("kind", "read", "real", "leaks"),
    [
        # One right name out of two, short ones included.
        ("street_sign", "OAK ST WASHINGTON AVE", "OAK ST\nHICKORY AVE", True),
        ("street_sign", "PARK AVE", "PARK AVE", True),
        ("street_sign", "2ND ST", "SECOND ST", True),
        ("street_sign", "OAK S1", "OAK ST", True),
        ("street_sign", "HICKRY AVE", "HICKORY AVE", True),
        ("street_sign", "SPRUCE TER", "OAK ST\nHICKORY AVE", False),
        ("street_sign", "LAURL ST", "OAK ST", False),
        # Part of a number is as good as all of it.
        ("house_number", "482", "4821", True),
        ("house_number", "14821", "4821", True),
        ("house_number", "4377", "4821", False),
        # Two doors in one box are two numbers. Behind one new number, the other went unseen.
        ("house_number", "7350 4823", "4821 4823", True),
        ("house_number", "4821", "4821 4823", True),
        ("house_number", "7350 482", "4821 4823", True),
        ("house_number", "7350 6118", "4821 4823", False),
        ("house_number", "48 21", "4821", True),
        ("license_plate", "7ABC", "7ABC123", True),
        ("license_plate", "3XKD902", "7ABC123", False),
        # Words found on signs everywhere are nobody's secret: these used to end up blank.
        ("yard_sign", "NO PARKING ANYTIME", "NO PARKING ANYTIME", False),
        ("yard_sign", "NO PARKING 8AM TO 6PM TOW AWAY", "NO PARKING 8AM TO 6PM TOW AWAY", False),
        ("community_sign", "WELCOME TO RIVERBEND", "RIVERBEND ESTATES", True),
        ("business_name", "OPEN CAFE", "HOLLOWAY CAFE", False),
        ("yard_sign", "CALL 555 0134", "CALL 555 0199", True),
        # One name that is left among other words, or nearly.
        ("business_name", "KESTRE COFFEE", "KESTREL BAKERY", True),
        ("yard_sign", "WRENFIEL GARDEN CLUB SUMMER FAIR", "WRENFIELD ROWERS", True),
        ("community_sign", "DUNMORES HOME OF THE EAGLES", "DUNMORE ELEMENTARY SCHOOL HOME OF THE HAWKS", True),
        ("yard_sign", "FRESH BREAD AND FLOWERS", "WRENFIELD ROWERS", False),
        # A street or a station can be called what is on signs everywhere.
        ("community_sign", "CHURCH ST PARKING", "CHURCH ST PARKING", True),
        ("business_name", "2ND ST MARKET", "2ND ST MARKET", True),
        ("community_sign", "SOUTH STATION", "SOUTH STATION", True),
        ("community_sign", "PRIVATE DRIVE ONE WAY FIRE LANE", "PRIVATE DRIVE ONE WAY FIRE LANE", False),
        ("community_sign", "WELCOME TO PARK CITY", "WELCOME TO PARK CITY", True),
        ("community_sign", "WELCOME TO VILLAGE CROSSING", "VILLAGE CROSSING APARTMENTS", True),
        ("yard_sign", "HOUSE FOR SALE", "HOUSE FOR RENT", False),
        ("community_sign", "WELCOME TO THE GROVE", "THE GROVE", True),
        ("business_name", "PARK", "PARK", True),
        ("business_name", "H-E-B", "H-E-B", True),
        ("map_or_address_text", "LI 9916", "LI 4821", True),
        ("map_or_address_text", "US MAIL 9916", "US MAIL 4821", False),
        ("house_number", "MAY 9916", "MAY 4821", True),
        ("house_number", "9916 WEST", "4821 WEST", True),
        ("house_number", "9916 B", "4821 B", False),
        ("house_number", "9916 LEASING OFFICE", "4821 LEASING OFFICE", False),
        ("house_number", "US MAIL MAY 9916", "US MAIL MAY 4821", True),
        ("house_number", "9916 HILLSIDE AVENUE", "4821 HOLLOWAY AVENUE", False),
        ("house_number", "9916 COURT", "4821 COURT", True),
        # The number of a flat is no door's.
        ("house_number", "9916 APT 2", "4821 APT 2", False),
        ("house_number", "9916 1/2", "4821 1/2", False),
        ("map_or_address_text", "9916 LOCUST ST APT 2", "4821 HOLLOWAY RD APT 2", False),
        ("house_number", "7 35", "7 12", True),
        # One that a sign begins with is, whatever longer number follows.
        ("map_or_address_text", "7 LOCUST ST 40213", "7 HOLLOWAY RD 28801", True),
        ("house_number", "7 1951", "7 1924", True),
        ("house_number", "9 1951", "7 1924", False),
        # Plain words may stay beside a new name, as the image model was told. On their own they may be the name.
        ("business_name", "FERNDELL BAKERY", "HOLLOWAY BAKERY", False),
        ("business_name", "FERNDELL BAKERY", ["BAKERY", "HOLLOWAY BAKERY"], False),
        ("community_sign", "FERNDELL APARTMENTS LEASING OFFICE", "HOLLOWAY APARTMENTS LEASING OFFICE", False),
        ("community_sign", "FERNDELL PARK DOGS MUST BE ON LEASH", "HOLLOWAY PARK DOGS MUST BE ON LEASH", False),
        ("yard_sign", "FERNDELL FOR SHERIFF", "HOLLOWAY FOR SHERIFF", False),
        ("yard_sign", "MARY FLOWERS FOR SHERIFF", "JANE FLOWERS FOR SHERIFF", True),
        ("yard_sign", "ELECT MARY PARK", "ELECT JANE PARK", True),
        ("business_name", "FERNDELL FLOWER SHOP", "HOLLOWAY FLOWER SHOP", False),
        ("yard_sign", "FERNDELL ROOFING CALL 555 0134", "HOLLOWAY ROOFING CALL 555 0134", True),
        ("business_name", "HOLLOWAY BAKERY OPEN", "HOLLOWAY BAKERY", True),
        ("business_name", "FERNDELL AND KESTREL BAKERY", "HOLLOWAY AND KESTREL BAKERY", True),
        ("business_name", "CITY PIZZA FERNDELL", "CITY PIZZA", True),
        ("business_name", "BAKERY", "HOLLOWAY BAKERY", True),
        ("community_sign", "VILLAGE CROSSING LTI", "VILLAGE CROSSING IIL", True),
        # A town, a gate or a family with an everyday name is still one beside a new name.
        ("community_sign", "SOUTH GATE APARTMENTS FERNDELL PROPERTIES", "SOUTH GATE APARTMENTS KESTREL PROPERTIES", True),
        ("business_name", "VILLAGE DENTAL PETRA FERNDELL", "VILLAGE DENTAL JANE HOLLOWAY DDS", True),
        ("business_name", "VILLAGE DENTAL GENTLE SMILES", "VILLAGE DENTAL VILLAGEDENTAL.COM", True),
        ("community_sign", "FERNDELL BAPTIST CHURCH OF COLLEGE PARK", "KESTREL BAPTIST CHURCH OF COLLEGE PARK", True),
        ("business_name", "FERNDELL PHARMACY LAKE CITY", "KESTREL PHARMACY LAKE CITY", True),
        ("business_name", "FERNDELL PHARMACY LAKE CITY", ["KESTREL PHARMACY", "LAKE CITY"], True),
        ("community_sign", "LAKE ELEMENTARY SCHOOL HOME OF THE OTTERS", "LAKE ELEMENTARY SCHOOL HOME OF THE HAWKS", True),
        ("yard_sign", "FERNDELL FOR MAYOR OF UNION", "OLSON FOR MAYOR OF UNION", True),
        ("yard_sign", "PETRA SWEET FOR SHERIFF", "JANE SWEET FOR SHERIFF", True),
        ("yard_sign", "FOR SALE PETRA CASH REALTY", "FOR SALE JANE CASH REALTY", True),
        ("business_name", "PARKS AND FERNDELL PLUMBING", "PARKS & HOLLOWAY PLUMBING", True),
        ("business_name", "FERNDELL AND PARKS PLUMBING", "HOLLOWAY AND PARKS PLUMBING", True),
        ("business_name", "PETRA PARK DENTIST", "JANE PARK DDS FAMILY DENTISTRY", True),
        ("community_sign", "ALL WELCOME PASTOR LANE", "KESTREL CHAPEL PASTOR LANE", True),
        # The same words when they only say what the place is.
        ("community_sign", "FERNDELL PARK", "KESTREL PARK", False),
        ("community_sign", "FERNDELL PARK", ["PARK", "KESTREL PARK"], False),
        ("community_sign", "CITY OF FERNDELL", "CITY OF HOLLOWAY", False),
        ("community_sign", "LAKE FERNDELL", "LAKE KESTREL", False),
        ("community_sign", "FERNDELL HIGH SCHOOL", "KESTREL HIGH SCHOOL", False),
        ("community_sign", "ST CLARE HIGH SCHOOL", "ST MARY HIGH SCHOOL", False),
        ("community_sign", "FERNDELL LAKE ESTATES", "KESTREL LAKE ESTATES", False),
        ("community_sign", "TOWN OF FERNDELL TOWN HALL", "TOWN OF HOLLOWAY TOWN HALL", False),
        ("business_name", "FERNDELL REAL ESTATE", "KESTREL REAL ESTATE", False),
        ("business_name", "FERNDELL ANIMAL HOSPITAL", "KESTREL ANIMAL HOSPITAL", False),
        ("business_name", "FERNDELL AND SONS PLUMBING", "HOLLOWAY & SONS PLUMBING", False),
        ("business_name", "FERNDELL LAUNDROMAT OPEN 24 HOURS", "HOLLOWAY LAUNDROMAT OPEN 24 HOURS", False),
        ("yard_sign", "FERNDELL FOR CITY COUNCIL", "HOLLOWAY FOR CITY COUNCIL", False),
        ("yard_sign", "FERNDELL REALTY OPEN HOUSE", "HOLLOWAY REALTY OPEN HOUSE", False),
        # NO OUTLET hangs under a street's name anywhere. It once made a sign blank that was right.
        ("street_sign", "LOCUST ST NO OUTLET", "HOLLOWAY RD NO OUTLET", False),
        ("street_sign", "LOCUST ST DEER XING", "HOLLOWAY RD DEER XING", False),
        ("street_sign", "LOCUST ST DEER PARK", "HOLLOWAY RD DEER PARK", True),
        ("street_sign", "LOCUST ST WELCOME LN", "HOLLOWAY RD WELCOME LN", True),
        ("street_sign", "LOCUST ST PRIVATE RD", "HOLLOWAY RD PRIVATE RD", False),
        ("street_sign", "LOCUST ST AVENUE A", "HOLLOWAY RD AVENUE A", True),
        ("street_sign", "LOCUST ST CR 26", "HOLLOWAY RD CR 26", True),
        # A plate that says more than its number.
        ("house_number", "9916 HOLLOWAY RD", "4821 HOLLOWAY RD", True),
        ("house_number", "9916 CHURCH ST", "4821 CHURCH ST", True),
        ("house_number", "9916 WELCOME", "4821 WELCOME", False),
        # However short, a number in front of a street is on somebody's door.
        ("map_or_address_text", "12 LOCUST ST", "12 HOLLOWAY RD", True),
        ("map_or_address_text", "7 LOCUST ST", "7 HOLLOWAY RD", True),
        ("map_or_address_text", "12 LOCUST ST", "12A HOLLOWAY RD", True),
        ("street_sign", "48 LOCUST ST", "48 HOLLOWAY RD", True),
        ("map_or_address_text", "48 LOCUST ST", "48 BATH AVE", True),
        ("map_or_address_text", "12 LOCUST ST", "12 FT GREENE PL", True),
        ("yard_sign", "2 HOUR PARKING 8AM TO 6PM", "2 HOUR PARKING 8AM TO 6PM", False),
        ("community_sign", "SPEED LIMIT 25 ONE WAY", "SPEED LIMIT 25 ONE WAY", False),
        # Nobody could read the real one: only our own text is known to be fine.
        ("house_number", "4821", None, True),
        ("house_number", "4821", "", False),
        ("street_sign", "", None, False),
        ("street_sign", None, "OAK ST", True),
    ],
)
def test_what_a_lettered_sign_may_say(kind, read, real, leaks):
    assert lettering_leaks(kind, read, real) is leaks


def test_our_own_text_is_fine_even_when_the_real_sign_is_unknown():
    assert not lettering_leaks("house_number", "9034", None, ours=True)


def test_cut_off_pieces_of_our_own_names_are_not_strangers():
    assert strange_names("SPRUCE TER JACKS", "SPRUCE TER", "JACKSON LN") == []
    assert strange_names("SPRUCE TER HOLLOWAY RD", "SPRUCE TER", "JACKSON LN") == ["holloway rd"]
