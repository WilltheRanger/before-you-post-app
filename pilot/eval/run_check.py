"""Run our own check over the photo versions, so the report can say what a pass is worth.

run_attack.py says which photos an attacker can place. This says which ones the app would have let
through. Together they give the two numbers that matter for a check: how many photos it passed that
somebody could still place, and how many it failed that nobody could.

One JSON line per photo version: the band, passed or not, our reason codes and the cost. Never a
place name, a guess or any text from the photo. Uses the live providers when BYP_PROVIDERS=live
(needs OpenStreetMap and GEMINI_API_KEY, about 2 cents a photo at most).

Usage:
    python -m eval.run_check --manifest data/splits.csv --versions out/versions/versions.csv \
        --budget-usd 5 -o out/check.jsonl
    python -m eval.report out/results.jsonl --versions out/versions/versions.csv --check out/check.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from byp.app import build_pipeline
from byp.config import get_settings
from byp.images import ImageRejected
from byp.limits import CallBudget

from .report import load_checked
from .run_attack import load_versions


async def run(args: argparse.Namespace) -> int:
    versions, truth = load_versions(args)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    answered = {k for k, r in load_checked(out).items() if r["band"] != "unknown"}  # ask again about the rest
    jobs = [v for v in versions if (v["photo_id"], v["version"]) not in answered]
    print(f"{len(jobs)} checks to run ({len(answered)} already done)")

    # The server's daily call limit is for visitors. Here --budget-usd is the limit.
    pipeline = build_pipeline(get_settings(), CallBudget(sys.maxsize))
    sem = asyncio.Semaphore(args.concurrency)
    spent, skipped = 0.0, 0

    async def one(v: dict) -> None:
        nonlocal spent, skipped
        t = truth[v["photo_id"]]
        async with sem:
            if args.budget_usd and spent >= args.budget_usd:
                skipped += 1
                return
            row = {"photo_id": v["photo_id"], "version": v["version"]}
            try:
                res = await pipeline.run(
                    Path(v["path"]).read_bytes(), lat=float(t["lat"]), lon=float(t["lon"]), need_clues=True
                )
            except ImageRejected as exc:
                row |= {"band": "unknown", "passed": False, "reasons": [str(exc)], "cost_usd": 0.0}
            else:
                spent += res.cost_usd
                row |= {
                    "band": res.verdict.band.value,
                    "passed": res.verdict.passed,
                    "reasons": res.verdict.reasons,
                    "checklist_hits": res.verdict.checklist_hits,
                    "cost_usd": round(res.cost_usd, 5),
                    "ms": res.timings_ms.get("total"),
                }
        with out.open("a") as f:
            f.write(json.dumps(row) + "\n")

    await asyncio.gather(*(one(v) for v in jobs))
    print(f"done; estimated spend ${spent:.2f}")
    if skipped:
        print(f"stopped at the ${args.budget_usd:.2f} budget with {skipped} checks left; run again to go on")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True, help="splits.csv with photo_id, lat, lon")
    ap.add_argument("--versions", required=True, help="versions.csv from make_versions")
    ap.add_argument("--only-versions", help="comma-separated version names")
    ap.add_argument("--split", help="only photos in this split (e.g. tune)")
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--budget-usd", type=float, default=0.0, help="start no check once this much is spent")
    ap.add_argument("-o", "--out", required=True)
    return asyncio.run(run(ap.parse_args(argv)))


if __name__ == "__main__":
    raise SystemExit(main())
