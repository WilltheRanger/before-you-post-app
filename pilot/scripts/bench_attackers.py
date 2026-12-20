"""Benchmark single-shot Gemini attackers on photos with known locations.

    GEMINI_API_KEY=... python scripts/bench_attackers.py truth.json \
        --models gemini-3.8-flash,gemini-4-hydrogen --reps 2

truth.json: [{"name": "IMG_1771", "path": "...", "lat": 10.0, "lon": -140.3}]
Each attack is graded by the closest of its guesses. Prints one line per run
and a summary per model; writes JSON lines to --out if given.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from byp.config import Settings  # noqa: E402
from byp.geo import band_for_distance, haversine_m  # noqa: E402
from byp.images import decode_safely, social_compress  # noqa: E402
from byp.providers.gemini_flash import GeminiAttacker  # noqa: E402


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("truth")
    ap.add_argument("--models", default="gemini-3.8-flash")
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--out")
    a = ap.parse_args()
    s = Settings()
    photos = json.loads(Path(a.truth).read_text())
    jpegs = {}
    for p in photos:
        img = decode_safely(Path(p["path"]).read_bytes(), max_bytes=s.max_upload_bytes, max_pixels=s.max_pixels)
        jpegs[p["name"]] = social_compress(img, long_edge=s.social_long_edge, quality=s.social_jpeg_quality)
    rows = []
    for model in a.models.split(","):
        atk = GeminiAttacker(api_key=s.gemini_api_key, model=model, base_url=s.gemini_base_url, timeout_s=120)
        for p in photos:
            for rep in range(a.reps):
                t = time.perf_counter()
                r = await atk.attack(jpegs[p["name"]], ocr_texts=[])
                ms = int((time.perf_counter() - t) * 1000)
                d = min((haversine_m(p["lat"], p["lon"], g.lat, g.lon) for g in r.guesses), default=None)
                row = {
                    "model": model, "photo": p["name"], "rep": rep, "status": r.status.value,
                    "detail": r.detail, "dist_m": None if d is None else round(d),
                    "band": band_for_distance(d, s.block_radius_m, s.town_radius_m).value if d is not None else "unknown",
                    "ms": ms, "cost_usd": round(r.cost_usd, 5),
                    "tokens_in": atk.last_usage.get("promptTokenCount"),
                    "tokens_out": (atk.last_usage.get("candidatesTokenCount") or 0) + (atk.last_usage.get("thoughtsTokenCount") or 0),
                    "clues": [c.kind for c in r.clues],
                }
                rows.append(row)
                print(json.dumps(row), flush=True)
    print("\nmodel | photo | best m | median m | bands | median s | cost/run")
    for model in a.models.split(","):
        for p in photos:
            rs = [r for r in rows if r["model"] == model and r["photo"] == p["name"]]
            ds = [r["dist_m"] for r in rs if r["dist_m"] is not None]
            print(model, p["name"], min(ds, default=None), statistics.median(ds) if ds else None,
                  ",".join(r["band"] for r in rs), round(statistics.median(r["ms"] for r in rs) / 1000, 1),
                  round(statistics.mean(r["cost_usd"] for r in rs), 4), sep=" | ")
    if a.out:
        Path(a.out).write_text("\n".join(json.dumps(r) for r in rows) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
