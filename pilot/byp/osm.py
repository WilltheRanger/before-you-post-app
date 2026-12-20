"""OpenStreetMap lookups through Overpass.

- Nearby towns and streets become the answer options for Decision 2.
- Named clues are confirmed only if OSM has them near the user's location;
  what can't be confirmed is dropped, as the plan says.

Requests are spaced at least ``min_interval_s`` apart (OSM's usage policy)
and cached in memory only. Nothing is written to disk.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections import OrderedDict
from typing import Any

import httpx

from .geo import haversine_m
from .providers.base import OSM_CHECKABLE, Option

TOWN_PLACE_RE = "^(city|town|village|suburb)$"
NAME_KEYS_RE = "^(name|official_name|alt_name|addr:street|brand|operator)$"

STREET_ABBREV = {
    "st": "st(reet)?",
    "street": "st(reet)?",
    "ave": "av(e(nue)?)?",
    "av": "av(e(nue)?)?",
    "avenue": "av(e(nue)?)?",
    "blvd": "b(ou)?l(e)?v(ar)?d",
    "boulevard": "b(ou)?l(e)?v(ar)?d",
    "dr": "dr(ive)?",
    "drive": "dr(ive)?",
    "rd": "r(oa)?d",
    "road": "r(oa)?d",
    "ln": "l(a)?n(e)?",
    "lane": "l(a)?n(e)?",
    "ct": "c(our)?t",
    "court": "c(our)?t",
    "pl": "pl(ace)?",
    "place": "pl(ace)?",
    "pkwy": "p(ar)?kw(a)?y",
    "parkway": "p(ar)?kw(a)?y",
    "hwy": "h(igh)?w(a)?y",
    "highway": "h(igh)?w(a)?y",
}


def _escape_overpass_regex(text: str) -> str:
    escaped = re.escape(text)
    # Overpass strings are double-quoted; keep quotes and backslashes safe.
    return escaped.replace('"', '\\"')


def name_regex(text: str) -> str | None:
    """Build a case-insensitive Overpass regex for a clue's text."""
    tokens = re.findall(r"[A-Za-z0-9']+", text)
    if not tokens:
        return None
    parts = []
    for tok in tokens:
        low = tok.lower()
        parts.append(STREET_ABBREV.get(low, _escape_overpass_regex(low)))
    body = r"[\s.,'-]+".join(parts)
    joined = "".join(tokens)
    if len(joined) < 3:
        return None
    # Short strings must match a whole name; longer ones may be part of one.
    return f"^{body}$" if len(joined) < 5 else body


def _house_number(text: str) -> str | None:
    m = re.fullmatch(r"\s*(\d{1,6}[A-Za-z]?)\s*", text or "")
    return m.group(1) if m else None


class OsmClient:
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
        self._url = overpass_url
        self._client = client or httpx.AsyncClient(
            timeout=30.0, headers={"User-Agent": user_agent}
        )
        self._min_interval = min_interval_s
        self._ttl = cache_ttl_s
        self._cache_size = cache_size
        self._cache: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = asyncio.Lock()
        self._last = 0.0

    async def _query(self, ql: str) -> list[dict[str, Any]] | None:
        now = time.monotonic()
        hit = self._cache.get(ql)
        if hit and hit[0] > now:
            self._cache.move_to_end(ql)
            return hit[1]
        async with self._lock:
            wait = self._min_interval - (time.monotonic() - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                resp = await self._client.post(self._url, data={"data": ql})
            except httpx.HTTPError:
                return None
            finally:
                self._last = time.monotonic()
        if resp.status_code != 200:
            return None
        try:
            elements = resp.json().get("elements", [])
        except ValueError:
            return None
        self._cache[ql] = (time.monotonic() + self._ttl, elements)
        while len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return elements

    async def nearby_towns(
        self, lat: float, lon: float, n: int, radius_m: float
    ) -> tuple[list[Option], str | None]:
        ql = (
            "[out:json][timeout:25];"
            f"is_in({lat:.6f},{lon:.6f})->.a;"
            'area.a["boundary"="administrative"]["admin_level"="8"]->.city;'
            ".city out tags;"
            f'node["place"~"{TOWN_PLACE_RE}"]["name"](around:{radius_m:.0f},{lat:.6f},{lon:.6f});'
            "out body;"
        )
        elements = await self._query(ql)
        if not elements:
            return [], None
        return pick_towns(elements, lat, lon, n)

    async def nearby_streets(
        self, lat: float, lon: float, n: int, radius_m: float
    ) -> tuple[list[Option], str | None]:
        ql = (
            "[out:json][timeout:25];"
            f'way["highway"]["name"](around:{radius_m:.0f},{lat:.6f},{lon:.6f});'
            "out tags geom;"
        )
        elements = await self._query(ql)
        if not elements:
            return [], None
        return pick_streets(elements, lat, lon, n)

    async def confirm_clue(
        self, kind: str, text: str, lat: float, lon: float, radius_m: float, block_radius_m: float = 564.0
    ) -> bool | None:
        """True if OSM has this clue near the user; None if OSM is unreachable."""
        if kind == "house_number":
            num = _house_number(text)
            if not num:
                return False
            ql = (
                "[out:json][timeout:25];"
                f'nwr["addr:housenumber"="{num}"](around:{block_radius_m:.0f},{lat:.6f},{lon:.6f});'
                "out ids;"
            )
        elif kind in OSM_CHECKABLE:
            rx = name_regex(text)
            if not rx:
                return False
            ql = (
                "[out:json][timeout:25];"
                f'nwr[~"{NAME_KEYS_RE}"~"{rx}",i](around:{radius_m:.0f},{lat:.6f},{lon:.6f});'
                "out ids;"
            )
        else:
            return False
        elements = await self._query(ql)
        if elements is None:
            return None
        return len(elements) > 0

    async def street_absent(self, name: str, lat: float, lon: float, radius_m: float) -> bool | None:
        """True if no street has this name within the radius; None if OSM is unreachable."""
        rx = name_regex(name)
        if not rx:
            return False
        body = rx.strip("^$")
        ql = (
            "[out:json][timeout:25];"
            f'way["highway"]["name"~"^{body}$",i](around:{radius_m:.0f},{lat:.6f},{lon:.6f});'
            "out ids 1;"
        )
        elements = await self._query(ql)
        return None if elements is None else len(elements) == 0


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
    chosen = [kv for kv in ranked[:n]]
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
