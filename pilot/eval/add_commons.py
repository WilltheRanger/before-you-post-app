"""Add open photos from Wikimedia Commons to our list, for Thursday's test.

commons_photos.csv says which ones, in the order they were drawn, and draw_commons.py says how. A bigger --pick only
adds to them. This fetches the photos that aren't here yet, 3,840 pixels wide or 1,920 if they are narrower: Commons
asks programs not to take the files themselves, and an AI gets to see less than that anyway. The place is the one that
the phone wrote into the file. A photo that is gone from Commons, or is another file now, is left out, and the next one
takes its turn. make_splits puts all of them into the sealed test set. This never shows a place.

People may see these photos, with credits: who took it, the licence, and that we changed it. credits.csv in the photo
folder has them for spot_the_edit.py.

Usage:
    python -m eval.add_commons data/commons --pick 40 -o data/manifest.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

from .draw_commons import ABOUT, LIST, ask, commons, fetch, pages
from .make_manifest import read_list, write_list
from .make_splits import OPEN

AT_ONCE = 25
PAUSE_S = 6.0  # Commons answers ten times a minute if it doesn't know who is asking
CREDIT = ("photo_id", "by", "page", "licence", "licence_url")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path, help="where the photos go")
    ap.add_argument("--pick", type=int, required=True, help="how many photos")
    ap.add_argument("--list", type=Path, default=LIST, help=argparse.SUPPRESS)
    ap.add_argument("-o", "--out", type=Path, required=True, help="the manifest, for make_splits")
    args = ap.parse_args(argv)
    if args.pick <= 0:
        ap.error("--pick must be positive")

    with args.list.open(newline="", encoding="utf-8") as f:
        drawn = list(csv.DictReader(f))
    args.folder.mkdir(parents=True, exist_ok=True)
    rows, credits = read_list(args.out), []
    gone = 0
    with commons() as client:
        while drawn and len(credits) < args.pick:
            some, drawn = drawn[:AT_ONCE], drawn[AT_ONCE:]
            said = pages(ask(client, ABOUT | {"pageids": "|".join(r["page"] for r in some)}))
            known = {str(p["page"]): p for p in said}
            for row in some:
                if len(credits) == args.pick:
                    break
                p = known.get(row["page"]) or {}
                if (p.get("sha1"), p.get("licence")) != (row["sha1"], row["licence"]):
                    gone += 1
                    continue
                file = args.folder / f"{row['page']}.jpg"
                if not file.exists():
                    file.write_bytes(fetch(client, p))
                    time.sleep(PAUSE_S)
                lat, lon = (float(x) for x in p["file_place"])
                photo_id = f"com-{row['page']}"
                rows[photo_id] = {
                    "photo_id": photo_id,
                    "path": str(file),
                    "lat": f"{lat:.6f}",
                    "lon": f"{lon:.6f}",
                    "source": OPEN,
                    "place_type": "public",
                }
                page = f"https://commons.wikimedia.org/?curid={row['page']}"
                credits.append(dict(zip(CREDIT, (photo_id, p["by"], page, p["licence_name"], p["licence_url"]))))
                print(f"\r{len(credits)} of {args.pick}", end="", flush=True)
    print()
    write_list(args.out, rows)
    with (args.folder / "credits.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, CREDIT, lineterminator="\n")
        w.writeheader()
        w.writerows(credits)
    print(f"{len(credits)} open photos, each with its place" + (f". {gone} were gone or changed" if gone else ""))
    if len(credits) < args.pick:
        print(f"the list has no more, and you want {args.pick}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
