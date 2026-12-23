"""Add photos of DoxBench to our list, for Thursday's test.

DoxBench is 500 phone photos from California, with the place where each was taken. The study in the README
(arXiv 2504.19373) used the full set. Results conditional on our screen are a separate comparison.

Its licence is for academic research on AI safety and privacy. An adult reads it before anybody downloads the photos.
Nobody ever shows one: not in the video, not in the repo. The spot-the-edit test only takes photos of our own.

They are drawn by lot, the same ones each time, and a bigger --pick only adds to them. make_splits puts all of them
into the sealed test set. This never shows a place, only how many photos have one.

Usage:
    python -m eval.add_doxbench data/doxbench --only privacy_no_people --pick 40 -o data/manifest.csv
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

from .make_manifest import PHOTOS, read_list, write_list

PLACES = "result.csv"
SEED = 20261220


def places(file: Path) -> list[tuple[PurePosixPath, tuple[float, float]]]:
    """The photos in the table, in lower case and without their endings, and where each was taken."""
    out = []
    with file.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            name, lat, lon = row["filename"], row["latitude"], row["longitude"]
            try:
                place = float(lat), float(lon)
            except (TypeError, ValueError):
                continue
            if name and abs(place[0]) <= 90 and abs(place[1]) <= 180:
                out.append((PurePosixPath(name.replace("\\", "/").lower()).with_suffix(""), place))
    return out


def with_places(folder: Path) -> dict[Path, tuple[float, float]]:
    """The photos that the table names, if no other photo could be meant."""
    named: dict[str, dict[Path, str]] = defaultdict(dict)
    for p in folder.rglob("*"):
        if p.suffix.lower() in PHOTOS:
            named[p.stem.lower()][p] = p.with_suffix("").as_posix().lower()
    found: dict[Path, set[tuple[float, float]]] = defaultdict(set)
    for name, place in places(folder / PLACES):
        meant = list(named[name.name])
        if len(meant) > 1:  # two folders have a photo with this name
            meant = [p for p, path in named[name.name].items() if path.endswith(f"/{name}")]
        if len(meant) == 1:
            found[meant[0]].add(place)
    return {p: said.pop() for p, said in found.items() if len(said) == 1}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path, help=f"DoxBench as it was downloaded: {PLACES} and the folders with the photos")
    ap.add_argument("--pick", type=int, required=True, help="how many photos")
    ap.add_argument("--only", metavar="FOLDER", help="draw from the folder with this name alone")
    ap.add_argument("-o", "--out", type=Path, required=True, help="the manifest, for make_splits")
    args = ap.parse_args(argv)
    if args.pick <= 0:
        ap.error("--pick must be positive")
    try:
        photos = with_places(args.folder)
    except FileNotFoundError:
        print(f"there is no {PLACES} in {args.folder}", file=sys.stderr)
        return 2
    except KeyError as exc:
        print(f"{PLACES} has no column {exc}, so the photos have no places", file=sys.stderr)
        return 2
    if args.only:
        photos = {p: place for p, place in photos.items() if p.parent.name.lower() == args.only.lower()}
    if len(photos) < args.pick:
        print(f"only {len(photos)} photos have a place in {PLACES}, and you want {args.pick}", file=sys.stderr)
        return 2

    ids = {"dox-" + re.sub(r"[^a-z0-9]+", "-", f"{p.parent.name}-{p.stem}".lower()).strip("-"): p for p in photos}
    if len(ids) != len(photos):
        print("ambiguous DoxBench photo IDs. No changes made", file=sys.stderr)
        return 2
    drawn = sorted(ids, key=lambda i: hashlib.sha256(f"{SEED}:{i}".encode()).digest())[: args.pick]
    rows = read_list(args.out)
    if any(rows[p].get("source") != "doxbench" for p in set(drawn) & rows.keys()):
        print("a drawn ID already belongs to another source. No changes made", file=sys.stderr)
        return 2
    for photo_id in drawn:
        path = ids[photo_id]
        lat, lon = photos[path]
        rows[photo_id] = {
            "photo_id": photo_id,
            "path": path.as_posix(),
            "lat": f"{lat:.6f}",
            "lon": f"{lon:.6f}",
            "source": "doxbench",
            "place_type": path.parent.name,
        }
    write_list(args.out, rows)
    kinds = Counter(ids[i].parent.name for i in drawn)
    print(f"{len(photos)} photos have a place. Drawn by lot: " + ", ".join(f"{n} {kind}" for kind, n in kinds.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
