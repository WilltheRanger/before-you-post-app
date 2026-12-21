"""Names on signs against names on the map: what counts as the same, and how the map is asked."""

import httpx
import pytest
from byp.names import coarse_filter, same_place, split_streets, street, street_on_map
from byp.osm import OsmClient

from .fake_overpass import FakeOverpass

LAT, LON = 10.0, -140.3


def road(name: str) -> dict[str, str]:
    return {"highway": "residential", "name": name}


def client(server, url: str = "https://overpass.test/api") -> OsmClient:
    return OsmClient(
        overpass_url=url,
        user_agent="t",
        min_interval_s=0,
        client=httpx.AsyncClient(transport=httpx.MockTransport(server)),
    )


@pytest.mark.parametrize(
    ("sign", "on_map"),
    [
        ("OAK ST", "Oak Street"),
        ("Oak St.", "Oak St"),
        ("E OAK ST", "East Oak Street"),
        ("OAK ST NW", "Oak Street Northwest"),
        ("OAK", "Oak Avenue"),  # many signs leave the type out
        ("2ND AVE", "Second Avenue"),
        ("2 ND AVE", "2nd Avenue"),
        ("ST JAMES PL", "Saint James Place"),
        ("MT VIEW RD", "Mount View Road"),
        ("OFARRELL ST", "O'Farrell Street"),
        ("KINGS RD", "King's Road"),
        ("CALLE SAN JOSE", "Calle San José"),
        ("C/ MAYOR", "Calle Mayor"),
        ("AVDA. DEL MAR", "Avenida del Mar"),
        ("RUE DE LA PAIX", "Rue de la Paix"),
        ("HAUPTSTR.", "Hauptstraße"),
        ("MEADOW BROOK LN", "Meadowbrook Lane"),
        ("4821 OAK ST", "Oak Street"),
        ("OAK ST ELM AVE", "Elm Avenue"),
        ("NORTH AVE", "North Avenue"),
    ],
)
async def test_the_same_street_however_it_is_written(sign, on_map):
    assert street_on_map(sign, [on_map])
    server = FakeOverpass([road("Somewhere Else Rd"), road(on_map)])
    osm = client(server)
    assert await osm.confirm_clue("street_sign", sign, LAT, LON, 4800) is True
    assert await osm.street_absent(sign, LAT, LON, 40_000) is False


@pytest.mark.parametrize(
    ("sign", "on_map"),
    [
        ("OAK ST", "Oak Avenue"),  # another street
        ("OAK ST", "Oakwood Street"),
        ("PARK AVE", "Park Street"),
        ("2ND AVE", "22nd Avenue"),
        ("NORTH AVE", "Oak Avenue North"),
        ("LAKE DR", "Lake Shore Drive"),
    ],
)
async def test_a_different_street_is_not_the_same(sign, on_map):
    assert not street_on_map(sign, [on_map])
    osm = client(FakeOverpass([road(on_map)]))
    assert await osm.street_absent(sign, LAT, LON, 40_000) is True


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("OAK ST ELM AVE", ["oak st", "elm ave"]),
        ("OAK ST / ELM AVE", ["oak st", "elm ave"]),
        ("Oak St & Elm Ave", ["oak st", "elm ave"]),
        ("OAK ST\nELM AVE", ["oak st", "elm ave"]),
        ("CALLE MAYOR CALLE REAL", ["calle mayor", "calle real"]),
        ("E OAK ST NW", ["e oak st nw"]),
        ("PARK PLACE", ["park place"]),
    ],
)
def test_a_corner_post_is_two_names(text, names):
    assert split_streets(text) == names


def test_street_types_and_directions_come_off_the_name():
    assert street("E Oak St NW") == street("Oak Street")
    assert street("Avenue Road").core == "avenue"
    assert street("E St").core == "e"  # a street called E


@pytest.mark.parametrize(
    ("sign", "on_map", "same"),
    [
        ("Welcome to RIVERBEND ESTATES", "Riverbend Estates", True),
        ("Corner Cafe", "Corner Café", True),
        ("Joe's Pizza", "Joes Pizza Restaurant", True),
        ("PRIVATE PROPERTY", "Property Management", False),  # words found on signs everywhere
        ("NO PARKING", "Parking", False),
        ("Park", "Park Hill School", False),
        ("Hill", "Hill", True),
        ("中央公園", "中央公園前", True),
    ],
)
def test_other_names(sign, on_map, same):
    assert same_place(sign, on_map) is same


def test_the_pattern_sent_is_plain_letters():
    rx = coarse_filter(['Oak "St" \\ [x](y)*', "O'Farrell"], streets=True)
    assert rx and not set(rx) & set('"\\[]*+.') - set("[]")
    assert rx.count("[") == 2  # only our own two, around the word
    assert coarse_filter(["!!"]) is None


async def test_every_sign_in_one_request():
    server = FakeOverpass(
        [road("Oak Street"), {"name": "Corner Café", "amenity": "cafe"}, {"addr:housenumber": "4817-4823"}]
    )
    osm = client(server)
    clues = [
        ("street_sign", "OAK ST"),
        ("street_sign", "MAPLE CT"),
        ("business_name", "CORNER CAFE"),
        ("house_number", "4821"),
        ("house_number", "17"),
        ("license_plate", "7ABC123"),
    ]
    found = await osm.confirm_clues(clues, LAT, LON, 4800)
    assert [found[c] for c in clues] == [True, False, True, True, False, False]
    assert len(server.queries) == 1
    assert await osm.confirm_clues(clues, LAT, LON, 4800) == found
    assert len(server.queries) == 1  # cached


async def test_a_name_only_used_in_addresses_still_counts():
    osm = client(FakeOverpass([{"addr:street": "Oak Street", "addr:housenumber": "12"}]))
    assert await osm.confirm_clue("street_sign", "OAK ST", LAT, LON, 4800) is True


@pytest.mark.parametrize(
    "server",
    [
        FakeOverpass([], status=504),
        # Out of time: "200 OK", no results, and a note. It used to read as "no such street".
        FakeOverpass([], remark='runtime error: Query timed out in "query" at line 1 after 26 seconds.'),
        lambda r: httpx.Response(200, json={"elements": []}),  # no answer element at all
        lambda r: httpx.Response(200, json=["not", "it"]),
        lambda r: httpx.Response(200, text="<html>busy</html>"),
    ],
)
async def test_no_answer_is_never_nothing_there(server):
    osm = client(server)
    assert await osm.confirm_clue("street_sign", "OAK ST", LAT, LON, 4800) is None
    assert await osm.confirm_clue("house_number", "4821", LAT, LON, 4800) is None
    assert await osm.street_absent("Oak St", LAT, LON, 40_000) is None
    assert await osm.streets_near(["Oak St", "Elm Ave"], LAT, LON, 40_000) is None


async def test_a_failure_is_asked_again_and_not_remembered():
    good, calls = FakeOverpass([road("Oak Street")]), []

    def flaky(req):
        calls.append(req)
        return httpx.Response(504) if len(calls) == 1 else good(req)

    osm = client(flaky)
    assert await osm.street_absent("Oak St", LAT, LON, 40_000) is False
    assert len(calls) == 2


async def test_a_second_address_is_used_when_the_first_is_down():
    good = FakeOverpass([road("Oak Street")])

    def by_host(req):
        return httpx.Response(429) if req.url.host == "one.test" else good(req)

    osm = client(by_host, url="https://one.test/api, https://two.test/api")
    assert await osm.street_absent("Oak St", LAT, LON, 40_000) is False


async def test_a_whole_list_of_possible_stand_ins_in_one_request():
    server = FakeOverpass([road("Oak Street"), road("Elm Avenue"), road("Main Street")])
    near = await client(server).streets_near(["Oak Ln", "Elm Ct", "Cedar Dr"], LAT, LON, 40_000)
    assert near == {"Oak Street", "Elm Avenue"}
    assert len(server.queries) == 1
