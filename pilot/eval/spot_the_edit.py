"""Can people tell which photo we edited? A page that asks about 100 adults, and the count of what they say.

Everybody gets ten photos that our fix changed, each beside its untouched original, and picks the edited one. Somebody
who can't tell is right half the time. Two more pairs show a photo that was blurred, the usual way to hide
something, so we also know whether people were looking.

"build" makes the page. It draws the pairs by lot, so that nobody picks the pretty ones, and only from photos of
public places, because the page shows the untouched photos too. It writes

    OUT/page         what people see. It doesn't know which photo of a pair we edited
    OUT/pairs.json   the answers, for the server and for "report"
    OUT/review.html  every pair with its answer, for the team: look through them before the link goes out

A server that is deployed with OUT in pilot/out/spot shows the page at /spot, scores the picks and keeps them in
Supabase (byp/spot.py).

"again" makes the page once more in a folder that has one, with the same pairs and pictures. An older page has the
answers in it, and no server shows it.

Photos from Wikimedia Commons need --credits, the file that add_commons.py wrote. Their licences ask us to say who took
them, which licence it is and that we changed them. The page says it under each pair on the last screen, and for all of
them on credits.html, which the first screen links to.

"report" adds the picks up. It reads the table spot_picks, exported as CSV, and text files with the picks that
didn't reach the server: their page asks people to copy a word that starts with BYP and to send it to us.

Usage:
    python -m eval.spot_the_edit build --manifest data/splits.csv --versions out/versions/versions.csv \
        --check out/check.jsonl -o out/spot [--credits data/commons/credits.csv] [--leave-out 3f9a1c,07be42]
    python -m eval.spot_the_edit again out/spot
    python -m eval.spot_the_edit report spot_picks.csv [sent.txt] --test out/spot/pairs.json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import os
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

import numpy as np
from PIL import Image

from byp.config import Settings
from byp.fix.edit_loop import SCENE_KINDS
from byp.images import decode_safely, encode_jpeg, social_compress
from byp.spot import answer

from .make_splits import OPEN
from .metrics import pixels_changed, shared, wilson
from .report import load_checked
from .screen import SEED, TRIO, lot, manifest, may_show, require, sealed

PAGE = Path(__file__).with_name("spot_page")
EACH, CHECKS = 10, 2  # what one person sees: pairs with our fix, and blurred ones
BOTH = ("untouched", "edited")
# What the last screen says that we changed. The other kinds read well as they are.
WORDS = {
    "map_or_address_text": "address",
    "bin_hauler": "name on a bin",
    "qr_code": "barcode",
    "boarding_pass": "ticket",
    "instruction_text": "note",
    "vegetation": "trees",
    "house": "house front",
    "other": "scene",
}
SCENERY = SCENE_KINDS | {"other"}  # repainted by the image model. The rest is lettering, on signs and plates
SENT = re.compile(r"BYP-([0-9a-f]{32})((?:-[0-9a-f]{6}[xy]\d{1,4})+)")


def as_posted(path: str, settings: Settings) -> bytes:
    """A photo as it looks in a post. The untouched one takes the whole way that the fixed one took, through our
    server's copy: otherwise it would be a little sharper, and that would give the other one away."""
    limits = {"max_bytes": 50 * 1024 * 1024, "max_pixels": 100_000_000}
    img = decode_safely(Path(path).read_bytes(), **limits, long_edge=settings.export_long_edge)
    again = decode_safely(encode_jpeg(img, 95), **limits)
    return social_compress(again, long_edge=settings.social_long_edge, quality=settings.social_jpeg_quality)


def read_credits(files: list[str]) -> dict[str, dict[str, str]]:
    """Who took each open photo, and under which licence they gave it to everybody."""
    credits = {}
    for file in files:
        with open(file, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                r["licence_url"] = r["licence_url"].replace("http://", "https://", 1)
                right = r["by"] and r["licence"] and r["page"].startswith("https://commons.wikimedia.org/")
                require(right and r["licence_url"].startswith("https://creativecommons.org/"), "a photo without its credit")
                credits[r.pop("photo_id")] = r
    return credits


def credits_page(credits: list[dict[str, str]]) -> str:
    """By name, so it doesn't say which photo comes when."""
    links = [
        "<li>{}, {}</li>".format(*(f'<a href="{html.escape(url)}">{html.escape(words)}</a>' for url, words in both))
        for both in (((c["page"], c["by"]), (c["licence_url"], c["licence"])) for c in sorted(credits, key=lambda c: c["by"]))
    ]
    return (PAGE / "credits.html").read_text(encoding="utf-8").replace("<li></li>", "\n        ".join(links))


def write(out: Path, test: dict, pictures: dict[tuple[str, str], bytes]) -> None:
    """The page, and beside it what only the server and the team may see. ``pictures``: by pair, untouched or edited."""
    before = json.loads((out / "pairs.json").read_text())["pairs"] if (out / "pairs.json").exists() else []
    files = {}
    for pair in test["pairs"]:
        for role in BOTH:
            data = pictures[pair["id"], role]
            # The seed and the photos' IDs are public. A name made from those would tell which one is edited.
            pair[role] = f"{hashlib.sha256(data).hexdigest()[:12]}.jpg"
            files[pair[role]] = data
    page = out / "page"
    page.mkdir(parents=True, exist_ok=True)
    for name in sorted(files):  # not the untouched one first: the server says when a file was written
        (page / name).write_bytes(files[name])
    for name in ("spot.css", "spot.js"):
        shutil.copy(PAGE / name, page / name)
    thanks = [p["credit"] for p in test["pairs"] if "credit" in p]
    if thanks:
        (page / "credits.html").write_text(credits_page(thanks), encoding="utf-8")
    pairs = [{"id": p["id"], "photos": sorted(p[role] for role in BOTH), "blurred": p["blurred"]} for p in test["pairs"]]
    told = {k: test[k] for k in ("id", "each", "checks", "server", "app")} | {"credits": bool(thanks), "pairs": pairs}
    around, behind = (PAGE / "index.html").read_text(encoding="utf-8").split("{}")

    def with_data(data: dict) -> str:
        return around + json.dumps(data).replace("</", "<\\/") + behind

    (page / "index.html").write_text(with_data(told), encoding="utf-8")
    review = with_data(told | {"answers": [answer(p) for p in test["pairs"]]})
    (out / "review.html").write_text(review.replace("<head>", '<head>\n    <base href="page/" />'), encoding="utf-8")
    half = out / "pairs.half"
    half.write_text(json.dumps(test))
    os.replace(half, out / "pairs.json")
    # What an earlier draw showed would stay online, and an older page had all of its files here.
    for name in {p[role] for p in before for role in BOTH}:
        (out / name).unlink(missing_ok=True)
        if name not in files:
            (page / name).unlink(missing_ok=True)
    for name in ("index.html", "spot.css", "spot.js", "credits.html") if before else ():
        (out / name).unlink(missing_ok=True)


def again(args: argparse.Namespace) -> int:
    out = Path(args.folder)
    require((out / "pairs.json").is_file(), f"there is no pairs.json in {out}")
    test = json.loads((out / "pairs.json").read_text())
    pictures = {}
    for pair in test["pairs"]:
        for role in BOTH:
            new, old = out / "page" / pair[role], out / pair[role]
            pictures[pair["id"], role] = (new if new.exists() else old).read_bytes()
    write(out, test, pictures)
    print(f"the same {len(test['pairs'])} pairs and pictures in a new page. Look through them: {out / 'review.html'}")
    return 0


def build(args: argparse.Namespace) -> int:
    people = manifest(args.manifest)
    credits = read_credits(args.credits)
    public = {p for p, row in people.items() if may_show(row)}
    paths: dict[str, dict[str, str]] = defaultdict(dict)
    unchanged = set()
    owners: dict[Path, str] = {}
    for file in args.versions:
        with open(file, newline="") as f:
            for r in csv.DictReader(f):
                p, name, path = r["photo_id"], r["version"], Path(r["path"])
                if name not in TRIO:
                    continue
                require(args.lock_run or p not in people or not sealed(people[p]), "test is sealed until --lock-run")
                require(name not in paths[p], "duplicate photo version")
                require(owners.setdefault(path.resolve(), p) == p, "the same file belongs to two photo IDs")
                paths[p][name] = str(path)
                if name != "original" and "pixels_changed" in r and not 0 < float(r["pixels_changed"]) <= 1:
                    unchanged.add(p)
                if path.stem.lower().startswith("dox-") or "doxbench" in path.as_posix().lower().split("/"):
                    public.discard(p)
    changed = [p for p, v in paths.items() if p not in unchanged and len(set(v.values())) == 3]
    said = {photo: r for file in args.check for photo, r in load_checked(file).items()}
    settings = Settings()
    posted = {}
    for p in set(changed) & public:
        record = said.get((p, "fix"), {})
        if args.check and (not record.get("fixes") or record.get("band") == "unknown"):
            continue
        # Compare the final display copies. A different path or metadata alone is not an edit.
        copies = {name: as_posted(paths[p][name], settings) for name in TRIO}
        rgb = [np.asarray(Image.open(io.BytesIO(copies[name]))) for name in TRIO]
        if all(rgb[0].shape == other.shape and pixels_changed(rgb[0], other) > 0 for other in rgb[1:]):
            posted[p] = copies
    open_to_all = list(posted)
    unwanted = {x for x in args.leave_out.split(",") if x}
    queue = sorted((p for p in open_to_all if lot(args.seed, p)[:6] not in unwanted), key=lambda p: lot(args.seed, p))
    pairs = queue[: min(args.pairs, len(queue) - args.blurred)] if len(queue) > args.blurred else []
    blurred = queue[len(pairs) : len(pairs) + args.blurred]
    print(
        f"{len(paths)} photos, {len(changed)} of them changed by the fix, {len(open_to_all)} of those taken in a public"
        f" place, {len(open_to_all) - len(queue)} left out by hand"
    )
    if args.require_count and len(pairs) < args.pairs:
        print(f"need {args.pairs + args.blurred} eligible photos, have {len(queue)}. No page built.", file=sys.stderr)
        return 1
    if len(pairs) < EACH:
        print(f"that makes {len(pairs)} pairs, and one person sees {EACH}. Is place_type \"public\" in the manifest?", file=sys.stderr)
        return 1

    require(len({lot(args.seed, p)[:6] for p in queue}) == len(queue), "duplicate pair IDs. Use another seed")
    open_photos = {p for p in queue if people[p]["source"].strip().lower() == OPEN}
    require(open_photos <= credits.keys(), "photos from Wikimedia Commons are only shown with --credits")
    shown, pictures = [], {}
    for photo_id in pairs + blurred:
        version = "blur" if photo_id in blurred else "fix"
        kinds = [f.split(":")[0] for f in said.get((photo_id, "fix"), {}).get("fixes", [])]
        words = list(dict.fromkeys(WORDS.get(k, k.replace("_", " ")) for k in kinds))
        shown.append({"id": lot(args.seed, photo_id)[:6], "blurred": version == "blur", "changed": words})
        for role, name in zip(BOTH, ("original", version)):
            pictures[shown[-1]["id"], role] = posted[photo_id][name]
        if kinds:
            shown[-1]["scenery"] = not SCENERY.isdisjoint(kinds)
        if photo_id in credits:
            shown[-1]["credit"] = credits[photo_id]
        print(f"  {shown[-1]['id']}  {photo_id}{'  (blurred)' if version == 'blur' else ''}")

    test = {
        "id": lot(args.seed, *(p["id"] for p in shown))[:8],
        "each": EACH,
        "checks": min(CHECKS, len(blurred)),
        "server": "/v1/spot",
        "app": args.app,
        "pairs": shown,
    }
    out = Path(args.out)
    write(out, test, pictures)
    print(f"{len(pairs)} pairs and {len(blurred)} blurred ones, drawn by lot. Look through them: {out / 'review.html'}")
    return 0


def picks_in(text: str, edited: dict[str, str]) -> list[tuple[str, str, bool, int]]:
    """Whose test, which pair, right or wrong, and for how many seconds they looked. ``edited``: x or y for each pair."""
    if text.lstrip("\ufeff").startswith("test,"):
        rows = csv.DictReader(text.lstrip("\ufeff").splitlines())
        return [(r["test"].replace("-", ""), r["pair"], r["correct"][0] == "t", int(r["seconds"])) for r in rows]
    return [
        (test, p[:6], p[6] == edited.get(p[:6]), int(p[7:]))
        for test, picks in SENT.findall(text) for p in picks.strip("-").split("-")
    ]  # fmt: skip


def report(args: argparse.Namespace) -> int:
    test = json.loads(Path(args.test).read_text())
    blurred = {p["id"]: p["blurred"] for p in test["pairs"]}
    edited = {p["id"]: "x" if p["edited"] < p["untouched"] else "y" for p in test["pairs"]}  # as the page names them
    picks: dict[tuple[str, str], tuple[bool, int]] = {}
    strange = 0
    for file in args.picks:
        for who, pair, right, seconds in picks_in(Path(file).read_text(), edited):
            strange += pair not in blurred
            if pair in blurred:
                picks.setdefault((who, pair), (right, seconds))
    ours = {k: v for k, v in picks.items() if not blurred[k[1]]}
    if not ours:
        print("no picks for this test in there", file=sys.stderr)
        return 1

    people = sorted({who for who, _ in ours})
    pairs = sorted({pair for _, pair in ours})
    seen, right = np.zeros((2, len(people), len(pairs)), int)
    for (who, pair), (ok, _) in ours.items():
        seen[people.index(who), pairs.index(pair)] = 1
        right[people.index(who), pairs.index(pair)] = ok
    ours_right = shared(right, seen)
    print(f"{len(people)} people, {len(ours):,} picks on {len(pairs)} pairs, {median(s for _, s in ours.values()):.0f} seconds a pair")
    if strange:
        print(f"({strange} picks belong to pairs that this test doesn't have, and don't count)")
    print(f"\nOur fix: {ours_right.fmt()} picked the edited photo. Guessing gets 50%.")
    if ours_right.lo > 0.5:
        print(f"That is more than guessing: they saw about {200 * ours_right.p - 100:.0f}% of the edits and guessed at the rest.")
    elif ours_right.hi < 0.5:
        print("That is worse than guessing: the untouched photo looked edited.")
    else:
        print("That is no better than guessing.")

    scenery = {p["id"]: p.get("scenery") for p in test["pairs"]}
    for kind, what in ((False, "Only lettering changed"), (True, "Trees, hills or houses changed too")):
        some = [i for i, pair in enumerate(pairs) if scenery[pair] is kind]
        if len(some) > 1:
            print(f"  {what}, {len(some)} pairs: {shared(right[:, some], seen[:, some]).fmt()}")

    checks = {k: ok for k, (ok, _) in picks.items() if blurred[k[1]]}
    if checks:
        print(f"Blur: {wilson(sum(checks.values()), len(checks)).fmt()} picked the blurred photo.")
        asleep = {who for (who, _), ok in checks.items() if not ok}
        awake = [i for i, who in enumerate(people) if who not in asleep]
        if asleep and awake:
            rest = shared(right[awake], seen[awake])
            print(f"Without the {len(asleep)} people who missed a blurred one: {rest.fmt()}.")

    found = sorted(zip(pairs, right.sum(axis=0), seen.sum(axis=0)), key=lambda r: -r[1] / r[2])
    print("\nFound most often (review.html shows them):")
    for pair, k, n in found[:5]:
        print(f"  {pair}  {k} of {n}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    b = sub.add_parser("build", help="draw the pairs and make the page")
    b.add_argument("--manifest", required=True, help="splits.csv, with place_type")
    b.add_argument("--versions", required=True, nargs="+", help="versions.csv from make_versions, one or more, with the versions fix and blur")
    b.add_argument("--check", nargs="+", default=[], help="what fix_photos wrote, one file or more: what was changed in each photo")
    b.add_argument("--credits", nargs="+", default=[], help="credits.csv from add_commons, for photos from Wikimedia Commons")
    b.add_argument("--pairs", type=int, default=30)
    b.add_argument("--blurred", type=int, default=4, help="photos to blur, besides the pairs")
    b.add_argument("--leave-out", default="", metavar="IDS", help="pairs that shouldn't be shown, with commas between them")
    b.add_argument("--seed", type=int, default=SEED)
    b.add_argument("--lock-run", action="store_true", help="allow versions from the authorized test run")
    b.add_argument("--require-count", action="store_true", help="stop unless the full requested draw is eligible")
    b.add_argument("--app", default="/", help="where the app is, for the link on the last screen")
    b.add_argument("-o", "--out", required=True)
    b.set_defaults(run=build)
    a = sub.add_parser("again", help="make the page once more, with the same pairs and pictures")
    a.add_argument("folder", help="where build wrote it")
    a.set_defaults(run=again)
    r = sub.add_parser("report", help="add up the picks")
    r.add_argument("picks", nargs="+", help="the exported table, and text files with picks that were sent to us")
    r.add_argument("--test", required=True, help="pairs.json from build")
    r.set_defaults(run=report)
    args = ap.parse_args(argv)
    if args.run == build and (args.pairs < EACH or args.blurred < 0):
        ap.error(f"use at least {EACH} pairs and a non-negative number of controls")
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
