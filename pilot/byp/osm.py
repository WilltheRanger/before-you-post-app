"""OpenStreetMap lookups through Overpass.

- Nearby towns and streets become the answer options for Decision 2.
- Named clues are confirmed only if OSM has them near the user's location;
  what can't be confirmed is dropped, as the plan says.
- Stand-in street names are only used once the map shows no such street
  within 25 miles.

Overpass only narrows things down, with a coarse filter of plain letters; the
names it finds are compared here (see ``names.py``). It can also answer "200
OK" with an error note and no results when it runs out of time, so every
question ends in a statement that always returns one element: no element, or a
note, means "couldn't ask", never "nothing there".

Requests are spaced at least ``min_interval_s`` apart (OSM's usage policy)
and cached in memory only. Nothing is written to disk.
"""

from __future__ import annotations

import asyncio
import math
import re
import time
from collections import OrderedDict
from collections.abc import Iterable
from enum import Enum
from typing import Any, TypeVar

import httpx

from .config import TOWN_RADIUS_M
from .geo import haversine_m
from .names import coarse_filter, same_place, street, street_on_map, words
from .providers.base import OSM_CHECKABLE, Option

T = TypeVar("T")

TOWN_PLACE_RE = "^(city|town|village|suburb)$"
NAME_KEYS = ("name", "official_name", "alt_name", "addr:street", "brand", "operator")
NAME_KEYS_RE = "^(" + "|".join(NAME_KEYS) + ")$"
_STREET_KINDS = {"street_sign", "map_or_address_text"}
# Too many requests, or the server is busy: the next address, or this one once more if it's the only one.
_BUSY = {429, 502, 503, 504}
RETRY_WAIT_S = 2.0
# A map service is several machines behind one address, and a connection stays with one of them. One
# whose database is down answers at once with a web page instead of data. Then the connection is
# dropped, because a new one may reach a machine that works. On Dec 22 one new connection in five did.
BROKEN_TRIES = 12
# After that many, the service is left out this long, so the other questions about a photo don't wait for it too.
BROKEN_REST_S = 60.0
# At most this share of the town choices lies inside the town band. In a big city the 50 nearest names
# are all within 3 miles: whichever one Decision 2 picked, it would have found the user.
NEXT_DOOR_SHARE = 0.2


class Again(Enum):
    """What to do about a question the map didn't answer."""

    NEW_CONNECTION = "new connection"  # a broken machine: the one next to it may work
    BUSY = "busy"
    ELSEWHERE = "elsewhere"  # the same server would only be as slow again
    NO = "no"


def _house_number(text: str) -> str | None:
    m = re.fullmatch(r"\s*#?\s*(\d{1,6}[A-Za-z]?)\s*", text or "")
    return m.group(1).lower() if m else None


def _has_number(wanted: str, on_map: Iterable[str]) -> bool:
    """Whether a house number is on the map, also inside a list ("12;14") or a range ("12-18")."""
    for value in on_map:
        for part in re.split(r"[;,]", value.lower()):
            part = part.strip()
            if part == wanted:
                return True
            ends = re.fullmatch(r"(\d+)\s*[-–]\s*(\d+)", part)
            if ends and wanted.isdigit() and int(ends[1]) <= int(wanted) <= int(ends[2]):
                return True
    return False


def _around(radius_m: float, lat: float, lon: float) -> str:
    return f"(around:{radius_m:.0f},{lat:.6f},{lon:.6f})"


def square_around(lat: float, lon: float, radius_m: float) -> tuple[float, float, float, float] | None:
    """West, south, east and north of a square that holds the whole circle. None near the poles and at the date line."""
    dlat = radius_m / 110_000.0
    dlon = dlat / max(0.01, math.cos(math.radians(min(89.0, abs(lat) + dlat))))
    if abs(lat) + dlat < 85 and abs(lon) + dlon < 180:
        return lon - dlon, lat - dlat, lon + dlon, lat + dlat
    return None


class Map:
    """The questions about a place, whichever map answers them.

    A map has four things to say: the towns around a point, the streets around it, what the signs near it say, and
    which streets a whole area has. None always means that it couldn't say, never that nothing is there.
    """

    silent = False  # the last question got no answer

    async def _towns(self, lat: float, lon: float, radius_m: float) -> list[dict[str, Any]] | None:
        """The towns within the radius as OSM nodes, and as areas the ones that the point is in."""
        raise NotImplementedError

    async def _streets(self, lat: float, lon: float, radius_m: float) -> list[dict[str, Any]] | None:
        """The named streets within the radius as OSM ways with their geometry."""
        raise NotImplementedError

    async def _signs(
        self, lat: float, lon: float, numbers_m: float | None, names_m: float, pattern: str | None
    ) -> tuple[set[str], set[str]] | None:
        """The house numbers within ``numbers_m`` and the names within ``names_m`` that fit the pattern."""
        raise NotImplementedError

    async def _street_names(self, pattern: str, lat: float, lon: float, radius_m: float) -> set[str] | None:
        """The names of streets that fit the pattern, in a square that holds the whole circle."""
        raise NotImplementedError

    def _heard(self, said: T | None) -> T | None:
        self.silent = said is None
        return said

    async def nearby_towns(
        self, lat: float, lon: float, n: int, radius_m: float
    ) -> tuple[list[Option] | None, str | None]:
        """Up to ``n`` towns, nearest first, and which one the user is in. None: couldn't ask."""
        elements = self._heard(await self._towns(lat, lon, radius_m))
        return (None, None) if elements is None else pick_towns(elements, lat, lon, n)

    async def nearby_streets(
        self, lat: float, lon: float, n: int, radius_m: float
    ) -> tuple[list[Option] | None, str | None]:
        elements = self._heard(await self._streets(lat, lon, radius_m))
        return (None, None) if elements is None else pick_streets(elements, lat, lon, n)

    async def confirm_clue(
        self, kind: str, text: str, lat: float, lon: float, radius_m: float, block_radius_m: float = 564.0
    ) -> bool | None:
        """True if the map has this clue near the user; None if it couldn't say."""
        found = await self.confirm_clues([(kind, text)], lat, lon, radius_m, block_radius_m)
        return found[(kind, text)]

    async def confirm_clues(
        self,
        clues: Iterable[tuple[str, str]],
        lat: float,
        lon: float,
        radius_m: float,
        block_radius_m: float = 564.0,
    ) -> dict[tuple[str, str], bool | None]:
        """The same for every sign in the photo, in one request instead of one each."""
        clues = list(clues)
        numbers = {c: _house_number(c[1]) for c in clues if c[0] == "house_number"}
        names = [c for c in clues if c[0] in OSM_CHECKABLE and words(c[1])]
        streets = coarse_filter((t for k, t in names if k in _STREET_KINDS), streets=True)
        places = coarse_filter(t for k, t in names if k not in _STREET_KINDS)
        # Long names together, so a sign read as a shop still finds the street it names.
        both = "|".join(p for p in (streets, places) if p) or None
        block = block_radius_m if any(numbers.values()) else None
        got = self._heard(await self._signs(lat, lon, block, radius_m, both)) if block or both else (set(), set())
        if got is None:
            # Not asked: what we would have looked up stays unknown.
            return {c: None if c in names or numbers.get(c) else False for c in clues}
        on_street, near = got
        out: dict[tuple[str, str], bool | None] = {}
        for c in clues:
            kind, text = c
            if kind == "house_number":
                out[c] = bool(numbers[c]) and _has_number(numbers[c], on_street)
            elif c in names:
                out[c] = any(same_place(text, n) for n in near) or (
                    kind in _STREET_KINDS and street_on_map(text, near)
                )
            else:
                out[c] = False
        return out

    async def streets_near(self, names: Iterable[str], lat: float, lon: float, radius_m: float) -> set[str] | None:
        """Every street within the radius that shares a name word with ``names``, however it ends.

        One request for a whole list of possible stand-ins. None if the map couldn't answer.
        """
        names = list(names)
        # Allowing for accents makes the pattern several times longer: skipped only for a long list
        # of names that have none ("Oak", "Maple"...).
        accents = len(names) <= 20 or not all(n.isascii() for n in names)
        rx = coarse_filter(names, streets=True, accents=accents)
        if not rx:
            return None
        return self._heard(await self._street_names(rx, lat, lon, radius_m))

    async def street_absent(self, name: str, lat: float, lon: float, radius_m: float) -> bool | None:
        """True if no street has this name within the radius; None if the map couldn't say."""
        if not street(name).core:
            return False
        near = await self.streets_near([name], lat, lon, radius_m)
        return None if near is None else not street_on_map(name, near)


class EitherMap(Map):
    """Several maps. The next one is asked what the one before it couldn't say."""

    def __init__(self, *maps: Map) -> None:
        self.maps = maps

    async def _first(self, question: str, *a) -> Any:
        for m in self.maps:
            said = await getattr(m, question)(*a)
            if said is not None:
                return said
        return None

    async def _towns(self, *a):
        return await self._first("_towns", *a)

    async def _streets(self, *a):
        return await self._first("_streets", *a)

    async def _signs(self, *a):
        return await self._first("_signs", *a)

    async def _street_names(self, *a):
        return await self._first("_street_names", *a)


class OsmClient(Map):
    """OpenStreetMap, asked through Overpass."""

    def __init__(
        self,
        *,
        overpass_url: str,
        user_agent: str,
        min_interval_s: float = 1.0,
        cache_ttl_s: float = 3600.0,
        cache_size: int = 2000,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        # More than one address, comma separated: the next is tried when one is down. Each address
        # added is one more service that sees the (rounded) location.
        self._urls = [u.strip() for u in overpass_url.split(",") if u.strip()]
        self._client = client or httpx.AsyncClient(
            timeout=45.0,
            headers={"User-Agent": user_agent},
            # A connection that works is worth keeping between two questions about one photo.
            limits=httpx.Limits(max_keepalive_connections=2, keepalive_expiry=60.0),
        )
        self._min_interval = min_interval_s
        self._ttl = cache_ttl_s
        self._cache_size = cache_size
        self._cache: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._slots = asyncio.Semaphore(2)  # what the public server allows one visitor at a time
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._resting: dict[str, float] = {}  # address: until when

    async def _query(self, ql: str) -> list[dict[str, Any]] | None:
        """The elements found, or None if the map couldn't answer."""
        now = time.monotonic()
        hit = self._cache.get(ql)
        if hit and hit[0] > now:
            self._cache.move_to_end(ql)
            return hit[1]
        elements = await self._ask_all(ql)
        if elements is None:
            return None
        self._cache[ql] = (time.monotonic() + self._ttl, elements)
        while len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return elements

    async def _ask_all(self, ql: str) -> list[dict[str, Any]] | None:
        """Every address in turn, until one answers."""
        for url in self._urls:
            if self._resting.get(url, 0.0) > time.monotonic():
                continue
            for asked in range(1, BROKEN_TRIES + 1):
                elements, again = await self._ask(url, ql)
                if elements is not None:
                    return elements
                if again is Again.NO:
                    return None
                if again is Again.BUSY and len(self._urls) == 1 and asked == 1:
                    if self._min_interval:
                        await asyncio.sleep(RETRY_WAIT_S)
                elif again is not Again.NEW_CONNECTION:
                    break
            else:
                self._resting[url] = time.monotonic() + BROKEN_REST_S
        return None

    async def _ask(self, url: str, ql: str) -> tuple[list[dict[str, Any]] | None, Again]:
        """One request: the elements (None if it failed), and whether another try could help."""
        async with self._slots:
            async with self._lock:
                wait = self._min_interval - (time.monotonic() - self._last)
                if wait > 0:
                    await asyncio.sleep(wait)
                self._last = time.monotonic()
            try:
                async with self._client.stream("POST", url, data={"data": ql}) as resp:
                    if resp.status_code != 200:
                        return None, Again.BUSY if resp.status_code in _BUSY else Again.NO
                    if "html" in resp.headers.get("content-type", "").lower():
                        # Left unread on purpose: that closes the connection.
                        return None, Again.NEW_CONNECTION
                    await resp.aread()
            except httpx.TimeoutException:
                return None, Again.ELSEWHERE
            except httpx.HTTPError:
                return None, Again.BUSY
        try:
            body = resp.json()
        except (ValueError, RecursionError):
            return None, Again.BUSY
        elements = body.get("elements") if isinstance(body, dict) else None
        # Out of time or memory comes back as "200 OK" with a note and no (or half the) results.
        if not isinstance(elements, list) or "error" in str(body.get("remark") or "").lower():
            return None, Again.ELSEWHERE
        return elements, Again.NO

    async def _values(self, wanted: list[tuple[str, tuple[str, ...]]], timeout_s: int = 25) -> list[set[str]] | None:
        """The different values of some tags: one set per (what to select, which tags).

        ``make`` always returns one element, also when nothing matched, so an answer without it
        is a failure and not an empty map.
        """
        ql = [f"[out:json][timeout:{timeout_s}];"]
        for i, (select, keys) in enumerate(wanted):
            sets = ",".join(f'v{j}=set(t["{k}"])' for j, k in enumerate(keys))
            ql.append(f"{select};make found{i} {sets};out;")
        elements = await self._query("".join(ql))
        if elements is None:
            return None
        tags = {e.get("type"): e.get("tags") or {} for e in elements}
        if any(f"found{i}" not in tags for i in range(len(wanted))):
            return None
        return [
            {v.strip() for value in tags[f"found{i}"].values() for v in str(value).split(";") if v.strip()}
            for i in range(len(wanted))
        ]

    async def _towns(self, lat: float, lon: float, radius_m: float) -> list[dict[str, Any]] | None:
        return await self._query(
            "[out:json][timeout:25];"
            f"is_in({lat:.6f},{lon:.6f})->.a;"
            'area.a["boundary"="administrative"]["admin_level"="8"]->.city;'
            ".city out tags;"
            f'node["place"~"{TOWN_PLACE_RE}"]["name"]{_around(radius_m, lat, lon)};'
            "out body;"
        )

    async def _streets(self, lat: float, lon: float, radius_m: float) -> list[dict[str, Any]] | None:
        return await self._query(
            "[out:json][timeout:25];"
            f'way["highway"]["name"]{_around(radius_m, lat, lon)};'
            "out tags geom;"
        )

    async def _signs(
        self, lat: float, lon: float, numbers_m: float | None, names_m: float, pattern: str | None
    ) -> tuple[set[str], set[str]] | None:
        """In one request, not one for each sign."""
        wanted: list[tuple[str, tuple[str, ...]]] = []
        if numbers_m:
            wanted.append((f'nwr["addr:housenumber"]{_around(numbers_m, lat, lon)}', ("addr:housenumber",)))
        if pattern:
            wanted.append((f'nwr[~"{NAME_KEYS_RE}"~"{pattern}",i]{_around(names_m, lat, lon)}', NAME_KEYS))
        got = await self._values(wanted)
        if got is None:
            return None
        return (got[0] if numbers_m else set()), (got[-1] if pattern else set())

    async def _street_names(self, pattern: str, lat: float, lon: float, radius_m: float) -> set[str] | None:
        # A square that holds the whole circle is much quicker to search than a circle this big.
        square = square_around(lat, lon, radius_m)
        where = "({1:.4f},{0:.4f},{3:.4f},{2:.4f})".format(*square) if square else _around(radius_m, lat, lon)
        got = await self._values([(f'way["highway"]["name"~"{pattern}",i]{where}', ("name",))], timeout_s=40)
        return None if got is None else got[0]


def pick_towns(
    elements: list[dict[str, Any]], lat: float, lon: float, n: int
) -> tuple[list[Option], str | None]:
    city_names = {
        (e.get("tags") or {}).get("name")
        for e in elements
        if e.get("type") == "area" and (e.get("tags") or {}).get("name")
    }
    by_name: dict[str, tuple[float, float, float]] = {}
    for e in elements:
        if e.get("type") != "node":
            continue
        name = (e.get("tags") or {}).get("name")
        if not name or "lat" not in e:
            continue
        d = haversine_m(lat, lon, e["lat"], e["lon"])
        if name not in by_name or d < by_name[name][0]:
            by_name[name] = (d, e["lat"], e["lon"])
    if not by_name:
        return [], None
    ranked = sorted(by_name.items(), key=lambda kv: kv[1][0])
    true_name = next((nm for nm, _ in ranked if nm in city_names), ranked[0][0])
    inside = [kv for kv in ranked if kv[1][0] <= TOWN_RADIUS_M]
    outside = ranked[len(inside) :]
    chosen = (inside[: max(1, int(n * NEXT_DOOR_SHARE), n - len(outside))] + outside)[:n]
    if true_name not in {nm for nm, _ in chosen}:
        chosen[-1] = (true_name, by_name[true_name])
    options = [
        Option(key=f"t{i:03d}", label=nm, lat=v[1], lon=v[2]) for i, (nm, v) in enumerate(chosen)
    ]
    true_key = next(o.key for o in options if o.label == true_name)
    return options, true_key


def pick_streets(
    elements: list[dict[str, Any]], lat: float, lon: float, n: int
) -> tuple[list[Option], str | None]:
    best: dict[str, tuple[float, float, float]] = {}
    for e in elements:
        name = (e.get("tags") or {}).get("name")
        geom = e.get("geometry") or []
        if not name or not geom:
            continue
        d, plat, plon = min(
            (haversine_m(lat, lon, p["lat"], p["lon"]), p["lat"], p["lon"]) for p in geom
        )
        if name not in best or d < best[name][0]:
            best[name] = (d, plat, plon)
    if not best:
        return [], None
    ranked = sorted(best.items(), key=lambda kv: kv[1][0])[:n]
    options = [
        Option(key=f"s{i:03d}", label=nm, lat=v[1], lon=v[2]) for i, (nm, v) in enumerate(ranked)
    ]
    return options, options[0].key
