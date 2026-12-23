"""Shops, churches, gates and yards: the real words that may stay on a sign beside a made-up name."""

import re
import time

import pytest

from byp.fix.standins import lettering_leaks
from byp.wording import loose_words, own_names

# <...> is what the image model changed. It left the rest as it was.
SOMEBODY_STILL = """
business_name|DR <JANE> LI FAMILY DENTISTRY
business_name|<TERRY> FLOWERS INSURANCE AGENCY
business_name|<JANE> POST ATTORNEY AT LAW
business_name|<JANE> M BARBER MD
business_name|LANE-<HOLLOWAY> FUNERAL HOME
business_name|<HOLLOWAY> + LANE LAW
business_name|BARBER & SONS PLUMBING <KESTREL>
business_name|SMILE DENTAL STUDIO <JANE> <HOLLOWAY> DDS
business_name|CAMPUS PHARMACY <JANE> <HOLLOWAY>
business_name|THE COFFEE HOUSE <JANE> <HOLLOWAY>
business_name|YARD HOUSE <KESTREL> PLAZA
business_name|<KESTREL> PHARMACY LAKE CITY
business_name|<KESTREL> REALTY ARTS DISTRICT
business_name|<KESTREL> CAFE ON 2ND
business_name|<KESTREL> PLAZA THE TILE SHOP
business_name|THE TILE SHOP AT <KESTREL> PLAZA
business_name|<KESTREL> MARKETPLACE PIZZA INN
business_name|PIZZA INN MANAGER <JANE> <HOLLOWAY>
business_name|NURSERY AVE <KESTREL> DENTAL
business_name|BAKERY OF <HOLLOWAY>, OR 97201
business_name|<KESTREL> PLAZA PIZZA INN
business_name|<KESTREL> PLAZA DEAD END BBQ
business_name|<KESTREL> PLAZA Q NAILS
business_name|<KESTREL> PLAZA PHO 88
business_name|MIDNIGHT DINER <KESTREL> PLAZA
business_name|MONDAY MOTORS <JANE> <HOLLOWAY>
business_name|A & J AUTO REPAIR <KESTREL> PLAZA
business_name|A-1 PLUMBING <HOLLOWAY>
business_name|BARBER'S HARDWARE <KESTREL> PLAZA
business_name|<HOLLOWAY> & BOWLING ATTORNEYS
community_sign|<KESTREL> BAPTIST CHURCH PASTOR <JANE> PARKS
community_sign|PASTORS <JANE> & <TERRY> PARK
community_sign|CONGRATULATIONS <JANE> PARK
community_sign|COUNCIL MEMBER <JANE> PARKS
community_sign|<KESTREL> SCHOOL HAPPY BIRTHDAY COACH FRIDAY
community_sign|MIDNIGHT BAPTIST CHURCH PASTOR <JANE> <HOLLOWAY>
community_sign|<KESTREL> HIGH SCHOOL HOME OF THE BUILDERS
community_sign|OPEN DOOR BAPTIST CHURCH PASTOR <JANE> <HOLLOWAY>
community_sign|LIVING WATER LUTHERAN CHURCH PASTOR <JANE> <HOLLOWAY>
community_sign|<KESTREL> BAPTIST CHURCH PASTOR <TERRY> LANE
community_sign|<KESTREL> BAPTIST CHURCH OF COLLEGE PARK
community_sign|THE PRESERVE APARTMENTS <KESTREL> PROPERTIES
community_sign|GARDEN DISTRICT APARTMENTS <KESTREL> PROPERTIES
community_sign|THE VILLAGE AT <KESTREL>
community_sign|SUN CITY HALL MAYOR <JANE> <HOLLOWAY>
yard_sign|ELECT <TERRY> WEST SHERIFF
yard_sign|VOTE LANE <KESTREL> CITY COUNCIL
yard_sign|<JANE> PARK FOR SHERIFF
yard_sign|<JANE> FRIDAY REGISTER OF DEEDS
yard_sign|<JANE> FRIDAY REALTY
yard_sign|<KESTREL> REALTY <JANE> POST
yard_sign|<KESTREL> REALTY <JANE> PARK OPEN HOUSE
yard_sign|VOTE <JANE> STREET
yard_sign|<JANE> BOWLING FOR TOWN BOARD
utility_tag|<KESTREL> ELECTRIC POINT PLEASANT
bin_hauler|<KESTREL> WASTE PARK CITY
"""
ONLY_WHAT_IT_IS = """
business_name|<HOLLOWAY> BAKERY OPEN 7 DAYS
business_name|<HOLLOWAY> LAUNDROMAT OPEN 24 HOURS MON-FRI 9-5 SUN CLOSED
business_name|<KESTREL> COFFEE HOUSE
business_name|<HOLLOWAY> & SONS PLUMBING HEATING AND AIR CONDITIONING
business_name|<HOLLOWAY> FAMILY DENTISTRY NEW PATIENTS WELCOME
business_name|<KESTREL> MARKET FRESH FRUIT COLD BEER ICE
business_name|<KESTREL> REAL ESTATE
business_name|<HOLLOWAY> & ASSOCIATES INJURY ATTORNEYS
business_name|<KESTREL> ANIMAL HOSPITAL
business_name|<HOLLOWAY> FUNERAL HOME AND CHAPEL
business_name|PANADERIA <HOLLOWAY> ABIERTO
business_name|<HOLLOWAY> PHARMACY OPEN 9:30 A.M. TO 8 P.M.
business_name|<KESTREL> PLAZA OPEN SUNDAYS
business_name|FAMILY DENTISTRY <JANE> <HOLLOWAY> D.D.S.
community_sign|<KESTREL> PARK DOGS MUST BE ON LEASH
community_sign|<KESTREL> PARK OPEN DAWN TO DUSK
community_sign|CITY OF <HOLLOWAY> PARKS AND RECREATION
community_sign|TOWN OF <HOLLOWAY> TOWN HALL
community_sign|LAKE <KESTREL>
community_sign|<KESTREL> LAKE ESTATES PRIVATE COMMUNITY NO SOLICITING
community_sign|<KESTREL> VILLAGE APARTMENTS NOW LEASING ONE AND TWO BEDROOMS
community_sign|<KESTREL> BAPTIST CHURCH ALL ARE WELCOME SUNDAY WORSHIP 10 AM
community_sign|<KESTREL> LUTHERAN CHURCH PASTOR REV <JANE> <HOLLOWAY>
community_sign|<KESTREL> ELEMENTARY SCHOOL PRINCIPAL <JANE> <HOLLOWAY>
community_sign|ST <MARY> HIGH SCHOOL
community_sign|<HOLLOWAY> HIGH SCHOOL HOME OF THE <KESTRELS>
community_sign|<HOLLOWAY> SCHOOL DRUG FREE ZONE
community_sign|<KESTREL> MOBILE HOME PARK
community_sign|<JANE> <HOLLOWAY> MEMORIAL PLAYGROUND
community_sign|<KESTREL> COUNTY TAX ASSESSOR
yard_sign|<HOLLOWAY> FOR CITY COUNCIL
yard_sign|<HOLLOWAY> FOR PRESIDENT
yard_sign|RE-ELECT JUDGE <HOLLOWAY>
yard_sign|<HOLLOWAY> REALTY OPEN HOUSE SUNDAY 1-4
yard_sign|<HOLLOWAY> ROOFING FREE ESTIMATES
yard_sign|PROUD <KESTREL> GRADUATE
utility_tag|<KESTREL> ELECTRIC HIGH VOLTAGE KEEP OUT
bin_hauler|<KESTREL> WASTE NO HOT ASHES
"""


def signs(text: str) -> list:
    """The kind of each sign, what it said and what the image model made of it."""
    out = []
    for line in text.strip().splitlines():
        kind, says = line.split("|")
        names = iter("FERNDELL TILBROOK WINSLOW".split())
        now = re.sub(r"<[^>]+>", lambda m: next(names), says)
        out.append(pytest.param(kind, re.sub("[<>]", "", says), now, id=says))
    return out


@pytest.mark.parametrize(("kind", "real", "now"), signs(SOMEBODY_STILL))
def test_a_name_made_of_everyday_words_may_not_stay_beside_a_new_one(kind, real, now):
    """Only one name of two was changed, and the other passed for a description (Dec 23)."""
    assert lettering_leaks(kind, now, real)


@pytest.mark.parametrize(("kind", "real", "now"), signs(ONLY_WHAT_IT_IS))
def test_words_that_only_say_what_a_place_is_may_stay(kind, real, now):
    """Each of these cost a second picture, and some signs lost their words altogether."""
    assert not lettering_leaks(kind, now, real)


@pytest.mark.parametrize(
    ("says", "names"),
    [("HOLLOWAY BAKERY OPEN SUNDAYS", "holloway"), ("OLSON FOR SHERIFF", "olson"),
     ("KESTREL HILL HIGH SCHOOL", "kestrel hill"),
     ("DAYS INN", ""), ("OPEN DOOR CAFE", ""), ("HOLLOWAY & SONS PLUMBING", "holloway"), ("H-E-B", "h e b"),
     ("J & K PLUMBING", "j k"), ("HOLLOWAY PLUMBING A", "holloway"), ("BAKERY OF HOLLOWAY OR", "holloway or"),
     ("A & J PLUMBING", "a j"), ("SALON M", "m"), ("KESTREL APARTMENTS UNIT B", "kestrel"),
     ("BARBER'S HARDWARE", "barbers"), ("CHILDREN'S DENTISTRY", ""), ("MEN'S SHOES", ""),
     ("JANE HOLLOWAY MD FAMILY PHYSICIAN", "jane holloway"), ("HOLLOWAY BAKERY 555 0134", "holloway"), ("", "")],
)  # fmt: skip
def test_some_words_can_only_be_a_name(says, names):
    assert own_names(says) == names.split()


@pytest.mark.parametrize(
    ("kind", "says", "loose"),
    [("community_sign", "KESTREL PARK", ""), ("yard_sign", "KESTREL PARK", "park"), ("business_name", "KESTREL PARK", "park"),
     ("business_name", "KESTREL PHARMACY LAKE CITY", "lake"), ("community_sign", "KESTREL PARK CITY COUNCIL", "park"),
     ("community_sign", "PASTOR JANE M PARK", "park"), ("yard_sign", "JANE PARK FOR SHERIFF", "park"),
     ("business_name", "THE DINER KESTREL PLAZA", "diner"), ("business_name", "KESTREL COFFEE NURSERY RD", "nursery rd"),
     ("business_name", "GRILL AND KESTREL PLUMBING", "grill"), ("business_name", "DR AN KESTREL DENTAL", "an")],
)  # fmt: skip
def test_the_same_word_is_a_name_or_none_by_where_it_stands(kind, says, loose):
    assert loose_words(says, kind) == set(loose.split())


@pytest.mark.parametrize(
    ("real", "now"),
    [("KESTREL PHARMACY LAKE CITY", "FERNDELL PHARMACY LAKECITY"), ("KESTREL PHARMACY LAKECITY", "FERNDELL PHARMACY LAKE CITY"),
     ("KESTREL REALTY T.J.HOLLOWAY", "FERNDELL REALTY T. HOLLOWAY"), ("KESTREL PLAZA PHO 88", "FERNDELL PLAZA PHO88"),
     ("KESTREL PHARMACY RICHLAND", "FERNDELL PHARMACY RICH LAND"), ("KESTREL PLAZA THE TILE SHOP", "FERNDELL PLAZA THETILESHOP")],
)  # fmt: skip
def test_a_reader_may_join_or_split_the_words_of_a_name(real, now):
    assert lettering_leaks("business_name", now, real)


def test_a_sign_of_any_length_is_told_in_no_time():
    started = time.perf_counter()
    for part in ("KESTREL PARK HOUSE OF LAKE CITY OPEN DOOR ", "PASTOR ", "KESTREL PLAZA THE A & J TILE SHOP ", "K"):
        says = part * (32_000 // len(part))
        own_names(says)
        loose_words(says, "community_sign")
    assert time.perf_counter() - started < 1
