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

--placed-by SCREEN.jsonl restricts fixes to originals placed within 3 miles, and --first N to the first N of those in
the order of the lot. --spot-photos N draws N public photos across tune and test, independent of screening. Together
these form a union. Use the same folder and check file on resumption. These options count earlier spend and never
re-buy an attempted fix. Ordinary runs without them still retry errors.

--then strong fixes a photo that doesn't pass our check once more, from the original, at that level, as the app offers
a person. The last copy that the check had an answer for counts. The first level paints nothing in a photo that it
can't get past our check, and nothing more once that shows: such a copy is no fix, and never counts.

--limit-usd with --meter FILE is a stop that no request gets past (meter.py). Runs that name the same file share it.

--only-map with --map FILE asks the map all that a fix asks, about every photo, and fixes none. That is free. What the
map said stays in FILE and in the folder of the same name, so a run that names it later has it all.

This is the real thing: it needs GEMINI_API_KEY and pip install -e ".[eval,fix]". Allow about 12 cents per fix. --budget-usd starts no photo
that may take the run past it, which is an estimate. Get approval before paying for any stage.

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
import json
import math
import os
import sys
import time
from collections import Counter, deque
from collections.abc import Iterable
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path

from byp.app import build_fixer, build_pipeline
from byp.config import Settings
from byp.fix.edit_loop import LEVELS, SCENE_KINDS, VIEW_TELLS, alike, share
from byp.fix.flow import FixOutcome
from byp.fix.standins import US_STREETS, free_street_names
from byp.geo import Band, round_location
from byp.images import Box, ImageRejected, decode_safely, encode_jpeg
from byp.limits import CallBudget, SpendGuard, paid_from

from . import screen
from .ledger import Lane, Purse, run_lanes, sum_up
from .make_splits import sealed_hash
from .meter import Meter
from .patient_map import map_of_a_test
from .report import load_checked
from .run_attack import in_order

VERSION = "fix"
ABOUT_USD = 0.12  # a photo at Normal. Live on Dec 22 a porch with four clues cost 11 cents, a busy yard 17
IN_VAIN = 3  # photos in a row without an answer: then it's the key, the credits or the map, not the photos
NO_MAP = "the map doesn't answer, and no photo can pass without it"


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
    """What the blurred version blurs: the very parts that the fix changed, and any sign that it saw and left. Not what
    the fix left in as part of the view: nobody blurs a hill."""
    parts = [(f.kind, f.box) for f in fixed.fixes]
    view = [n.box for n in fixed.not_fixed if n.reason == "part_of_the_scene"]
    left = [(c["kind"], Box(*c["box"])) for c in found] + [(n.kind, n.box) for n in fixed.not_fixed]
    for kind, box in left:
        if kind in SCENE_KINDS or any(alike(box, b) for b in view):
            continue
        if not any(share(box, b) > 0.5 for _, b in parts):
            parts.append((kind, box))
    return [{"kind": kind, "box": box.as_list()} for kind, box in parts]


class Shelf:
    """The fixed photos, and what is known about them."""

    def __init__(self, folder: Path, check: Path) -> None:
        self.folder, self.check, self.boxes = folder, check, folder / "boxes.json"

    def forget_unfinished(self) -> None:
        """Take out what an interrupted fix has left, so that it can start again. A meter has counted what it cost."""
        known = json.loads(self.boxes.read_text()) if self.boxes.exists() else {}
        recorded = load_checked(self.check)
        for marker in self.folder.glob("*.fixing"):
            if (marker.stem, VERSION) not in recorded:
                (self.folder / f"{marker.stem}.jpg").unlink(missing_ok=True)
                if known.pop(marker.stem, None) is not None:
                    self.boxes.write_text(json.dumps(known))
            marker.unlink()

    def recorded(self, split_ids: set[str], levels: list[str], purse: Purse) -> set[str]:
        """Never infer permission to repeat a paid request from a missing or inconsistent receipt."""
        screen.require(not any(self.folder.glob("*.fixing")),
                       "a fix may have been interrupted. Reconcile its cost and receipt before continuing")
        attempted = set()
        for row in screen.attempts(self.check) if self.check.exists() else ():
            if row.get("version") != VERSION:
                continue
            p = row.get("photo_id")
            screen.require(isinstance(p, str) and p in split_ids and p not in attempted
                           and row.get("level") in levels and screen.number(row.get("cost_usd")),
                           "use one fix ledger per split and level")
            attempted.add(p)
            purse.pay(VERSION, row["cost_usd"])
        artifacts = {p.stem for p in self.folder.glob("*.jpg")}
        if self.boxes.exists():
            artifacts.update(json.loads(self.boxes.read_text()))
        screen.require(artifacts <= attempted, "fixed files without receipts. Restore the matching check ledger")
        return attempted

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
    every = screen.manifest(args.manifest)
    photos = {p: r for p, r in every.items() if r.get("split") == args.split}
    screen.require_open(list(photos.values()), args.split, args.lock_run)
    if not photos:
        print(f"no photos in the split {args.split!r}", file=sys.stderr)
        return 2
    if args.split == "test":
        print("sealed test set, to compare with the hash we published:", sealed_hash(list(every.values())))
    split_ids = set(photos)
    staged = args.placed_by is not None or args.spot_photos is not None
    if staged:
        inputs = [Path(args.manifest)]
        if args.placed_by is not None:
            inputs.append(Path(args.placed_by))
        if args.check:
            inputs.append(Path(args.check))
        if args.out:
            inputs.append(Path(args.out) / "boxes.json")
        screen.distinct(*inputs)
        source = screen.read(Path(args.placed_by), set(photos), args.split) if args.placed_by is not None else None
        hits = source.selected if source else set()
        if args.not_in is not None:  # an earlier run has had its one try at these
            screen.distinct(args.not_in, Path(args.placed_by), Path(args.check))
            hits = hits - {r.get("photo_id") for r in screen.attempts(args.not_in)}
        if args.first is not None:
            hits = set(in_lot(hits)[: args.first])
        spot = set()
        if args.spot_photos is not None:
            # One draw across both photographers. Intersect with the requested split before opening a file.
            spot = screen.spot_draw(every, args.spot_photos) & photos.keys()
        photos = {p: photos[p] for p in sorted(hits | spot)}
        print(f"{len(hits)} screen hits, {len(spot)} in the spot draw, {len(hits & spot)} in both. "
              f"{len(photos)} distinct photos in this split.")
        if args.dry_run and source:
            spent = sum(r.get("cost_usd", 0) for r in source.rows)
            fixes = ABOUT_USD * len(photos)
            fresh = 0.0 if source.attacker in screen.FREE else 3 * len(hits) * screen.BATCH_USD
            print(f"Split estimate: screen ${spent:.2f} recorded, fixes ${fixes:.2f}, fresh attempts ${fresh:.2f}. "
                  f"Total ${spent + fixes + fresh:.2f} before tax, including overlaps once. Not a hard limit.")
        if not photos:
            return 0
    settings = Settings()
    if args.dry_run and not (staged and args.check and args.out):
        return dry_run(photos, settings.export_long_edge)

    shelf = Shelf(Path(args.out), Path(args.check))
    levels = [args.level, *([args.then] if args.then else [])]
    purse = Purse(args.budget_usd, first_estimate=ABOUT_USD * len(levels) if staged else None)
    order = in_lot(photos)
    each = {"pictures_usd": args.pictures_usd or math.inf, "rest_usd": args.rest_usd or math.inf}
    meter = Meter(args.meter, args.limit_usd, **each) if args.meter and not args.dry_run else None
    if meter:
        shelf.forget_unfinished()
    allowed = list(LEVELS) if args.any_level else levels
    attempted = shelf.recorded(split_ids, allowed, purse) if staged else set()
    if meter:
        purse.spent = meter.spent_usd  # by all the runs that share it, and by fixes that were cut off
    done = {p for p in order if shelf.said(p)}
    if not staged:
        attempted = done
        for p in done:
            purse.learn(VERSION, shelf.said(p)["cost_usd"])
    waiting = deque(p for p in order if p not in attempted)
    print(f"{len(waiting)} photos to fix ({len(done)} already done)")
    if staged and len(done) + len(waiting) < len(photos):
        print("Some earlier attempts have no usable fix. They stay inconclusive. Check the folder before continuing.")
    if args.dry_run:
        return dry_run({p: photos[p] for p in waiting}, settings.export_long_edge)
    if not waiting:
        return 0 if len(done) == len(order) else 1
    # As the server is deployed (modal_app.py), without the limits that are meant for visitors. Nobody is waiting, so
    # nothing is asked a second time beside the first, and the map and each photo get all the time they need.
    settings = replace(settings, providers="live", fix_engine="edit", finders=settings.finders or "text,barcodes",
                       ask_again_s=300.0, fix_max_s=0)  # fmt: skip
    if args.only_map:
        check = build_pipeline(replace(settings, gemini_api_key="for nothing we ask here"))
        check.osm = map_of_a_test(settings, args.map)
        return await only_map(check, settings, {p: photos[p] for p in waiting})
    if not settings.gemini_api_key:
        print("GEMINI_API_KEY is not set", file=sys.stderr)
        return 2
    if purse.spent >= purse.limit:
        print("The recorded fixes have used this budget.")
        return 1
    calls = CallBudget(sys.maxsize)
    with meter.listening() if meter else nullcontext():
        check = build_pipeline(settings, calls, SpendGuard(math.inf))
        check.osm = map_of_a_test(settings, args.map)
        fixer = build_fixer(settings, check, calls)
    if not check.finders:
        print('our own sign reader doesn\'t work here, and the server has one: pip install -e ".[fix]"', file=sys.stderr)
        return 2

    in_vain = n = 0
    total = len(waiting)
    ends: list[str] = []  # why no more photos can be fixed now, if so

    async def make(group: list[str]) -> bool:
        nonlocal in_vain, n
        (photo_id,) = group
        tab = SpendGuard(math.inf).reserve(0.0)
        unfit = why = ""
        try:
            jpeg, lat, lon = await asyncio.to_thread(as_sent, photos[photo_id], settings.export_long_edge)
        except ImageRejected as exc:
            unfit = why = str(exc)
        else:
            on_map = await ask_map(check, settings, lat, lon)  # nothing has been paid for this photo yet
            if on_map is None:
                ends.append(NO_MAP)
                return False
            if not on_map:
                unfit = why = "no_streets_on_the_map"

        async def fix(level: str) -> tuple[FixOutcome, list[dict]]:
            found: list[dict] = []

            async def on_event(event: dict) -> None:
                if event["type"] == "found":
                    found.extend(event["clues"])

            with paid_from(tab):
                out = await fixer.run(jpeg, lat=lat, lon=lon, level=level, on_event=on_event, give_up=level != levels[-1])
                return out, found

        t0 = time.perf_counter()
        marker = shelf.folder / f"{photo_id}.fixing"
        if staged:
            shelf.folder.mkdir(parents=True, exist_ok=True)
            marker.touch(exist_ok=False)
        fixed, found, level = None, [], args.level
        earlier: list[dict] = []  # what our check said about the levels before the one that counts
        for this in () if unfit else levels:
            try:
                outcome, clues = await fix(this)
            except ImageRejected as exc:
                unfit = why = str(exc)
                break
            except Exception as exc:  # noqa: BLE001 - one photo that breaks something must not cost us the others
                why = f"error_{type(exc).__name__}"
                break
            silent = outcome.after.verdict.band is Band.UNKNOWN
            gave_up = fixed is not None and fixed.stopped == VIEW_TELLS
            if fixed is None or gave_up or not silent:
                if fixed:
                    v = fixed.after.verdict
                    earlier.append({"level": level, "band": v.band.value, "reasons": v.reasons})
                    if gave_up:
                        earlier[-1]["stopped"] = fixed.stopped
                fixed, found, level = outcome, clues, this
            if silent or outcome.after.verdict.passed:
                break
        if fixed is not None and fixed.stopped == VIEW_TELLS and level != levels[-1]:
            fixed = None  # it gave up here, and the next level broke off
        purse.pay(VERSION, tab.spent)
        if meter and any(cut is tab for cut in meter.stopped):
            marker.unlink(missing_ok=True)  # cut off by our own stop or by the account, so it says nothing about the fix
            ends.append(meter.why)
            return False
        row = {"photo_id": photo_id, "version": VERSION, "level": level}
        row |= {"cost_usd": round(tab.spent, 5), "ms": int((time.perf_counter() - t0) * 1000)}
        if earlier:
            row["earlier"] = earlier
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
        if staged:
            marker.unlink()
        n += 1
        in_vain = 0 if answered else in_vain if unfit else in_vain + 1
        word = "passed" if row["passed"] else ("still leaks: " if answered else "no answer: ") + ", ".join(row["reasons"])
        at = f" at {level}" if args.then else ""
        print(f"  {n:>3}/{total}  {photo_id:<12}{row['ms'] / 1000:4.0f} s{100 * tab.spent:6.1f} cents  {word}{at}", flush=True)
        if in_vain == IN_VAIN:
            ends.append(f"{IN_VAIN} photos in a row got no answer. Are there credits left?")
        return in_vain < IN_VAIN

    await run_lanes([Lane(VERSION, waiting, make, args.concurrency)], purse)
    finished = [row for p in order if (row := shelf.said(p))]
    sum_up(purse, Counter({VERSION: len(order) - len(finished)}), "photos")
    if meter:
        print(f"on the meter: ${meter.spent_usd:.2f} of ${meter.limit_usd:.2f}")
    print(f"{len(finished)} of {len(order)} photos are fixed, and {sum(r['passed'] for r in finished)} of those pass our check")
    if ends:
        print(f"It stopped early: {ends[0]}", file=sys.stderr)
        return 2
    return 0 if len(finished) == len(order) else 1


def in_lot(photos: Iterable[str]) -> list[str]:
    """The order in which run_attack tries them, so if the money runs out the first ones have everything."""
    return [p for p, _, _ in in_order([{"photo_id": p, "version": VERSION} for p in photos], 1)]


async def ask_map(check, settings: Settings, lat: float, lon: float) -> bool | None:
    """Whether the map has the towns and streets that a check needs to choose from. None: it doesn't answer.

    It asks all that a fix asks, with made-up signs, because a fix whose map stops answering halfway costs money and
    never passes. Asking is free, and the fix gets the same answers without asking again.
    """
    here = round_location(lat, lon, settings.round_location_m)
    near, _ = await check.osm.nearby_towns(*here, settings.town_options, settings.town_search_radius_m)
    named, _ = await check.osm.nearby_streets(*here, settings.street_options, settings.street_search_radius_m)
    if near is None or named is None:
        return None
    signs = [("street_sign", "Placeholder St"), ("house_number", "1")]
    there = await check.osm.confirm_clues(signs, *here, settings.town_radius_m, settings.block_radius_m)
    if None in there.values() or await free_street_names(check.osm, US_STREETS, *here) is None:
        return None
    towns, _, streets, _ = await check._options(*here)  # looks further away if there are few
    return bool(towns and streets)


async def only_map(check, settings: Settings, photos: dict[str, dict]) -> int:
    """Two photos at a time, as many as the free servers allow one visitor."""
    left, said = deque(photos.values()), Counter()

    async def ask() -> None:
        while left and not said[None]:
            _, lat, lon = await asyncio.to_thread(as_sent, left.popleft(), settings.export_long_edge)
            said[await ask_map(check, settings, lat, lon)] += 1
            print(f"  the map knows {said[True] + said[False]} of {len(photos)} photos", flush=True)

    await asyncio.gather(ask(), ask())
    if said[None]:
        print(f"It stopped early: {NO_MAP}", file=sys.stderr)
        return 2
    print(f"The map has answered for all {len(photos)} photos. {said[False]} are too far from any street to be checked")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True, help="splits.csv with photo_id, path, lat, lon, split")
    ap.add_argument("--split", required=True, help="only photos in this split (e.g. tune)")
    ap.add_argument("--placed-by", metavar="SCREEN.jsonl", help="only originals placed within three miles in this screen")
    ap.add_argument("--first", type=int, metavar="N", help="only the first N of those, in the order of the lot")
    ap.add_argument("--not-in", type=Path, metavar="CHECK.jsonl", help="none of the photos that this earlier run has tried")
    ap.add_argument("--spot-photos", type=int, metavar="N",
                    help="draw N public photos across tune and test, alone or in addition to screen hits")
    ap.add_argument("--lock-run", action="store_true", help="this is the lock run: open the sealed test set")
    ap.add_argument("--dry-run", action="store_true", help="only see whether every photo opens and has a location")
    ap.add_argument("--level", choices=list(LEVELS), default="normal", help="another level needs a folder and a check file of its own")
    ap.add_argument("--then", choices=list(LEVELS), help="and at this level what doesn't pass our check")
    ap.add_argument("--any-level", action="store_true", help="the check file may hold photos fixed at another level: they stay")
    ap.add_argument("--concurrency", type=int, default=3, help="photos at a time")
    ap.add_argument(
        "--budget-usd", type=float,
        help="start no photo that would take the run past this, going by what the last ones cost",
    )
    ap.add_argument("--limit-usd", type=float, help="with --meter: send Google nothing that might go past this")
    ap.add_argument("--pictures-usd", type=float, help="with --meter: the most for the image model, if it has its own key")
    ap.add_argument("--rest-usd", type=float, help="with --meter: the most for everything but the image model")
    ap.add_argument("--meter", type=Path, metavar="FILE", help="where every request to Google is counted")
    ap.add_argument("--map", type=Path, metavar="FILE", help="where the answers of the map are kept, in data/")
    ap.add_argument("--only-map", action="store_true", help="ask the map about every photo, for free, and fix none")
    ap.add_argument("--check", help="where our check's answers go, the same file as run_check's -o")
    ap.add_argument("-o", "--out", help="folder for the fixed photos and boxes.json")
    args = ap.parse_args(argv)
    if args.split == "test" and not args.lock_run:
        ap.error("the test split is sealed until the lock run. If this is it, add --lock-run")
    if args.spot_photos is not None and args.split not in {"test", "tune"}:
        ap.error("draw spot photos from tune and test only")
    if args.budget_usd is not None and not 0 < args.budget_usd < math.inf:
        ap.error("--budget-usd must be positive and finite")
    if (args.meter is None) != (args.limit_usd is None) or not 0 < (args.limit_usd or 1) < math.inf:
        ap.error("--meter and a positive --limit-usd go together")
    if args.first is not None and (args.first < 1 or args.placed_by is None):
        ap.error("--first takes a positive number of the photos that --placed-by selects")
    if args.not_in is not None and not (args.placed_by and args.check):
        ap.error("--not-in goes with --placed-by and --check")
    if (args.pictures_usd or args.rest_usd) and args.meter is None:
        ap.error("--pictures-usd and --rest-usd need --meter")
    if args.concurrency < 1:
        ap.error("--concurrency must be positive")
    if args.only_map and not (args.map and args.check and args.out):
        ap.error("--only-map needs --map, --check and -o")
    if not (args.dry_run or args.only_map) and not (args.budget_usd and args.check and args.out):
        ap.error("--budget-usd, --check and -o are needed (or --dry-run)")
    try:
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        print("stopped: the same command goes on from here")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
