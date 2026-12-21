"""The rules: code, not the AI, decides the band and whether a photo passed.

Threat model: the attacker we defend against is a tool-using agent (a strong
model with web search, maps and Street View) that reads every sign in the
photo and searches it. The in-app models are a fast pre-screen of what such an
agent would find, so these rules are strict:

- Readable street signs, house numbers and address text fail the check on
  their own, whatever the guess distance or town score. Confirmed on the map
  near the user (or not checkable because the map is down), they mean the
  agent can find your block.
- Any other named clue that checks out on the map near the user also means
  "block".
- A strong checklist "yes" for signage an agent can search fails the check.
- A file that still has GPS saved in it fails: anyone who gets the file can
  read the exact spot, no AI needed.
- Refusals, safety blocks and errors are "unknown", never a pass.

"Passed" means passed this pre-screen, never "safe".
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .business import Match
from .geo import Band, band_for_distance, haversine_m, valid_lat_lon
from .images import Box
from .prompts import STRONG_CHECKLIST
from .providers.base import (
    HARD_TEXT_CLUES,
    WARNING_ONLY,
    AttackResult,
    ScoreResult,
    Status,
)


@dataclass(frozen=True)
class CheckedClue:
    kind: str
    box: Box | None
    has_text: bool
    confirmed: bool | None  # None: could not check (OSM down or not checkable)
    warning_only: bool  # scene clue our edits don't change
    business: Match | None = None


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
    if any(
        type(g.lat) not in (int, float) or type(g.lon) not in (int, float) or not valid_lat_lon(g.lat, g.lon)
        for g in attack.guesses
    ):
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
    checklist_block_cutoff: float = 0.8,
    require_score: bool = True,
    require_street: bool = False,
    gps_in_file: bool = False,
) -> Verdict:
    reasons: list[str] = []
    dist = closest_guess_m(attack, lat, lon)

    if attack.status is not Status.OK:
        reasons.append(f"attacker_{attack.status.value}")
        band = Band.UNKNOWN
    else:
        band = band_for_distance(dist, block_radius_m, town_radius_m)
        if dist is None:
            reasons.append("guess_missing")

    floor: Band | None = None

    # 0. GPS saved in the file gives the spot away without looking at the photo.
    if gps_in_file:
        reasons.append("gps_in_file")
        floor = Band.BLOCK

    # 1. Readable street signs, house numbers and address text: hard fail.
    hard = [c for c in clues if c.kind in HARD_TEXT_CLUES and c.has_text]
    if hard:
        reasons.append("readable_location_text")
        if any(c.confirmed is not False for c in hard):
            floor = Band.BLOCK  # confirmed nearby, or the map couldn't be checked
        else:
            floor = floor or Band.TOWN  # read but not found nearby: still searchable

    # 2. Any other name that checks out on the map near the user: block.
    confirmed = [c for c in clues if c.confirmed and c.kind not in HARD_TEXT_CLUES]
    if confirmed:
        reasons.append("confirmed_clue")
        floor = Band.BLOCK
    if any(c.business is Match.UNKNOWN for c in clues):
        reasons.append("business_lookup_unknown")
    if any(c.business is Match.SEARCHABLE for c in clues):
        reasons.append("business_searchable")
        floor = floor or Band.TOWN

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
            elif street_nc is None and require_score:
                reasons.append("street_score_unknown")
        elif require_score and require_street:
            reasons.append("street_score_missing")
        checklist_hits = sorted(q for q, p in score.checklist.items() if p >= checklist_yes_cutoff)
        # 3. Strong "yes" on searchable signage: fail, and at least "town".
        strong = sorted(
            q for q, p in score.checklist.items() if q in STRONG_CHECKLIST and p >= checklist_block_cutoff
        )
        if strong:
            reasons.extend(f"checklist_{q}" for q in strong)
            floor = floor if floor is Band.BLOCK else Band.TOWN

    if floor is not None:
        band = floor if band is Band.UNKNOWN else _worse(band, floor)
    elif any(r.endswith(("_missing", "_unknown")) or r.startswith(("attacker_", "scorer_")) for r in reasons):
        band = Band.UNKNOWN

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
