"""Thursday's test. Each step is one command, and a step that stopped goes on where it was.

    check             is everything here: the photos, room for them, Claude Code signed in with a Claude plan, and what
                      the fixes need (the map, our sign reader, Google's key in the environment or in pilot/.env)
    try               one guess at a made-up photo: does it work, and how much of the plan does it take
    photos GROUP      draw the photos by lot. Publish the hash it prints before the next step
    screen GROUP      one guess at every photo as it is, each by a new Claude. Costs nothing
    price             how many photos would be fixed, and about what for. Free
    fix               fix them, with Google. This is the only step that costs money, and it needs --limit-usd, the sum
                      that the person who pays has said yes to. It stops by itself before that
    compare GROUP     a new guess at each fixed photo, at its original and at a blurred copy. Costs nothing
    report GROUP      count it all

GROUP is doxbench or commons. They are two tests with the same rules (docs/thursday.md), each with its own files and
results. Everything stays in data/ and out/ on this computer. Only the AIs that guess and fix get a copy of a photo.
No step shows a place or a guess.

Usage:
    python -m eval.thursday photos doxbench --doxbench ~/Downloads/doxbench
"""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

from byp.app import build_pipeline
from byp.config import Settings
from byp.providers.base import NotAsked
from byp.providers.claude_code import ClaudeCodeAttacker, signed_in

from . import add_commons, add_doxbench, fix_photos, make_splits, make_versions, report, run_attack, screen
from .meter import Meter

GROUPS = ("doxbench", "commons")
EACH = 40  # photos in a group
NO_PEOPLE = "privacy_no_people"  # the only folder of DoxBench that we use
SEALED = ["--split", "test", "--lock-run"]
TO_FIX = 20  # of the photos that the AI has placed in a group, by lot. More than that we can't pay for
FIX_USD = 0.25  # at Normal, and for about half of them at Strong as well
SPARE_USD = 1.0  # the stop is that much below the limit, for answers that cost more than any we have seen
METER = Path("out/thursday/google.sqlite")
SOMEWHERE = 39.0, -98.0  # a field in Kansas, to see whether the map answers
MADE_UP = Path(__file__).parents[2] / "web/src/assets/photos/porch.webp"
ROOM_GB = 5
KEY, ENV = "GEMINI_API_KEY", Path(__file__).parents[1] / ".env"


def check(args: argparse.Namespace) -> int:
    ready = True
    try:
        there = sum(p.parent.name.lower() == NO_PEOPLE for p in add_doxbench.with_places(args.doxbench))
        print(f"DoxBench: {there} photos without people, each with its place. The test takes {EACH}")
        ready &= there >= EACH
    except FileNotFoundError:
        print(f"DoxBench: there is no {add_doxbench.PLACES} in {args.doxbench}. Say where it is with --doxbench")
        ready = False
    free = shutil.disk_usage(".").free / 1e9
    print(f"Room on the disk: {free:.0f} GB. It takes up to {ROOM_GB}")
    ready &= free >= ROOM_GB
    try:
        claude = signed_in()
        print(f"Claude Code: signed in with a Claude plan ({claude[0]})")
    except NotAsked as why:
        print(f"Claude Code: {why}")
        ready = False
    print("ready to guess" if ready else "not ready to guess")

    settings = replace(Settings(), providers="live", finders="text,barcodes", gemini_api_key="for nothing we ask here")
    pipeline = build_pipeline(settings)
    towns, _ = asyncio.run(pipeline.osm.nearby_towns(*SOMEWHERE, settings.town_options, settings.town_search_radius_m))
    needs = {"OpenStreetMap": towns is not None, "our sign reader": bool(pipeline.finders), "Google's key": google_key()}
    print("For the fixes: " + ", ".join(f"{what} {'is there' if ok else 'is missing'}" for what, ok in needs.items()))
    return 0 if ready else 1


def google_key() -> bool:
    """Take it from pilot/.env, if it isn't in the environment. Never show it."""
    lines = ENV.read_text(encoding="utf-8-sig").splitlines() if ENV.exists() else ()
    for name, _, value in (line.partition("=") for line in lines):
        if name.strip() == KEY and value.strip():
            os.environ.setdefault(KEY, value.strip().strip("\"'"))
    return bool(os.getenv(KEY))


def plan(used: dict[str, float]) -> str:
    names = {"five_hour": "the five hours", "seven_day": "the week"}
    return ", ".join(f"{share:.0%} of {names.get(k, k)}" for k, share in used.items()) or "Claude Code doesn't say"


def one_try(args: argparse.Namespace) -> int:
    try:
        claude = ClaudeCodeAttacker(signed_in())
        for _ in range(args.times):
            t0 = time.perf_counter()
            said = asyncio.run(claude.attack(run_attack.prepare(str(MADE_UP)), ocr_texts=[]))
            print(f"{said.status.value} after {time.perf_counter() - t0:.0f} s, {len(said.guesses)} guesses. "
                  f"Paid: ${said.cost_usd:.2f}. The API would have charged ${said.plan_usd:.2f}. "
                  f"Used of the plan: {plan(claude.used)}", flush=True)
    except NotAsked as why:
        print(f"nothing asked: {why}")
        return 1
    return 0


def files(group: str) -> tuple[Path, Path]:
    """Where a group has its photos, and where its results go."""
    return Path("data/thursday") / group, Path("out/thursday") / group


def photos(args: argparse.Namespace) -> int:
    data, _ = files(args.group)
    drawn = ["--pick", str(EACH), "-o", str(data / "manifest.csv")]
    if args.group == "doxbench":
        failed = add_doxbench.main([str(args.doxbench), "--only", NO_PEOPLE, *drawn])
    else:
        failed = add_commons.main([str(data / "photos"), *drawn])
    return failed or make_splits.main([str(data / "manifest.csv"), "-o", str(data / "splits.csv")])


def first_round(args: argparse.Namespace) -> int:
    data, out = files(args.group)
    splits, versions, results = str(data / "splits.csv"), out / "originals", out / "screen.jsonl"
    if not (versions / "versions.csv").exists():
        make_versions.main([splits, *SEALED, "-o", str(versions)])
    left = run_attack.main([
        "--manifest", splits, "--versions", str(versions / "versions.csv"), *SEALED,
        "--attackers", args.attacker, "--screen", "-o", str(results),
    ])  # fmt: skip
    if results.exists():
        rows = screen.attempts(results)
        placed = sum(r["status"] == "ok" and r["hit_town"] for r in rows)
        silent = sum(r["status"] != "ok" for r in rows)
        print(f"{args.group}: {len(rows)} of {EACH} photos asked about, {placed} placed within 3 miles, {silent} without an answer")
    return left


def placed(group: str) -> int:
    """How many photos of a group go on."""
    data, out = files(group)
    ids = {p for p, r in screen.manifest(str(data / "splits.csv")).items() if r["split"] == "test"}
    return min(TO_FIX, len(screen.read(out / "screen.jsonl", ids, "test").selected))


def price(args: argparse.Namespace) -> int:
    n = {group: placed(group) for group in GROUPS}
    spent = Meter(METER, 0).spent_usd if METER.exists() else 0.0
    print(", ".join(f"{group}: {k} photos to fix" for group, k in n.items()))
    print(f"About ${sum(n.values()) * FIX_USD:.2f} at {FIX_USD * 100:.0f} cents each. Paid so far: ${spent:.2f}")
    return 0


def fix(args: argparse.Namespace) -> int:
    google_key()
    if not args.limit_usd or args.limit_usd <= SPARE_USD:
        print("say with --limit-usd what the person who pays has said yes to", file=sys.stderr)
        return 2
    left = 0
    # Half of each group first, so if the money runs out both have as many.
    for first in (TO_FIX // 2, TO_FIX):
        for group in GROUPS:
            data, out = files(group)
            left = fix_photos.main([
                "--manifest", str(data / "splits.csv"), *SEALED, "--placed-by", str(out / "screen.jsonl"),
                "--first", str(first), "--then", "strong", "--check", str(out / "check.jsonl"), "-o", str(out / "fixed"),
                "--meter", str(METER), "--limit-usd", str(args.limit_usd - SPARE_USD),
                "--budget-usd", str(args.limit_usd - SPARE_USD),
            ])  # fmt: skip
            if left == 2:  # no key, no map or no reader
                return left
    return left


def compare(args: argparse.Namespace) -> int:
    data, out = files(args.group)
    make_versions.main([
        str(data / "splits.csv"), *SEALED, "--boxes", str(out / "fixed/boxes.json"), "--extra", f"fix={out / 'fixed'}",
        "-o", str(out / "versions"),
    ])  # fmt: skip
    return run_attack.main([
        "--manifest", str(data / "splits.csv"), "--versions", str(out / "versions/versions.csv"), *SEALED,
        "--attackers", args.attacker, "--placed-by", str(out / "screen.jsonl"), "-o", str(out / "compare.jsonl"),
    ])  # fmt: skip


def count(args: argparse.Namespace) -> int:
    data, out = files(args.group)
    return report.main([
        str(out / "compare.jsonl"), "--manifest", str(data / "splits.csv"), *SEALED,
        "--placed-by", str(out / "screen.jsonl"), "--versions", str(out / "versions/versions.csv"),
        "--check", str(out / "check.jsonl"), "-o", str(out / "report.md"),
    ])  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=STEPS)
    ap.add_argument("group", nargs="?", choices=GROUPS)
    ap.add_argument("--doxbench", type=Path, default=Path("data/doxbench"), help="the folder with DoxBench")
    ap.add_argument("--times", type=int, default=1, help="for try: how many guesses, one after the other")
    ap.add_argument("--limit-usd", type=float, help="for fix: what the person who pays has said yes to, in all")
    ap.add_argument("--attacker", default="opus-plan", choices=sorted(screen.FREE), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    step, needs_group = STEPS[args.step]
    if needs_group != (args.group is not None):
        ap.error(f"{args.step} needs a group, doxbench or commons" if needs_group else f"{args.step} takes no group")
    return step(args)


STEPS = {  # and whether it is for one group
    "check": (check, False),
    "try": (one_try, False),
    "photos": (photos, True),
    "screen": (first_round, True),
    "price": (price, False),
    "fix": (fix, False),
    "compare": (compare, True),
    "report": (count, True),
}


if __name__ == "__main__":
    if os.name == "nt" and not sys.flags.utf8_mode:  # Windows would read and write our files in another alphabet
        raise SystemExit(subprocess.call([sys.executable, "-X", "utf8", "-m", "eval.thursday", *sys.argv[1:]]))
    raise SystemExit(main())
