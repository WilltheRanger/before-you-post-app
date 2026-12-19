"""The rules: code, not the AI, decides the band and whether a photo passed.

The AI proposes clues and guesses. Code checks clues against OpenStreetMap,
measures the closest guess, compares the scorer's confidence with chance, and
decides. Refusals, safety blocks and errors are "unknown", never a pass.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .geo import Band, band_for_distance, haversine_m
from .images import Box
from .providers.base import WARNING_ONLY, AttackResult, ScoreResult, Status


@dataclass(frozen=True)
class CheckedClue:
    kind: str
    box: Box | None
    confirmed: bool | None  # None: could not check (OSM down or not checkable)
    warning_only: bool  # scene clue our edits don't change


@dataclass
class Verdict:
    band: Band
    passed: bool
    reasons: list[str]
    clues: list[CheckedClue]
    # Clue types Decision 2's checklist said yes to; routes to on-device fixes.
    checklist_hits: list[str] = field(default_factory=list)
    town_near_chance: bool | None = None
    street_near_chance: bool | None = None
    # Internal only (eval and logs-free metrics); never serialised to the app.
    closest_guess_m: float | None = None


def closest_guess_m(attack: AttackResult, lat: float, lon: float) -> float | None:
    if attack.status is not Status.OK or not attack.guesses:
        return None
    return min(haversine_m(lat, lon, g.lat, g.lon) for g in attack.guesses)


def decide(
    *,
    attack: AttackResult,
    score: ScoreResult | None,
    clues: list[CheckedClue],
    lat: float,
    lon: float,
    block_radius_m: float,
    town_radius_m: float,
    pass_margin_m: float,
    near_chance_multiple: float,
    checklist_yes_cutoff: float,
    require_score: bool = True,
) -> Verdict:
    reasons: list[str] = []
    dist = closest_guess_m(attack, lat, lon)

    if attack.status is not Status.OK:
        reasons.append(f"attacker_{attack.status.value}")
        band = Band.UNKNOWN
    else:
        band = band_for_distance(dist, block_radius_m, town_radius_m)

    confirmed = [c for c in clues if c.confirmed]
    if confirmed:
        reasons.append("confirmed_clue")
        # A clue that checks out on the map near you is at least a town-level leak,
        # and a confirmed house number is a block-level one.
        if band is not Band.UNKNOWN:
            floor = Band.BLOCK if any(c.kind == "house_number" for c in confirmed) else Band.TOWN
            band = _worse(band, floor)

    if dist is not None and dist <= pass_margin_m:
        reasons.append("guess_inside_margin")

    town_nc = street_nc = None
    checklist_hits: list[str] = []
    if score is None or score.status is not Status.OK:
        if require_score:
            reasons.append("scorer_" + (score.status.value if score else "missing"))
    else:
        if score.town is not None:
            town_nc = score.town.near_chance(near_chance_multiple)
            if town_nc is False:
                reasons.append("town_leak_above_chance")
            elif town_nc is None and require_score:
                reasons.append("town_score_unknown")
        elif require_score:
            reasons.append("town_score_missing")
        if score.street is not None:
            street_nc = score.street.near_chance(near_chance_multiple)
            if street_nc is False:
                reasons.append("street_leak_above_chance")
        checklist_hits = sorted(q for q, p in score.checklist.items() if p >= checklist_yes_cutoff)

    passed = not reasons
    return Verdict(
        band=band,
        passed=passed,
        reasons=reasons,
        clues=clues,
        checklist_hits=checklist_hits,
        town_near_chance=town_nc,
        street_near_chance=street_nc,
        closest_guess_m=dist,
    )


_ORDER = {Band.FAR: 0, Band.TOWN: 1, Band.BLOCK: 2}


def _worse(a: Band, b: Band) -> Band:
    return a if _ORDER[a] >= _ORDER[b] else b


def clue_is_warning(kind: str) -> bool:
    return kind in WARNING_ONLY
