"""List our test photos, with the place that each file says it was taken.

The folders say who took a photo and what it shows. A letter is enough for <who>:
    data/photos/<who>/public/    a street, a shop, a park: anything that everybody may see
    data/photos/<who>/home/      outside a teammate's home, and the family said yes
    data/photos/<who>/plain/     nothing that gives the place away

The files have to be the phone's own, with the location saved in them. On an iPhone, AirDrop keeps it if "Location"
is on under Options at the top of the share sheet. Messengers take it out.

There is one line for each photo: photo_id, path, lat, lon, source (ours), photographer, place_type and condition,
which stays empty. Run it again when there are more photos: a line that is already there stays, and so does a place
that somebody typed in. It never shows a place, only which photos need a look.

Usage:
    python -m eval.make_manifest data/photos -o data/manifest.csv
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

from PIL import ExifTags, Image

from byp.images import ALLOWED_FORMATS, read_exif_gps

from .make_splits import OURS

KINDS = ("public", "home", "plain")
FIELDS = ["photo_id", "path", "lat", "lon", "source", "photographer", "place_type", "condition"]
APPLE = {".heic", ".heif"}
PHOTOS = {".jpg", ".jpeg", ".png", ".webp"} | APPLE
UNSURE_M = 200  # the phone says how far off it may be; more than this blurs what counts as a hit


def about(data: bytes) -> tuple[tuple[float, float] | None, float, str]:
    """Where a photo was taken, how far off that may be in metres, and when it was taken."""
    place = read_exif_gps(data)
    if place is None:
        return None, 0.0, ""
    with Image.open(io.BytesIO(data)) as img:
        exif = img.getexif()
    off = exif.get_ifd(ExifTags.IFD.GPSInfo).get(ExifTags.GPS.GPSHPositioningError, 0)
    off = Fraction(off) if isinstance(off, str) else off  # some phones write "19929/1847", as text
    return place, float(off), str(exif.get_ifd(ExifTags.IFD.Exif).get(ExifTags.Base.DateTimeOriginal, ""))


def read_list(file: Path) -> dict[str, dict]:
    """The photos that are listed already, by photo_id."""
    if not file.exists():
        return {}
    with file.open(newline="") as f:
        return {r["photo_id"]: r for r in csv.DictReader(f)}


def write_list(file: Path, rows: dict[str, dict]) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys([*FIELDS, *(k for r in rows.values() for k in r)]))
    with file.open("w", newline="") as f:
        w = csv.DictWriter(f, fields, restval="")
        w.writeheader()
        w.writerows(rows.values())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photos", help="the folder with a folder for each photographer")
    ap.add_argument("-o", "--out", required=True, help="the manifest, for make_splits")
    args = ap.parse_args(argv)

    files = sorted(p for p in Path(args.photos).glob("*/*/*") if p.suffix.lower() in PHOTOS)
    lost = [p for p in Path(args.photos).rglob("*") if p.suffix.lower() in PHOTOS and p not in files]
    lost += [p for p in files if p.parent.name.lower() not in KINDS]
    if lost:
        print(f"{len(lost)} photos aren't in a folder like <who>/public, <who>/home or <who>/plain, such as {lost[0]}", file=sys.stderr)
        return 2
    if not files:
        print(f"no photos in {args.photos}", file=sys.stderr)
        return 2
    if "HEIF" not in ALLOWED_FORMATS and any(p.suffix.lower() in APPLE for p in files):
        print('to read iPhone photos (HEIC): pip install -e ".[heic]"', file=sys.stderr)
        return 2

    out = Path(args.out)
    rows = read_list(out)
    look, taken, mine = [], {}, []
    for file in files:
        who = file.parent.parent.name
        name = photo_id = re.sub(r"[^a-z0-9]+", "-", f"{who}-{file.stem}".lower()).strip("-")
        n = 1
        # Another photo with this name, unless its file is gone: then this is the one, in another folder now.
        while photo_id in rows and (rows[photo_id].get("source") == "doxbench" or
                                    (Path(rows[photo_id]["path"]) != file and Path(rows[photo_id]["path"]).exists())):
            n += 1
            photo_id = f"{name}-{n}"
        row = rows.setdefault(photo_id, dict.fromkeys(FIELDS, ""))
        row |= {"photo_id": photo_id, "path": file.as_posix(), "source": OURS, "photographer": who}
        row["place_type"] = file.parent.name.lower()
        mine.append(row)

        place, off, when = about(file.read_bytes())
        said = [f"{v:.6f}" for v in place or ()]
        if said and not row["lat"]:
            row["lat"], row["lon"] = said
        if not row["lat"]:
            look.append(f"{photo_id}: no place in the file. Get it again with its location, or type lat and lon into {out}")
        elif off > UNSURE_M and row["lat"] == said[0]:  # and nobody has typed in a better one
            look.append(f"{photo_id}: the phone may have been off by {off:,.0f} m")
        if place and when and (twin := taken.setdefault((place, when), photo_id)) != photo_id:
            look.append(f"{photo_id}: looks like {twin} once more")
    look += [f"{r['photo_id']}: listed, but its file is gone" for r in rows.values() if not Path(r["path"]).exists()]

    write_list(out, rows)
    for who in dict.fromkeys(r["photographer"] for r in mine):
        kinds = Counter(r["place_type"] for r in mine if r["photographer"] == who)
        print(f"{who}: " + ", ".join(f"{kinds[k]} {k}" for k in KINDS))
    with_place = sum(bool(r["lat"]) for r in mine)
    print(f"{len(mine)} photos, {with_place} of them with a place")
    if look:
        print("\nPlease look at these:", *look, sep="\n  ")
    return 0 if with_place == len(mine) else 1


if __name__ == "__main__":
    raise SystemExit(main())
