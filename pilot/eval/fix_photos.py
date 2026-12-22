"""Fix the photos of a split the way the app does, for the attacks to try.

make_versions.py needs a fixed copy of every photo, and the boxes that its blurred version blurs. This makes both
with the server's own code. A photo goes in as the app sends it (2,048 px at most, nothing that was saved in the
file) with the place it was taken, and through the same finders, plan, edits and check.

It writes, in OUT:
    <photo_id>.jpg   what a person would get back, made-up signs included
    boxes.json       the parts that the fix changed, and the signs that it had to leave
and in the --check file a line for each photo, as version "fix":
    what the app would say about it, with our reason codes, the rounds, the time and the cost. Never a place
    name or any text from the photo. run_check.py goes by these lines and doesn't check the photos again: it
    would take our made-up street names for real ones. The fixer checks a copy on which those signs are plain.

A photo whose check got no answer has no fixed copy yet. The same command tries those again, and goes on wherever
it was stopped.

This is the real thing: it needs GEMINI_API_KEY, pip install -e ".[eval,fix]", and OpenStreetMap, which our cloud
containers can't reach, so run it on your own computer. A photo costs about 12 cents and at most about 40, so ask
the adult who pays first. Half the price isn't on offer here: image edits have no such tier.

Usage:
    python -m eval.fix_photos --manifest data/splits.csv --split tune --dry-run     # free: does every photo open?
    python -m eval.fix_photos --manifest data/splits.csv --split tune \
        --budget-usd 5 --check out/check.jsonl -o data/fixed
    python -m eval.make_versions data/splits.csv --split tune \
        --boxes data/fixed/boxes.json --extra fix=data/fixed -o out/versions
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import os
import sys
import time
from collections import Counter, deque
from dataclasses import replace
from pathlib import Path

from byp.app import build_fixer, build_pipeline
from byp.config import Settings
from byp.fix.edit_loop import LEVELS, SCENE_KINDS, share
from byp.fix.flow import FixOutcome
from byp.geo import round_location
from byp.images import Box, ImageRejected, decode_safely, encode_jpeg
from byp.limits import CallBudget, SpendGuard, paid_from

from .ledger import Lane, Purse, run_lanes, sum_up
from .make_splits import sealed_hash
from .report import load_checked
from .run_attack import in_order

VERSION = "fix"
ABOUT_USD = 0.12  # a photo at Normal. Live on Dec 22 a porch with four clues cost 11 cents, a busy yard 17
IN_VAIN = 3  # photos in a row without an answer: then it's the key, the credits or the map, not the photos


def as_sent(row: dict, long_edge: int) -> tuple[bytes, float, float]:
    """The copy of the photo that the app would send (web/src/lib/photo.ts), and where it was taken."""
    try:
        lat, lon = float(row.get("lat") or ""), float(row.get("lon") or "")
    except ValueError:
        lat = lon = math.nan
    if not (abs(lat) <= 90 and abs(lon) <= 180):
        raise ImageRejected("no location in the manifest")
    try:
        data = Path(row["path"]).read_bytes()
    except OSError as exc:
        raise ImageRejected("no such file") from exc
    img = decode_safely(data, max_bytes=50 * 1024 * 1024, max_pixels=100_000_000, long_edge=long_edge)
    return encode_jpeg(img, 95), lat, lon


def to_blur(found: list[dict], fixed: FixOutcome) -> list[dict]:
    """What the blurred version blurs: the very parts that the fix changed, and any sign that it saw and left."""
    parts = [(f.kind, f.box) for f in fixed.fixes]
    left = [(c["kind"], Box(*c["box"])) for c in found] + [(n.kind, n.box) for n in fixed.not_fixed]
    for kind, box in left:
        if kind not in SCENE_KINDS and not any(share(box, b) > 0.5 for _, b in parts):
            parts.append((kind, box))
    return [{"kind": kind, "box": box.as_list()} for kind, box in parts]


class Shelf:
    """The fixed photos, and what is known about them."""

    def __init__(self, folder: Path, check: Path) -> None:
        self.folder, self.check, self.boxes = folder, check, folder / "boxes.json"

    def said(self, photo_id: str) -> dict | None:
        """The fixer's last word on a photo that is done."""
        row = load_checked(self.check).get((photo_id, VERSION))
        done = row and row["band"] != "unknown" and (self.folder / f"{photo_id}.jpg").exists()
        return row if done else None

    def put(self, row: dict, jpeg: bytes | None, boxes: list[dict]) -> None:
        """The line comes last: a photo that was stopped halfway is done again."""
        self.folder.mkdir(parents=True, exist_ok=True)
        self.check.parent.mkdir(parents=True, exist_ok=True)
        if jpeg is not None:
            (self.folder / f"{row['photo_id']}.jpg").write_bytes(jpeg)
            known = json.loads(self.boxes.read_text()) if self.boxes.exists() else {}
            half = self.boxes.with_suffix(".half")
            half.write_text(json.dumps(known | {row["photo_id"]: boxes}))
            os.replace(half, self.boxes)
        with self.check.open("a") as f:
            f.write(json.dumps(row) + "\n")


def dry_run(photos: dict[str, dict], long_edge: int) -> int:
    wrong = 0
    for photo_id, row in photos.items():
        try:
            as_sent(row, long_edge)
        except ImageRejected as exc:
            wrong += 1
            print(f"  {photo_id}: {exc}")
    fine = len(photos) - wrong
    print(f"{fine} of {len(photos)} photos can be fixed, for about ${ABOUT_USD * fine:.2f}")
    return 1 if wrong else 0


async def run(args: argparse.Namespace) -> int:
    with open(args.manifest, newline="") as f:
        every = list(csv.DictReader(f))
    photos = {r["photo_id"]: r for r in every if r.get("split") == args.split}
    if not photos:
        print(f"no photos in the split {args.split!r}", file=sys.stderr)
        return 2
    if args.split == "test":
        print("sealed test set, to compare with the hash we published:", sealed_hash(every))
    settings = Settings()
    if args.dry_run:
        return dry_run(photos, settings.export_long_edge)
    if not settings.gemini_api_key:
        print("GEMINI_API_KEY is not set", file=sys.stderr)
        return 2

    shelf = Shelf(Path(args.out), Path(args.check))
    purse = Purse(args.budget_usd)
    # The order in which run_attack tries them, so if the money runs out the first ones have everything.
    order = [p for p, _, _ in in_order([{"photo_id": p, "version": VERSION} for p in photos], 1)]
    waiting = deque(p for p in order if not shelf.said(p))
    for p in order:
        if row := shelf.said(p):
            purse.learn(VERSION, row["cost_usd"])
    print(f"{len(waiting)} photos to fix ({len(order) - len(waiting)} already done)")
    if not waiting:
        return 0

    # As the server is deployed (modal_app.py), without the limits that are meant for visitors.
    settings = replace(settings, providers="live", fix_engine="edit", finders=settings.finders or "text,barcodes")
    calls = CallBudget(sys.maxsize)
    check = build_pipeline(settings, calls, SpendGuard(math.inf))
    fixer = build_fixer(settings, check, calls)
    if not check.finders:
        print('our own sign reader doesn\'t work here, and the server has one: pip install -e ".[fix]"', file=sys.stderr)
        return 2
    if not await map_answers(check, settings, [photos[p] for p in waiting]):
        print("OpenStreetMap doesn't answer from here, and no photo can pass without it", file=sys.stderr)
        return 2

    in_vain = n = 0
    total = len(waiting)

    async def make(group: list[str]) -> bool:
        nonlocal in_vain, n
        (photo_id,) = group
        found: list[dict] = []

        async def on_event(event: dict) -> None:
            if event["type"] == "found":
                found.extend(event["clues"])

        tab = SpendGuard(math.inf).reserve(0.0)
        t0 = time.perf_counter()
        fixed, unfit = None, False
        try:
            jpeg, lat, lon = await asyncio.to_thread(as_sent, photos[photo_id], settings.export_long_edge)
            with paid_from(tab):
                fixed = await fixer.run(jpeg, lat=lat, lon=lon, level=args.level, on_event=on_event)
        except ImageRejected as exc:
            unfit, why = True, str(exc)
        except Exception as exc:  # noqa: BLE001 - one photo that breaks something must not cost us the others
            why = f"error_{type(exc).__name__}"
        purse.pay(VERSION, tab.spent)
        row = {"photo_id": photo_id, "version": VERSION, "level": args.level}
        row |= {"cost_usd": round(tab.spent, 5), "ms": int((time.perf_counter() - t0) * 1000)}
        if fixed is None:
            row |= {"band": "unknown", "passed": False, "reasons": [why], "checklist_hits": []}
        else:
            v = fixed.after.verdict
            row |= {
                "band": v.band.value,
                "passed": v.passed,
                "reasons": v.reasons,
                "checklist_hits": v.checklist_hits,
                "rounds": fixed.rounds,
                "stopped": fixed.stopped,
                "made_plain": fixed.made_plain,
                "fixes": [f"{f.kind}:{f.action}" for f in fixed.fixes],
                "not_fixed": [f"{x.kind}:{x.reason}" for x in fixed.not_fixed],
            }
        answered = row["band"] != "unknown"
        shelf.put(row, fixed.photo if answered else None, to_blur(found, fixed) if answered else [])
        n += 1
        in_vain = 0 if answered else in_vain if unfit else in_vain + 1
        word = "passed" if row["passed"] else ("still leaks: " if answered else "no answer: ") + ", ".join(row["reasons"])
        print(f"  {n:>3}/{total}  {photo_id:<12}{row['ms'] / 1000:4.0f} s{100 * tab.spent:6.1f} cents  {word}", flush=True)
        if in_vain == IN_VAIN:
            print(f"{IN_VAIN} photos in a row got no answer, so it stops here. Are there credits left?")
        return in_vain < IN_VAIN

    await run_lanes([Lane(VERSION, waiting, make, args.concurrency)], purse)
    done = [row for p in order if (row := shelf.said(p))]
    sum_up(purse, Counter({VERSION: len(order) - len(done)}), "photos")
    print(f"{len(done)} of {len(order)} photos are fixed, and {sum(r['passed'] for r in done)} of those pass our check")
    return 0 if len(done) == len(order) else 1


async def map_answers(check, settings: Settings, rows: list[dict]) -> bool:
    """Ask about the first photo's towns, as its check would. The answer is kept, and nothing is paid for yet."""
    for row in rows:
        try:
            _, lat, lon = await asyncio.to_thread(as_sent, row, settings.export_long_edge)
        except ImageRejected:
            continue
        here = round_location(lat, lon, settings.round_location_m)
        towns, _ = await check.osm.nearby_towns(*here, settings.town_options, settings.town_search_radius_m)
        return towns is not None
    return True  # no photo that can be fixed: each will say why


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True, help="splits.csv with photo_id, path, lat, lon, split")
    ap.add_argument("--split", required=True, help="only photos in this split (e.g. tune)")
    ap.add_argument("--lock-run", action="store_true", help="this is the lock run: open the sealed test set")
    ap.add_argument("--dry-run", action="store_true", help="only see whether every photo opens and has a location")
    ap.add_argument("--level", choices=list(LEVELS), default="normal", help="another level needs a folder and a check file of its own")
    ap.add_argument("--concurrency", type=int, default=3, help="photos at a time")
    ap.add_argument(
        "--budget-usd", type=float,
        help="start no photo that would take the run past this, going by what the last ones cost",
    )
    ap.add_argument("--check", help="where our check's answers go, the same file as run_check's -o")
    ap.add_argument("-o", "--out", help="folder for the fixed photos and boxes.json")
    args = ap.parse_args(argv)
    if args.split == "test" and not args.lock_run:
        ap.error("the test split is sealed until the lock run. If this is it, add --lock-run")
    if not args.dry_run and not (args.budget_usd and args.check and args.out):
        ap.error("--budget-usd, --check and -o are needed (or --dry-run)")
    try:
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        print("stopped: the same command goes on from here")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
