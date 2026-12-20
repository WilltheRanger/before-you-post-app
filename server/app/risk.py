"""Turn metadata and visual findings into one 0 to 100 risk score."""
from __future__ import annotations

REVEAL_WEIGHT = {"country": 4, "region": 7, "city": 12, "neighborhood": 18, "exact_address": 28}
CONF_WEIGHT = {"low": 0.4, "medium": 0.7, "high": 1.0}


def score(meta: dict, vision: dict | None) -> dict:
    pts = 0.0
    reasons = []
    if meta.get("has_gps"):
        pts += 60
        reasons.append("Exact GPS location is stored in the file")
    other = [f for f in meta.get("findings", []) if f["kind"] != "gps"]
    if other:
        pts += min(10, 2 * len(other))
        reasons.append(f"{len(other)} other metadata fields (device, time, owner)")

    if vision and vision.get("clues"):
        vis = 0.0
        for c in vision["clues"]:
            vis += REVEAL_WEIGHT[c["reveals"]] * (c["importance"] / 5)
        guess = vision.get("guess") or {}
        vis *= 0.6 + 0.4 * CONF_WEIGHT.get(guess.get("confidence", "low"), 0.4)
        pts += min(50, vis)
        reasons.append(f"{len(vision['clues'])} visual clues an AI can use")

    total = int(min(100, round(pts)))
    level = "low" if total < 25 else "medium" if total < 50 else "high" if total < 75 else "critical"
    return {"score": total, "level": level, "reasons": reasons}
