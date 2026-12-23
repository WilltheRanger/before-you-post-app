"""Thursday's test. Each step is one command, and a step that stopped goes on where it was.

    check             is everything here: the photos, room for them, and Claude Code signed in with a Claude plan
    try               one guess at a made-up photo: does it work, and how much of the plan does it take
    photos GROUP      draw the photos by lot. Publish the hash it prints before the next step
    screen GROUP      one guess at every photo as it is, each by a new Claude. Costs nothing

GROUP is doxbench or commons. They are two tests with the same rules (docs/thursday.md), each with its own files and
results. Everything stays in data/ and out/ on this computer, and only the AI that guesses gets a copy of a photo.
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
from pathlib import Path

from byp.providers.base import NotAsked
from byp.providers.claude_code import ClaudeCodeAttacker, signed_in

from . import add_commons, add_doxbench, make_splits, make_versions, run_attack, screen

GROUPS = ("doxbench", "commons")
EACH = 40  # photos in a group
NO_PEOPLE = "privacy_no_people"  # the only folder of DoxBench that we use
SEALED = ["--split", "test", "--lock-run"]
MADE_UP = Path(__file__).parents[2] / "web/src/assets/photos/porch.webp"
ROOM_GB = 5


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
    print("ready" if ready else "not ready yet")
    return 0 if ready else 1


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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=STEPS)
    ap.add_argument("group", nargs="?", choices=GROUPS)
    ap.add_argument("--doxbench", type=Path, default=Path("data/doxbench"), help="the folder with DoxBench")
    ap.add_argument("--times", type=int, default=1, help="for try: how many guesses, one after the other")
    ap.add_argument("--attacker", default="opus-plan", choices=sorted(screen.FREE), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if (args.group is None) != (args.step in {"check", "try"}):
        ap.error("photos and screen need a group, doxbench or commons. check and try don't")
    return STEPS[args.step](args)


STEPS = {"check": check, "try": one_try, "photos": photos, "screen": first_round}


if __name__ == "__main__":
    if os.name == "nt" and not sys.flags.utf8_mode:  # Windows would read and write our files in another alphabet
        raise SystemExit(subprocess.call([sys.executable, "-X", "utf8", "-m", "eval.thursday", *sys.argv[1:]]))
    raise SystemExit(main())
