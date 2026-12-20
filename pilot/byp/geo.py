"""Distances, bands and location rounding."""

from __future__ import annotations

import math
from enum import Enum

EARTH_RADIUS_M = 6_371_008.8


class Band(str, Enum):
    """The only location result the app ever shows."""

    BLOCK = "block"  # the AI found your block (within 1,850 ft)
    TOWN = "town"  # your town (within 3 miles)
    FAR = "far"  # far off
    UNKNOWN = "unknown"  # refusal, safety block or error: never a pass


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def band_for_distance(distance_m: float | None, block_m: float, town_m: float) -> Band:
    if distance_m is None:
        return Band.UNKNOWN
    if distance_m <= block_m:
        return Band.BLOCK
    if distance_m <= town_m:
        return Band.TOWN
    return Band.FAR


def round_location(lat: float, lon: float, step_m: float) -> tuple[float, float]:
    """Snap a point to a grid of roughly ``step_m`` metres.

    Grid snapping (rather than adding noise) means repeated checks from the
    same spot reveal nothing more than one check does.
    """
    if step_m <= 0:
        return lat, lon
    lat_step = math.degrees(step_m / EARTH_RADIUS_M)
    lat_r = round(lat / lat_step) * lat_step
    cos_lat = max(math.cos(math.radians(lat_r)), 1e-6)
    lon_step = lat_step / cos_lat
    lon_r = round(lon / lon_step) * lon_step
    return lat_r, lon_r


def valid_lat_lon(lat: float, lon: float) -> bool:
    return (
        math.isfinite(lat)
        and math.isfinite(lon)
        and -90.0 <= lat <= 90.0
        and -180.0 <= lon <= 180.0
    )
