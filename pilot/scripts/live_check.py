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


class StaticTowns:
    """Stand-in for OsmClient when Overpass can't be reached."""

    def __init__(self, names: list[str]) -> None:
        import random

        from byp.providers.base import Option

        self.options = [Option(f"t{i:03d}", n, 0.0, 0.0) for i, n in enumerate(names)]
        self.true_key = self.options[0].key
        random.shuffle(self.options)

    async def nearby_towns(self, lat, lon, n, radius_m):
        return self.options[:n], self.true_key

    async def nearby_streets(self, lat, lon, n, radius_m):
        return [], None

    async def confirm_clue(self, *a, **k):
        return None


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--mode", default="photo")
    ap.add_argument("--ocr", action="append", default=[])
    ap.add_argument("--force-search", action="store_true", help="run the searching attacker even if the pre-screen fails")
    ap.add_argument(
        "--towns",
        help="comma-separated town names, true town first; skips OpenStreetMap "
        "(no street question, no clue confirmation) when Overpass is unreachable",
    )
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
    if args.towns:
        pipe.osm = StaticTowns([t.strip() for t in args.towns.split(",") if t.strip()])
        print("using --towns instead of OpenStreetMap")
    if args.force_search and pipe.searcher is not None:
        from byp.providers.base import AttackResult, Status

        class _PassPrescreen:
            name = "skip-prescreen"

            async def attack(self, image_jpeg, *, ocr_texts):
                return AttackResult(status=Status.OK, guesses=[], clues=[])

        # Guesses from the searcher alone decide; the pre-screen is skipped.
        pipe.attacker = _PassPrescreen()
        pipe.scorer = None
    out = await pipe.run(data, lat=lat, lon=lon, mode=args.mode, ocr_texts=args.ocr)
    v, a, s = out.verdict, out.attack, out.score

    print(f"\nproviders={settings.providers} attacker={pipe.attacker.name} scorer={getattr(pipe.scorer, 'name', None)}")
    print(f"attack: status={a.status.value} detail={a.detail!r} guesses={len(a.guesses)} clues={len(a.clues)}")
    if v.closest_guess_m is not None:
        print(f"  closest guess: {v.closest_guess_m/1000:.2f} km from the (rounded) location")
    for c in v.clues:
        print(f"  clue {c.kind:<20} text={c.has_text} confirmed={c.confirmed} box={c.box.as_list() if c.box else None}")
    for src in (a, out.search):
        for f in (src.clues if src else []):
            print(f"  read: {f.kind:<20} {f.text!r}")
    if out.search is not None:
        sr = out.search
        trace = getattr(pipe.searcher, "last_trace", {})
        print(
            f"search: status={sr.status.value} detail={sr.detail!r} guesses={len(sr.guesses)} clues={len(sr.clues)} "
            f"cost~${sr.cost_usd:.4f} steps={trace.get('steps')} tools={trace.get('tool_calls')} "
            f"grounded={trace.get('grounded')} ms={trace.get('ms')} step_ms={trace.get('step_ms')}"
        )
        if trace.get("http_error"):
            print("  http error:", trace["http_error"])
    else:
        print(f"search: not run (tested_against={out.tested_against})")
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
