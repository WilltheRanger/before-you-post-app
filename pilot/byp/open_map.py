"""The open map files of the Overture Maps Foundation: a map that is never too busy to answer.

Overpass works every question out on a free server that somebody else pays for. On some evenings none of them answers,
and without a map our check can't pass a photo. Overture puts OpenStreetMap's streets, and more shops and house numbers
than OpenStreetMap has, into files in a public bucket. The files are sorted by place, and the end of each one says which
block of it covers which area. So an answer takes a few small pieces of a few files, and no server has to work for it.

Whoever runs the bucket sees which blocks we read. A block holds some 20,000 streets, or as many shops, so that says
less about where somebody is than the rounded location that Overpass gets.

``open_map_files.py`` lists the files of one release. Overture deletes a release after about two months:
``scripts/open_map_files.py`` makes the list again from the newest one.

Streets, towns and scenery © OpenStreetMap contributors (ODbL), places and addresses by Overture's members, see
https://docs.overturemaps.org/attribution/.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import math
import os
import struct
from collections import OrderedDict
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from .geo import haversine_m
from .open_map_files import BASE, FILES
from .osm import Map, square_around

log = logging.getLogger("byp")

Area = tuple[float, float, float, float]  # west, south, east, north
SIDES = ("bbox.xmin", "bbox.ymin", "bbox.xmax", "bbox.ymax")
# Everything that has a name people would put on a sign. Streets keep their other names in "rules".
NAMES = ("names.primary", "names.rules.list.element.value")
NAMED = ("segment", "place", "land_use", "infrastructure", "water", "land", "building", "division")
# OSM's city, town, village and suburb in Overture's words. Its other localities are hamlets, camp sites and the like.
TOWNS = {("locality", c) for c in ("megacity", "city", "town", "village")} | {("macrohood", None)}
# Areas that can share a town's name. A city that is its own county, like San Francisco, is only there as a county.
TOWN_AREAS = {"locality", "localadmin", "county"}

ANSWER_S = 30.0  # for a whole question
TRIES = 3
AT_ONCE = 16
GAP = 64 * 1024  # two pieces this close together are fetched as one
ENDS_KEPT = 24  # a megabyte or two each
ANSWERS_KEPT = 24


class OpenMap(Map):
    """``folder``: keep every piece on disk, for a test that asks about the same photos again. The server keeps none."""

    def __init__(
        self, client: httpx.AsyncClient | None = None, folder: Path | None = None, answer_s: float = ANSWER_S
    ) -> None:
        self._client = client or httpx.AsyncClient(
            timeout=10.0, limits=httpx.Limits(max_connections=AT_ONCE, keepalive_expiry=60.0)
        )
        self._folder, self._answer_s = folder, answer_s
        self._at_once = asyncio.Semaphore(AT_ONCE)
        self._ends: OrderedDict[str, bytes] = OrderedDict()
        self._answers: OrderedDict[tuple, Any] = OrderedDict()

    # The four things a map has to say

    async def _towns(self, lat: float, lon: float, radius_m: float) -> list[dict[str, Any]] | None:
        return await self._answer("towns", self._look_for_towns, lat, lon, radius_m)

    async def _streets(self, lat: float, lon: float, radius_m: float) -> list[dict[str, Any]] | None:
        return await self._answer("streets", self._look_for_streets, lat, lon, radius_m)

    async def _signs(
        self, lat: float, lon: float, numbers_m: float | None, names_m: float, pattern: str | None
    ) -> tuple[set[str], set[str]] | None:
        async def nothing() -> pa.Array:
            return pa.array([], pa.string())

        numbers, names = await asyncio.gather(
            self._answer("numbers", self._look_for_numbers, lat, lon, numbers_m) if numbers_m else nothing(),
            self._answer("names", self._look_for_names, lat, lon, names_m) if pattern else nothing(),
        )
        if numbers is None or names is None:
            return None
        return set(numbers.to_pylist()), _fitting(names, pattern) if pattern else set()

    async def _street_names(self, pattern: str, lat: float, lon: float, radius_m: float) -> set[str] | None:
        names = await self._answer("street names", self._look_for_street_names, lat, lon, radius_m)
        return None if names is None else _fitting(names, pattern)

    async def _answer(self, what: str, look, lat: float, lon: float, radius_m: float) -> Any:
        """The answer, kept for the next round about the same photo. None if a file couldn't be read."""
        key = (what, round(lat, 6), round(lon, 6), radius_m)
        if key in self._answers:
            self._answers.move_to_end(key)
            return self._answers[key]
        area = square_around(lat, lon, radius_m)
        if area is None:
            return None
        try:
            found = await asyncio.wait_for(look(lat, lon, radius_m, area), self._answer_s)
        except (httpx.HTTPError, OSError, TimeoutError, ValueError, KeyError, struct.error, pa.ArrowException) as exc:
            log.warning("open map error=%s", type(exc).__name__)
            return None
        self._answers[key] = found
        while len(self._answers) > ANSWERS_KEPT:
            self._answers.popitem(last=False)
        return found

    async def _look_for_towns(self, lat: float, lon: float, radius_m: float, area: Area) -> list[dict[str, Any]]:
        towns, areas = await asyncio.gather(
            self._read("division", area, ("names.primary", "subtype", "class", "geometry")),
            self._read("division_area", (lon, lat, lon, lat), ("names.primary", "subtype"), shapes_of=TOWN_AREAS),
        )

        def pick() -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            for t in areas:
                for row in t.to_pylist():
                    if row["names"] and row["subtype"] in TOWN_AREAS and _inside(row["geometry"], lon, lat):
                        out.append({"type": "area", "tags": {"name": row["names"]["primary"]}})
            for t in towns:
                for row in t.to_pylist():
                    if (row["subtype"], row["class"]) in TOWNS and row["names"]:
                        x, y = struct.unpack_from("<dd", row["geometry"], 5)
                        if haversine_m(lat, lon, y, x) <= radius_m:
                            out.append({"type": "node", "lat": y, "lon": x, "tags": {"name": row["names"]["primary"]}})
            return out

        return await asyncio.to_thread(pick)

    async def _look_for_streets(self, lat: float, lon: float, radius_m: float, area: Area) -> list[dict[str, Any]]:
        found = await self._read("segment", area, ("names.primary", "subtype", "geometry"))

        def pick() -> list[dict[str, Any]]:
            out = []
            for t in found:
                t = t.filter(pc.equal(t["subtype"], "road"))
                for row in t.filter(pc.is_valid(pc.struct_field(t["names"], "primary"))).to_pylist():
                    line = _line(row["geometry"])
                    away, x, y = _nearest(line, lon, lat)
                    if away <= radius_m:
                        name = {"name": row["names"]["primary"]}
                        out.append({"type": "way", "geometry": [{"lat": y, "lon": x}], "tags": name})
            return out

        return await asyncio.to_thread(pick)

    async def _look_for_numbers(self, lat: float, lon: float, radius_m: float, area: Area) -> pa.Array:
        return _different(t["number"] for t in await self._read("address", area, ("number",)))

    async def _look_for_names(self, lat: float, lon: float, radius_m: float, area: Area) -> pa.Array:
        found = await asyncio.gather(
            *(self._read(k, area, (*NAMES, "brand.names.primary") if k == "place" else NAMES) for k in NAMED)
        )
        return await asyncio.to_thread(lambda: _different(n for kind in found for t in kind for n in _names(t)))

    async def _look_for_street_names(self, lat: float, lon: float, radius_m: float, area: Area) -> pa.Array:
        found = await self._read("segment", area, NAMES)
        return await asyncio.to_thread(lambda: _different(n for t in found for n in _names(t)))

    # Reading the files

    async def _read(
        self, kind: str, area: Area, columns: Sequence[str], shapes_of: set[str] | None = None
    ) -> list[pa.Table]:
        """The rows of one kind whose box touches the area.

        ``shapes_of``: with their shapes, which are big for a country. Only from blocks with one of these subtypes.
        """
        folder, files = FILES[kind]
        near = [(folder + name, size, end) for name, size, end, *covers in files if _touch(covers, area)]
        tables = await asyncio.gather(*(self._read_file(*f, area, tuple(columns), shapes_of) for f in near))
        return [t for some in tables for t in some]

    async def _read_file(
        self, path: str, size: int, end: int, area: Area, columns: tuple[str, ...], shapes_of: set[str] | None
    ) -> list[pa.Table]:
        tail = self._ends.get(path)
        if tail is None:
            tail = self._ends[path] = await self._piece(path, size - end - 8, size)
            while len(self._ends) > ENDS_KEPT:
                self._ends.popitem(last=False)
        else:
            self._ends.move_to_end(path)
        meta, inside, edge = await asyncio.to_thread(_blocks, tail, area)

        async def rows(blocks: list[int], columns: tuple[str, ...]) -> pa.Table:
            pieces = _together(_ranges(meta, blocks, columns))
            got = await asyncio.gather(*(self._piece(path, a, b) for a, b in pieces))
            held = _Held(size, [(a, data) for (a, _), data in zip(pieces, got)])
            return await asyncio.to_thread(_rows, held, meta, blocks, columns, area)

        if shapes_of is not None:
            each = await asyncio.gather(*(rows([g], (*columns, *SIDES)) for g in inside + edge))
            edge = [g for g, t in zip(inside + edge, each) if shapes_of & set(t["subtype"].to_pylist())]
            inside, columns = [], (*columns, "geometry")
        # A block that lies in the area altogether needs no box for each of its rows.
        wanted = [(inside, columns), (edge, (*columns, *SIDES))]
        return await asyncio.gather(*(rows(blocks, cols) for blocks, cols in wanted if blocks))

    async def _piece(self, path: str, start: int, stop: int) -> bytes:
        kept = None
        if self._folder:
            name = hashlib.sha256(f"{BASE}{path} {start} {stop}".encode()).hexdigest()
            kept = self._folder / name[:2] / name
            if kept.is_file():
                return await asyncio.to_thread(kept.read_bytes)
        for again in range(TRIES):
            if again:
                await asyncio.sleep(0.5 * again)
            try:
                async with self._at_once:
                    r = await self._client.get(BASE + path, headers={"Range": f"bytes={start}-{stop - 1}"})
                if r.status_code == 206 and len(r.content) == stop - start:
                    break
                if r.status_code < 500 and r.status_code != 429:
                    raise OSError(f"HTTP {r.status_code}")  # a release that is gone: asking again won't help
            except httpx.TransportError:
                if again == TRIES - 1:
                    raise
        else:
            raise OSError("no answer")
        if kept:
            await asyncio.to_thread(_keep, kept, r.content)
        return r.content


class _Held(io.RawIOBase):
    """A file of which only some pieces are here."""

    def __init__(self, size: int, pieces: list[tuple[int, bytes]]) -> None:
        self._size, self._pieces, self._at = size, pieces, 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._at

    def seek(self, offset: int, whence: int = 0) -> int:
        self._at = offset + (0, self._at, self._size)[whence]
        return self._at

    def read(self, n: int = -1) -> bytes:
        for start, data in self._pieces:
            if 0 <= self._at - start and self._at - start + n <= len(data) and n >= 0:
                got = data[self._at - start : self._at - start + n]
                self._at += n
                return got
        raise OSError("a piece that wasn't fetched")


def _touch(a: Sequence[float], b: Sequence[float]) -> bool:
    return a[0] <= b[2] and a[2] >= b[0] and a[1] <= b[3] and a[3] >= b[1]


def _blocks(tail: bytes, area: Area) -> tuple[pq.FileMetaData, list[int], list[int]]:
    """What the end of a file says: the blocks that lie in the area altogether, and those that only touch it."""
    meta = pq.read_metadata(pa.BufferReader(tail))
    at = _columns(meta)
    inside, edge = [], []
    for g in range(meta.num_row_groups):
        block = meta.row_group(g)
        w, s, e, n = (block.column(at[side]).statistics for side in SIDES)
        covers = (w.min, s.min, e.max, n.max)
        if _touch(covers, area):
            whole = area[0] <= covers[0] and area[1] <= covers[1] and covers[2] <= area[2] and covers[3] <= area[3]
            (inside if whole else edge).append(g)
    return meta, inside, edge


def _columns(meta: pq.FileMetaData) -> dict[str, int]:
    first = meta.row_group(0)
    return {first.column(i).path_in_schema: i for i in range(first.num_columns)}


def _ranges(meta: pq.FileMetaData, blocks: list[int], columns: Sequence[str]) -> list[tuple[int, int]]:
    at = _columns(meta)
    out = []
    for g in blocks:
        for name in columns:
            c = meta.row_group(g).column(at[name])
            start = min(o for o in (c.dictionary_page_offset, c.data_page_offset) if o)
            out.append((start, start + c.total_compressed_size))
    return out


def _together(ranges: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for start, stop in sorted(ranges):
        if out and start - out[-1][1] <= GAP:
            out[-1] = (out[-1][0], max(stop, out[-1][1]))
        else:
            out.append((start, stop))
    return out


def _rows(held: _Held, meta: pq.FileMetaData, blocks: list[int], columns: tuple[str, ...], area: Area) -> pa.Table:
    file = pq.ParquetFile(held, metadata=meta, pre_buffer=False)
    t = file.read_row_groups(blocks, columns=list(columns), use_threads=False)
    if SIDES[0] not in columns:
        return t
    w, s, e, n = (pc.struct_field(t["bbox"], side.split(".")[1]) for side in SIDES)
    across = pc.and_(pc.less_equal(w, area[2]), pc.greater_equal(e, area[0]))
    return t.filter(pc.and_(across, pc.and_(pc.less_equal(s, area[3]), pc.greater_equal(n, area[1]))))


def _names(t: pa.Table) -> list[pa.ChunkedArray]:
    """Every name in a table, also the ones that a street only has on one side or had before."""
    rules = pc.list_flatten(pc.struct_field(t["names"], "rules"))
    out = [pc.struct_field(t["names"], "primary"), pc.struct_field(rules, "value")]
    if "brand" in t.column_names:
        out.append(pc.struct_field(t["brand"], ["names", "primary"]))
    return out


def _different(values: Iterable[pa.ChunkedArray]) -> pa.Array:
    chunks = [c for v in values for c in v.chunks]
    return pc.drop_null(pc.unique(pa.chunked_array(chunks, pa.string())))


def _fitting(names: pa.Array, pattern: str) -> set[str]:
    return set(names.filter(pc.match_substring_regex(names, pattern, ignore_case=True)).to_pylist())


def _keep(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.{os.getpid()}")
    part.write_bytes(data)
    part.replace(path)


# Shapes come as well-known binary: a byte for the order, four for the kind of shape, then counts and coordinates.


def _line(wkb: bytes) -> np.ndarray:
    kind, n = struct.unpack_from("<II", wkb, 1)
    if wkb[0] != 1 or kind != 2:
        raise ValueError("not a line")
    return np.frombuffer(wkb, "<f8", 2 * n, 9).reshape(n, 2)


def _nearest(line: np.ndarray, lon: float, lat: float) -> tuple[float, float, float]:
    """How far away the nearest point of a line is in metres, and that point."""
    per_degree = np.array([111_195.0 * math.cos(math.radians(lat)), 111_195.0])
    p = (line - (lon, lat)) * per_degree
    a, d = p[:-1], p[1:] - p[:-1]
    along = np.clip(-(a * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0.0, 1.0)
    at = a + along[:, None] * d
    away = np.hypot(*at.T)
    i = int(away.argmin())
    x, y = at[i] / per_degree
    return float(away[i]), lon + float(x), lat + float(y)


def _inside(wkb: bytes, lon: float, lat: float) -> bool:
    """Whether a point lies in a polygon, or in one of several. Holes count as outside."""
    crossings, at, todo = 0, 0, 1
    while todo:
        order, kind = wkb[at], struct.unpack_from("<I", wkb, at + 1)[0]
        n = struct.unpack_from("<I", wkb, at + 5)[0]
        at += 9
        todo -= 1
        if order != 1 or kind not in (3, 6):
            raise ValueError("not a polygon")
        if kind == 6:
            todo += n
            continue
        for _ in range(n):
            points = struct.unpack_from("<I", wkb, at)[0]
            ring = np.frombuffer(wkb, "<f8", 2 * points, at + 4).reshape(points, 2)
            at += 4 + 16 * points
            (x0, y0), (x1, y1) = ring[:-1].T, ring[1:].T
            up = (y0 > lat) != (y1 > lat)
            crossings += int((lon < x0[up] + (lat - y0[up]) * (x1[up] - x0[up]) / (y1[up] - y0[up])).sum())
    return crossings % 2 == 1
