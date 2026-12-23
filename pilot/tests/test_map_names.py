"""Names on signs against names on the map: what counts as the same, and how the map is asked."""

import asyncio

import httpx
import pytest
from byp.names import coarse_filter, same_place, split_streets, street, street_on_map
from byp.osm import BROKEN_TRIES, OsmClient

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


def broken(req):
    """What one of a map service's machines answers while its own database is down."""
    return httpx.Response(200, headers={"content-type": "text/html"}, text="<html>runtime error: open64</html>")


async def test_a_broken_machine_is_asked_again_before_the_next_address():
    """A service with several machines: the next request may well land on a working one."""
    good, calls = FakeOverpass([road("Oak Street")]), []

    def one_in_four(req):
        calls.append(req.url.host)
        return good(req) if len(calls) == 4 else broken(req)

    osm = client(one_in_four, url="https://one.test/api,https://two.test/api")
    assert await osm.street_absent("Oak St", LAT, LON, 40_000) is False
    assert calls == ["one.test"] * 4


async def test_a_broken_service_is_given_up_on_and_the_next_one_asked():
    good, calls = FakeOverpass([road("Oak Street")]), []

    def by_host(req):
        calls.append(req.url.host)
        return broken(req) if req.url.host == "one.test" else good(req)

    osm = client(by_host, url="https://one.test/api,https://two.test/api")
    assert await osm.street_absent("Oak St", LAT, LON, 40_000) is False
    assert calls == ["one.test"] * BROKEN_TRIES + ["two.test"]
    # The next question goes straight to the one that works, and the first gets another chance later.
    assert await osm.street_absent("Elm St", LAT, LON, 40_000) is True
    assert calls[BROKEN_TRIES:] == ["two.test"] * 2
    osm._resting.clear()
    assert await osm.street_absent("Fir St", LAT, LON, 40_000) is True
    assert calls[BROKEN_TRIES + 2 :] == ["one.test"] * BROKEN_TRIES + ["two.test"]


@pytest.mark.parametrize("status", [429, 502, 504])
async def test_a_server_that_says_it_is_busy_is_left_alone(status):
    calls = []

    def busy(req):
        calls.append(req.url.host)
        return httpx.Response(status)

    osm = client(busy, url="https://one.test/api,https://two.test/api")
    assert await osm.street_absent("Oak St", LAT, LON, 40_000) is None
    assert calls == ["one.test", "two.test"]


async def test_a_broken_machine_loses_the_connection_and_a_working_one_keeps_it():
    """Over real sockets: each connection is one machine, and only the third one works."""
    seen: list[int] = []
    connections = 0

    async def machine(reader, writer):
        nonlocal connections
        connections += 1
        me = connections
        try:
            while head := await reader.readuntil(b"\r\n\r\n"):
                size = next(int(h.split(b":")[1]) for h in head.split(b"\r\n") if h.lower().startswith(b"content-length"))
                await reader.readexactly(size)
                seen.append(me)
                kind, body = (b"application/json", b'{"elements": []}') if me == 3 else (b"text/html", b"<html>down</html>")
                writer.write(
                    b"HTTP/1.1 200 OK\r\ncontent-type: %s\r\ncontent-length: %d\r\n\r\n%s" % (kind, len(body), body)
                )
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(machine, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    osm = OsmClient(overpass_url=f"http://127.0.0.1:{port}/api", user_agent="t", min_interval_s=0)
    try:
        assert await osm.nearby_towns(LAT, LON, 50, 40_000) == ([], None)
        assert await osm.nearby_streets(LAT, LON, 50, 2_500) == ([], None)
        assert seen == [1, 2, 3, 3]
    finally:
        await osm._client.aclose()
        server.close()
