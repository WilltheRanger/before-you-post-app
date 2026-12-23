"""The open map files: what we read from them, and what we don't take for an answer. The files here are made up."""

import asyncio
import io
import struct

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from byp import open_map
from byp.fix.standins import US_STREETS, free_street_names
from byp.open_map import FILES, NAMED, OpenMap
from byp.osm import EitherMap, Map

LAT, LON = 39.0, -98.0  # a field in Kansas


def point(lon, lat):
    return struct.pack("<BIdd", 1, 1, lon, lat), (lon, lat, lon, lat)


def _box(points):
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def line(*points):
    return struct.pack("<BII", 1, 2, len(points)) + b"".join(struct.pack("<dd", *p) for p in points), _box(points)


def square(west, south, side, hole=False):
    """A town's border. With ``hole``, the middle third isn't part of it. One of two polygons, the other is far away."""

    def ring(w, s, a):
        corners = [(w, s), (w + a, s), (w + a, s + a), (w, s + a), (w, s)]
        return struct.pack("<I", 5) + b"".join(struct.pack("<dd", *c) for c in corners)

    rings = [ring(west, south, side)] + ([ring(west + side / 3, south + side / 3, side / 3)] if hole else [])
    near = struct.pack("<BII", 1, 3, len(rings)) + b"".join(rings)
    far = struct.pack("<BII", 1, 3, 1) + ring(west + 50, south, side)
    return struct.pack("<BII", 1, 6, 2) + far + near, (west, south, west + 50 + side, south + side)


def thing(shape, name=None, other=(), **more):
    wkb, (w, s, e, n) = shape
    names = {"primary": name, "rules": [{"value": o} for o in other] or None} if name else None
    return {"geometry": wkb, "bbox": {"xmin": w, "ymin": s, "xmax": e, "ymax": n}, "names": names} | more


NAME = pa.struct([("primary", pa.string()), ("rules", pa.list_(pa.struct([("value", pa.string())])))])
SHAPE = [
    ("geometry", pa.binary()),
    ("bbox", pa.struct([(side, pa.float32()) for side in ("xmin", "ymin", "xmax", "ymax")])),
    ("names", NAME),
]
KINDS = [("subtype", pa.string()), ("class", pa.string())]
MORE = {
    "place": [("brand", pa.struct([("names", pa.struct([("primary", pa.string())]))]))],
    "address": [("number", pa.string())],
}


class Bucket:
    """Every kind in one file with a block for each list of rows, served in pieces like the real one."""

    def __init__(self, monkeypatch, **blocks):
        self.files, self.asked, self.sick = {}, [], None
        listed = {}
        for kind in FILES:
            schema = pa.schema(SHAPE + MORE.get(kind, KINDS))
            out = io.BytesIO()
            with pq.ParquetWriter(out, schema, compression="zstd") as w:
                for rows in blocks.get(kind) or [[thing(point(10, 10))]]:
                    w.write_table(pa.Table.from_pylist(rows, schema))
            data = self.files[f"/{kind}/one.parquet"] = out.getvalue()
            end = int.from_bytes(data[-8:-4], "little")
            listed[kind] = (f"{kind}/", [("one.parquet", len(data), end, -180, -90, 180, 90)])
        monkeypatch.setattr(open_map, "FILES", listed)
        monkeypatch.setattr(open_map, "BASE", "https://bucket.example/")

    def __call__(self, request):
        self.asked.append(request.url.path)
        if self.sick:
            return self.sick(request)
        a, b = request.headers["range"].removeprefix("bytes=").split("-")
        return httpx.Response(206, content=self.files[request.url.path][int(a) : int(b) + 1])

    def map(self, **kw):
        return OpenMap(httpx.AsyncClient(transport=httpx.MockTransport(self)), **kw)


@pytest.fixture
def bucket(monkeypatch):
    here = point(LON, LAT)
    return Bucket(
        monkeypatch,
        division=[
            [
                thing(point(LON + 0.3, LAT), "Bigtown", subtype="locality", **{"class": "city"}),
                thing(point(LON + 0.01, LAT), "Oldpart", subtype="macrohood"),
                thing(point(LON + 0.02, LAT), "Tent Meadow", subtype="locality", **{"class": "hamlet"}),
                thing(point(LON + 0.69, LAT), "Cornertown", subtype="locality", **{"class": "town"}),
            ],
            [thing(point(LON + 9, LAT), "Elsewhere", subtype="locality", **{"class": "city"})],
        ],
        division_area=[
            [thing(square(-120, 20, 60), "Everyland", subtype="country")],
            [
                thing(square(LON - 0.4, LAT - 0.4, 0.8), "Bigtown", subtype="locality"),
                thing(square(LON - 0.6, LAT - 0.6, 1.2, hole=True), "Oldpart", subtype="locality"),
            ],
        ],
        segment=[
            [
                thing(line((LON - 1, LAT + 0.01), (LON + 1, LAT + 0.01)), "Long Road", subtype="road"),
                thing(line((LON, LAT + 0.001), (LON, LAT + 0.002)), "Near Lane", ["Old Mill Road"], subtype="road"),
                thing(line((LON, LAT), (LON + 0.001, LAT)), "Coast Line", subtype="rail"),
                thing(line((LON, LAT), (LON + 0.001, LAT)), subtype="road"),
                thing(line((LON - 0.03, LAT - 0.03), (LON - 0.03, LAT - 0.029)), "Corner Street", subtype="road"),
            ],
            [thing(line((LON + 0.3, LAT), (LON + 0.31, LAT)), "Maple Street", subtype="road")],
            [thing(line((LON + 9, LAT), (LON + 9.1, LAT)), "Oak Street", subtype="road")],
        ],
        place=[
            [
                thing(here, "Joe's Diner", brand=None),
                thing(here, "Shop 12", brand={"names": {"primary": "Mega Mart"}}),
            ]
        ],
        water=[[thing(here, "Silver Lake"), thing(point(LON + 0.2, LAT), "Far Pond")]],
        address=[[thing(here, number="1200"), thing(point(LON + 0.02, LAT), number="77")]],
    )


def labels(answer):
    options, true = answer
    return [o.label for o in options], next(o.label for o in options if o.key == true)


async def test_towns_and_the_one_the_photo_is_in(bucket):
    """Oldpart is nearer, but the photo lies in a hole of it. A camp site is no town, and Cornertown is too far away."""
    osm = bucket.map()
    assert labels(await osm.nearby_towns(LAT, LON, 50, 60_000)) == (["Oldpart", "Bigtown", "Cornertown"], "Bigtown")
    assert labels(await osm.nearby_towns(LAT, LON, 50, 40_000)) == (["Oldpart", "Bigtown"], "Bigtown")


async def test_streets_come_nearest_first_and_only_from_within_the_circle(bucket):
    """A long road counts where it passes, not where it bends. Railways and paths without a name are no choice."""
    names, true = labels(await bucket.map().nearby_streets(LAT, LON, 50, 3_600))
    assert (names, true) == (["Near Lane", "Long Road"], "Near Lane")


async def test_signs_are_looked_up_in_every_kind_of_file(bucket):
    signs = {
        ("street_sign", "NEAR LN"): True,
        ("street_sign", "OLD MILL RD"): True,  # its other name
        ("street_sign", "OAK ST"): False,  # nine degrees away
        ("business_name", "JOES DINER"): True,
        ("business_name", "MEGA MART"): True,
        ("landmark", "Silver Lake"): True,
        ("landmark", "Far Pond"): False,
        ("house_number", "1200"): True,
        ("house_number", "77"): False,  # not on this block
    }
    assert await bucket.map().confirm_clues(signs, LAT, LON, 4_828) == signs


async def test_made_up_street_names_are_ones_that_nobody_near_has(bucket):
    osm = bucket.map()
    free = await free_street_names(osm, US_STREETS, LAT, LON)
    assert "Oak St" in free and "Maple St" not in free
    assert await osm.street_absent("Maple Street", LAT, LON, 40_234) is False
    assert await osm.street_absent("Maple Street", LAT, LON, 10_000) is True


async def all_four(osm):
    return [
        (await osm.nearby_towns(LAT, LON, 50, 60_000))[0],
        (await osm.nearby_streets(LAT, LON, 50, 3_600))[0],
        (await osm.confirm_clues([("street_sign", "NEAR LN")], LAT, LON, 4_828))[("street_sign", "NEAR LN")],
        (await osm.confirm_clues([("house_number", "1200")], LAT, LON, 4_828))[("house_number", "1200")],
        await osm.street_absent("Oak Street", LAT, LON, 40_234),
    ]


def fails(request):
    raise httpx.ConnectError("no route", request=request)


@pytest.mark.parametrize(
    "sick",
    [
        fails,
        lambda r: httpx.Response(503),
        lambda r: httpx.Response(404),  # Overture has deleted the release
        lambda r: httpx.Response(200, content=b"the whole file"),
        lambda r: httpx.Response(206, content=b"cut off"),
    ],
)
async def test_a_file_that_cant_be_read_is_not_an_empty_map(bucket, monkeypatch, sick):
    monkeypatch.setattr(open_map.asyncio, "sleep", lambda s, wait=asyncio.sleep: wait(0))
    osm = bucket.map()
    bucket.sick = sick
    assert await all_four(osm) == [None] * 5
    bucket.sick = None
    assert None not in await all_four(osm)  # and it is asked again


async def test_nothing_is_read_twice_and_only_what_covers_the_place(bucket, tmp_path):
    osm = bucket.map(folder=tmp_path)
    said = await all_four(osm)
    n = len(bucket.asked)
    assert await all_four(osm) == said and len(bucket.asked) == n
    bucket.sick = fails
    assert await all_four(bucket.map(folder=tmp_path)) == said  # another run, without a connection

    bucket.sick, bucket.asked = None, []
    assert (await bucket.map().nearby_streets(LAT + 40, LON, 50, 3_600))[0] == []
    assert bucket.asked == ["/segment/one.parquet"]  # its end, which says that no block is near


async def test_a_long_answer_is_given_up_on(bucket):
    async def slow(request):
        await asyncio.sleep(5)

    osm = OpenMap(httpx.AsyncClient(transport=httpx.MockTransport(slow)), answer_s=0.01)
    assert (await osm.nearby_towns(LAT, LON, 50, 60_000)) == (None, None)


async def test_the_next_map_is_asked_only_what_the_first_one_cant_say(bucket):
    class Silent(Map):
        asked = 0

        async def _silent(self, *a):
            self.asked += 1

        _towns = _streets = _signs = _street_names = _silent

    silent = Silent()
    assert await all_four(EitherMap(silent, bucket.map())) == await all_four(bucket.map())
    assert silent.asked == 5
    await all_four(EitherMap(bucket.map(), silent))
    assert silent.asked == 5
    assert await all_four(EitherMap(silent, silent)) == [None] * 5


def test_the_list_of_files_has_every_kind_and_the_whole_world():
    from byp.open_map_files import BASE, RELEASE

    assert BASE.endswith(f"/release/{RELEASE}/") and set(FILES) == {*NAMED, "division_area", "address"}
    for lat, lon in ((40.7, -74.0), (51.5, -0.1), (-33.9, 151.2), (35.7, 139.7)):
        for kind, (folder, files) in FILES.items():
            assert folder.endswith(f"/type={kind}/")
            # There are no addresses from Britain, for one. A house number there fails the check without the map too.
            covered = any(w <= lon <= e and s <= lat <= n for _, _, _, w, s, e, n in files)
            assert covered or kind == "address", (kind, lat, lon)


def test_the_server_asks_the_files_first_unless_told_otherwise(monkeypatch):
    from byp.app import build_map
    from byp.config import Settings

    spare = Map()
    assert build_map(Settings(open_map="off"), spare) is spare
    assert [type(m) for m in build_map(Settings(open_map="first"), spare).maps] == [OpenMap, Map]
    assert [type(m) for m in build_map(Settings(open_map="spare"), spare).maps] == [Map, OpenMap]
    monkeypatch.delenv("BYP_OPEN_MAP")
    assert Settings().open_map == "first"
