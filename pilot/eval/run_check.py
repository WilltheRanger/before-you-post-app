"""Run our own check over the photo versions, so the report can say what a pass is worth.

run_attack.py says which photos an attacker can place. This says which ones the app would have let
through. Together they give the two numbers that matter for a check: how many photos it passed that
somebody could still place, and how many it failed that nobody could.

One JSON line per photo version: the band, passed or not, our reason codes and the cost. Never a
place name, a guess or any text from the photo. Uses the live providers when BYP_PROVIDERS=live
(needs OpenStreetMap and GEMINI_API_KEY, about a cent a photo).

The photos that fix_photos.py fixed are left out: give it the same file, and what the app would say about them is
there already. This check can't tell. It reads the made-up name on a sign and takes it for a real one, while the
fixer checks a copy on which our signs are plain.

Like the attacks, the looks at a photo are asked at half the price, where an answer takes minutes.
--full-price asks for them now. Versions that are the same picture are checked once.

Usage:
    BYP_PROVIDERS=live python -m eval.run_check --manifest data/splits.csv --versions out/versions/versions.csv \
        --budget-usd 5 -o out/check.jsonl
    python -m eval.report out/results.jsonl --versions out/versions/versions.csv --check out/check.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import Counter, deque
from dataclasses import replace
from pathlib import Path

from byp.app import build_pipeline
from byp.config import get_settings
from byp.images import ImageRejected
from byp.limits import CallBudget

from .ledger import Lane, Purse, run_lanes, sum_up
from .report import load_checked
from .run_attack import Pictures, load_versions, shared


async def run(args: argparse.Namespace) -> int:
    versions, truth = load_versions(args)
    pictures = Pictures(versions)
    versions = pictures.different
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    def answered() -> dict[tuple[str, str], dict]:
        return {k: r for k, r in load_checked(out).items() if r["band"] != "unknown"}

    def unanswered() -> list[dict]:
        done = answered()
        return [v for v in versions if (v["photo_id"], v["version"]) not in done]

    def share() -> None:
        """A line for every version that is the same picture as one with an answer."""
        done = answered()
        new = [shared(r, v) for (p, version), r in done.items() for v in pictures.twins(p, version) if (p, v) not in done]
        with out.open("a") as f:
            f.writelines(json.dumps(r) + "\n" for r in new)

    share()
    waiting = deque(unanswered())
    print(f"{len(waiting)} checks to run ({len(versions) - len(waiting)} already done)")
    if any(v["version"] == "fix" for v in waiting):
        print(
            f"note: {out} has no answer from fix_photos about some of the fixed photos. If it made them, stop: "
            "this check takes the made-up names on their signs for real ones.",
            file=sys.stderr,
        )

    settings = get_settings()
    if not args.full_price:
        settings = replace(settings, flex=True, ask_again_s=0.0)  # slow is what we asked for: no second try
    # The server's daily call limit is for visitors. Here --budget-usd is the limit.
    pipeline = build_pipeline(settings, CallBudget(sys.maxsize))
    purse = Purse(args.budget_usd)

    async def make(group: list[dict]) -> bool:
        (v,) = group
        t = truth[v["photo_id"]]
        row = {"photo_id": v["photo_id"], "version": v["version"]}
        try:
            res = await pipeline.run(
                Path(v["path"]).read_bytes(), lat=float(t["lat"]), lon=float(t["lon"]), need_clues=True
            )
        except ImageRejected as exc:
            row |= {"band": "unknown", "passed": False, "reasons": [str(exc)], "cost_usd": 0.0}
        else:
            purse.pay("check", res.cost_usd)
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
        return True

    try:
        await run_lanes([Lane("check", waiting, make, args.concurrency or (2 if args.full_price else 16))], purse)
    finally:
        share()
    sum_up(purse, Counter(check=len(unanswered())), "checks")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True, help="splits.csv with photo_id, lat, lon")
    ap.add_argument("--versions", required=True, help="versions.csv from make_versions")
    ap.add_argument("--only-versions", help="comma-separated version names")
    ap.add_argument("--split", help="only photos in this split (e.g. tune)")
    ap.add_argument("--lock-run", action="store_true", help="open the test split during the authorized lock run")
    ap.add_argument("--concurrency", type=int, default=0, help="checks at a time (default 16, or 2 with --full-price)")
    ap.add_argument("--full-price", action="store_true", help="answers in seconds, for twice the money")
    ap.add_argument(
        "--budget-usd", type=float, default=0.0,
        help="start no check that would take the run past this, going by what the last ones cost",
    )
    ap.add_argument("-o", "--out", required=True)
    args = ap.parse_args(argv)
    if args.split == "test" and not args.lock_run:
        ap.error("test is sealed until --lock-run")
    if "BYP_PROVIDERS" not in os.environ:  # the server's default is made-up answers, and they would stay in the file
        ap.error("set BYP_PROVIDERS=live first (or fake, to try this without any AI)")
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
