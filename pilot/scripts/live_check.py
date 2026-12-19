"""Live test: run one photo through the real pipeline and print what happened.

For the team's own debugging only. It prints the attacker's closest-guess
distance and the scorer's raw confidences, which the app never shows.
Use photos of public places only.

    BYP_PROVIDERS=live GEMINI_API_KEY=... python scripts/live_check.py photo.jpg \
        --lat 10.0 --lon -140.3 [--mode photo] [--ocr "Example Ave"]

If the photo has GPS in its EXIF, --lat/--lon can be left out.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from byp.app import build_pipeline  # noqa: E402
from byp.config import Settings  # noqa: E402
from byp.images import read_exif_gps  # noqa: E402


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--mode", default="photo")
    ap.add_argument("--ocr", action="append", default=[])
    args = ap.parse_args()

    data = Path(args.image).read_bytes()
    lat, lon = args.lat, args.lon
    if lat is None or lon is None:
        gps = read_exif_gps(data)
        if not gps:
            print("no --lat/--lon and no GPS in the file", file=sys.stderr)
            return 2
        lat, lon = gps
        print(f"using EXIF GPS")
    os.environ.setdefault("BYP_PROVIDERS", "live")
    settings = Settings()
    pipe = build_pipeline(settings)
    out = await pipe.run(data, lat=lat, lon=lon, mode=args.mode, ocr_texts=args.ocr)
    v, a, s = out.verdict, out.attack, out.score

    print(f"\nproviders={settings.providers} attacker={pipe.attacker.name} scorer={getattr(pipe.scorer, 'name', None)}")
    print(f"attack: status={a.status.value} detail={a.detail!r} guesses={len(a.guesses)} clues={len(a.clues)}")
    if v.closest_guess_m is not None:
        print(f"  closest guess: {v.closest_guess_m/1000:.2f} km from the (rounded) location")
    for c in v.clues:
        print(f"  clue {c.kind:<20} confirmed={c.confirmed} box={c.box.as_list() if c.box else None}")
    if s is None:
        print("score: none")
    else:
        print(f"score: status={s.status.value} detail={s.detail!r}")
        for name, cs in (("town", s.town), ("street", s.street)):
            if cs:
                print(
                    f"  {name}: p_true={cs.p_true} chance={cs.chance:.3f} n={cs.n_options} "
                    f"top1={cs.top1_correct} near_chance={cs.near_chance(settings.near_chance_multiple)}"
                )
        if s.checklist:
            print("  checklist:", json.dumps({k: round(p, 3) for k, p in sorted(s.checklist.items())}))
    print(f"\nVERDICT band={v.band.value} passed={v.passed} reasons={v.reasons}")
    print(f"cost~${out.cost_usd:.4f} timings_ms={out.timings_ms}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
