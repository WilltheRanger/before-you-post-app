"""Benchmark: how well does an AI geolocate photos before vs after our cleaning?

Input: a folder of photos that still have GPS in EXIF (that GPS is the ground truth).
For each photo we:
  1. strip metadata (so the AI only sees pixels),
  2. ask the attacker model for a location guess   -> "baseline"
  3. run our full pipeline (find clues, blur them), ask again -> "protected"
Then report distance error and accuracy at standard thresholds
(1 / 25 / 200 / 750 / 2500 km, same as GeoShield and Im2GPS papers).

Usage:
  python -m bench.run_benchmark photos/ --out results.csv [--method blur] [--limit 20]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
import time
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import metadata, redact  # noqa: E402

THRESHOLDS_KM = [1, 25, 200, 750, 2500]
EXTS = {".jpg", ".jpeg", ".png", ".heic", ".webp", ".tif", ".tiff"}


def haversine_km(a_lat, a_lon, b_lat, b_lon) -> float:
    r = 6371.0088
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def summarize(rows: list[dict], key: str) -> dict:
    d = [r[key] for r in rows if r.get(key) is not None]
    if not d:
        return {"n": 0}
    out = {"n": len(d), "median_km": round(statistics.median(d), 1), "mean_km": round(statistics.mean(d), 1)}
    for t in THRESHOLDS_KM:
        out[f"acc@{t}km"] = round(100 * sum(x <= t for x in d) / len(d), 1)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--out", default="results.csv")
    ap.add_argument("--method", default="blur", choices=["blur", "pixelate", "blackout"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--mock", action="store_true", help="no API calls, fake guesses (pipeline test only)")
    args = ap.parse_args(argv)

    if args.mock:
        from app.mock import mock_analyze as analyze
    else:
        from app.vision import analyze_image as analyze

    files = sorted(p for p in Path(args.folder).iterdir() if p.suffix.lower() in EXTS)
    rows = []
    for p in files:
        img = Image.open(p)
        gps = metadata.read_gps(img)
        if not gps:
            print(f"skip {p.name}: no GPS ground truth")
            continue
        if args.limit and len(rows) >= args.limit:
            break
        clean = metadata.strip_metadata(img)
        t0 = time.time()
        base = analyze(clean)
        boxes = [c["box"] for c in base.get("clues", [])]
        protected_img = redact.redact(clean, boxes, method=args.method)
        prot = analyze(protected_img)
        row = {"file": p.name, "true_lat": gps["lat"], "true_lon": gps["lon"],
               "n_clues": len(boxes), "seconds": round(time.time() - t0, 1)}
        for tag, res in (("base", base), ("prot", prot)):
            g = res.get("guess")
            row[f"{tag}_place"] = g and g.get("place")
            row[f"{tag}_err_km"] = (round(haversine_km(gps["lat"], gps["lon"], g["lat"], g["lon"]), 2)
                                    if g else None)
        rows.append(row)
        print(f"{p.name}: baseline {row['base_err_km']} km -> protected {row['prot_err_km']} km "
              f"({len(boxes)} clues blurred)")

    if not rows:
        print("No photos with GPS found.")
        return 1
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    summary = {"baseline": summarize(rows, "base_err_km"), "protected": summarize(rows, "prot_err_km"),
               "method": args.method}
    print(json.dumps(summary, indent=2))
    Path(args.out).with_suffix(".summary.json").write_text(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
