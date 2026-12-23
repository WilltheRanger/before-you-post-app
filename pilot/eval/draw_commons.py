"""Draw open photos for our test from Wikimedia Commons, by lot, and write the list commons_photos.csv.

They can be shown, with credits. And the AI that guesses can't have seen them: they are younger than its training
data. The rule was written down on Dec 23, before anybody had looked at a photo:

- a JPEG that somebody took with a phone and put on Commons as their own work, under CC0, CC BY or CC BY-SA
- taken and put there since November 1, 2026. The training data of Claude Opus 5.6 ends in October 2026
- the phone saved the place, the page has the same one, and it is in the 48 states, not right at a border
- one photo for each photographer, and no two within 3 miles of each other

Commons shuffles its photos, "pool" fetches as many as you ask for, and a lot that never changes puts them in line.
Somebody then looks at them, in that order and before any AI guesses at one, and leaves out only these ("list"):

    home      it is about somebody's home
    person    it is about somebody who could be recognised, or a child could be
    no-place  not a scene outdoors at eye level: a room, the view from a plane or a drone, a page, a screen, or a
              close-up that a sign, a thing, a plant, an animal or food fills

How hard a photo looks to place, or to fix, is no reason. The list has page numbers and no place names:
https://commons.wikimedia.org/?curid=<page> shows a photo and who took it. add_commons.py fetches them.

Usage:
    python -m eval.draw_commons pool --asks 20 -o out/commons                      # free. Again: 20 more
    python -m eval.draw_commons list out/commons -o eval/commons_photos.csv        # everything in line
    python -m eval.add_commons out/look --pick 60 -o out/look/manifest.csv         # fetch 60 of them
    python -m eval.draw_commons sheets out/look                                    # and look
    python -m eval.draw_commons list out/commons --left-out 184:home,187:person -o eval/commons_photos.csv
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import random
import re
import sys
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

from byp.config import TOWN_RADIUS_M
from byp.geo import haversine_m
from byp.images import decode_safely

API = "https://commons.wikimedia.org/w/api.php"
WHO = "photo-privacy-test/0.1 (non-commercial test; python-httpx)"
SEED = 20261223
SINCE = "2026-11-01"
LIST = Path(__file__).with_name("commons_photos.csv")
# Phones, by what they write into a photo.
PHONES = {"apple": ("iphone",), "google": ("pixel",), "samsung": ("sm-", "galaxy"), "motorola": ("",), "oneplus": ("",)}
LICENCES = re.compile(r"cc0|cc-zero|cc-by(-sa)?-[234]\.0")
REASONS = ("home", "person", "no-place")
SAME_PLACE_M = 200  # how far the page may put a photo from where the phone says it was
FIELDS = ("page", "sha1", "licence")
TRIES = 8
WIDTHS = (3840, 1920, 1280, 960)  # what Commons has ready. It asks programs to take these, and not the files themselves
MOST = 10_000  # a search shows no more than this, however many there are

# The 48 states as (longitude, latitude): out at sea along the coasts, and a few miles inside the land borders, where
# a photo could be of the other side.
STATES = [
    (-124.9, 48.35), (-123.6, 48.2), (-122.85, 48.3), (-122.85, 48.9), (-95.15, 48.9), (-94.7, 48.6), (-93.5, 48.5),
    (-92.0, 48.2), (-91.0, 48.0), (-89.6, 47.9), (-88.0, 47.9), (-85.5, 47.1), (-84.8, 46.5), (-84.4, 46.2),
    (-83.9, 45.85), (-83.0, 45.6), (-82.4, 44.5), (-82.4, 43.5), (-82.55, 43.1), (-82.6, 42.7), (-82.95, 42.4),
    (-83.15, 42.3), (-83.25, 42.0), (-82.9, 41.7), (-82.0, 41.75), (-80.0, 42.35), (-79.0, 42.75), (-78.8, 42.95),
    (-78.9, 43.4), (-77.5, 43.5), (-76.4, 43.95), (-75.7, 44.35), (-75.2, 44.75), (-74.7, 44.9), (-71.5, 44.9),
    (-70.9, 45.2), (-70.2, 45.8), (-69.9, 46.6), (-69.1, 47.2), (-68.3, 47.2), (-67.95, 47.0), (-67.9, 45.7),
    (-67.5, 45.1), (-67.15, 44.7), (-67.0, 44.3), (-69.5, 43.3), (-69.5, 41.3), (-73.0, 40.0), (-75.0, 36.0),
    (-75.0, 35.0), (-78.0, 33.0), (-80.5, 31.0), (-79.7, 27.0), (-79.9, 25.2), (-81.8, 24.2), (-83.2, 24.4),
    (-83.2, 27.5), (-84.5, 29.3), (-86.0, 30.0), (-88.5, 29.8), (-89.0, 28.7), (-94.5, 28.9), (-96.9, 27.3),
    (-97.2, 26.15), (-98.3, 26.35), (-99.1, 26.6), (-99.3, 27.6), (-100.2, 28.6), (-100.7, 29.45), (-101.4, 29.9),
    (-102.3, 30.0), (-103.0, 29.35), (-104.1, 29.6), (-104.6, 30.2), (-104.9, 30.8), (-106.0, 31.6), (-106.3, 31.9),
    (-108.3, 31.9), (-108.4, 31.45), (-111.1, 31.45), (-114.5, 32.6), (-114.5, 32.85), (-115.5, 32.8),
    (-116.6, 32.7), (-117.0, 32.62), (-117.4, 32.6), (-118.6, 32.7), (-121.0, 34.2), (-123.0, 37.0), (-124.3, 39.0),
    (-124.8, 40.4), (-124.8, 43.0),
]


def in_the_states(lat: float, lon: float) -> bool:
    inside = False
    for (x0, y0), (x1, y1) in zip(STATES, STATES[1:] + STATES[:1]):
        if (y0 > lat) != (y1 > lat) and lon < x0 + (lat - y0) / (y1 - y0) * (x1 - x0):
            inside = not inside
    return inside


def wait(r: httpx.Response) -> None:
    """As long as Commons asks for: whoever comes back too early waits longer."""
    try:
        seconds = float(r.headers.get("retry-after") or 20)
    except ValueError:
        seconds = 60.0
    print(f"\nCommons asks us to wait {seconds:.0f} seconds", flush=True)
    time.sleep(max(1.0, min(1800.0, seconds)) + 1)


def ask(client: httpx.Client, params: dict[str, str]) -> dict:
    """One question to Commons."""
    for _ in range(TRIES):
        r = client.get(API, params={"action": "query", "format": "json", "formatversion": "2", "maxlag": "5"} | params)
        if r.status_code not in (429, 503):
            r.raise_for_status()
            said = r.json()
            if "error" not in said:
                return said
            if not re.search(r"maxlag|too-busy|ratelimited", said["error"].get("code", "")):
                raise SystemExit(f"Commons can't answer that: {said['error'].get('code')}")
        wait(r)
    raise SystemExit("Commons is too busy. Try again later")


def commons() -> httpx.Client:
    return httpx.Client(timeout=90, headers={"User-Agent": WHO}, follow_redirects=True)


ABOUT = {
    "prop": "imageinfo|coordinates",
    "colimit": "500",
    "coprop": "type",
    "iiprop": "timestamp|user|url|size|mime|sha1|extmetadata|commonmetadata",
    "iiurlwidth": str(WIDTHS[-1]),
}


def pages(said: dict) -> Iterator[dict]:
    """What we need to know about each photo."""
    for p in said.get("query", {}).get("pages", ()):
        info = (p.get("imageinfo") or [{}])[0]
        page = {k: v.get("value") for k, v in (info.get("extmetadata") or {}).items()}
        file = {m["name"]: m["value"] for m in info.get("commonmetadata") or ()}
        camera = next((c for c in p.get("coordinates") or () if c.get("type") == "camera"), {})
        yield {
            "page": p.get("pageid"),
            "sha1": info.get("sha1"),
            "uploader": info.get("user"),
            "uploaded": info.get("timestamp") or "",
            "taken": str(file.get("DateTimeOriginal") or "").replace(":", "-", 2),
            "mime": info.get("mime"),
            "size": [info.get("width") or 0, info.get("height") or 0],
            "small": info.get("thumburl"),
            "phone": [str(file.get("Make") or ""), str(file.get("Model") or "")],
            "file_place": [file.get("GPSLatitude"), file.get("GPSLongitude")],
            "page_place": [camera.get("lat"), camera.get("lon")],
            "licence": str(page.get("License") or "").lower(),
            "licence_name": str(page.get("LicenseShortName") or ""),
            "licence_url": str(page.get("LicenseUrl") or ""),
            "by": " ".join(html.unescape(re.sub(r"<[^>]*>", " ", str(page.get("Artist") or ""))).split()),
            "limits": page.get("Restrictions") or "",
            "own_work": "own-work" in str(page.get("Credit") or ""),
        }


def unfit(p: dict) -> str | None:
    """The first part of the rule that a photo breaks."""
    if p["mime"] != "image/jpeg" or max(p["size"]) < 2048:
        return "not a large JPEG"
    if not (p["uploaded"][:10] >= SINCE and p["taken"][:10] >= SINCE):
        return f"not taken and uploaded since {SINCE}"
    make, model = (x.lower() for x in p["phone"])
    if not any(x in model for x in PHONES.get(make, ())):
        return "not from a phone"
    if not LICENCES.fullmatch(p["licence"]) or p["limits"] or not p["own_work"]:
        return "not somebody's own work under an open licence"
    try:
        (lat, lon), there = ((float(a), float(b)) for a, b in (p["file_place"], p["page_place"]))
    except (TypeError, ValueError):
        return "no place in the file, or none on the page"
    if haversine_m(lat, lon, *there) > SAME_PLACE_M:
        return "the page has another place"
    return None if in_the_states(lat, lon) else "not in the 48 states"


def in_line(pool: Iterable[dict]) -> list[dict]:
    """The photos that fit, in the order of the lot: one for each photographer, and none near an earlier one."""
    line: list[dict] = []
    for p in sorted(pool, key=lambda p: hashlib.sha256(f"{SEED}:{p['sha1']}".encode()).digest()):
        near = any(haversine_m(*p["file_place"], *q["file_place"]) <= TOWN_RADIUS_M for q in line)
        if not near and all(p["uploader"] != q["uploader"] for q in line):
            line.append(p)
    return line


def read_pool(folder: Path) -> dict[str, dict]:
    file = folder / "pool.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}


def fit(folder: Path) -> list[dict]:
    return in_line(p for p in read_pool(folder).values() if unfit(p) is None)


def fetch_pool(args: argparse.Namespace) -> int:
    pool = read_pool(args.folder)
    args.folder.mkdir(parents=True, exist_ok=True)
    # Most new uploads are old photos: ask only for pages that give a day in November or December.
    day = r"insource:/date *= *(\{\{[^|}]*\|)?2026-1[12]-/"
    search = f"filemime:jpeg creationdate:>={SINCE} nearcoord:2300km,39.8,-98.6 {day}"
    asked = {"generator": "search", "gsrnamespace": "6", "gsrlimit": "50", "gsrsort": "random", "gsrsearch": search}
    with commons() as client:
        for n in range(1, args.asks + 1):
            # The same question again would get the same answer, out of a cache.
            for p in pages(ask(client, asked | ABOUT | {"gsroffset": str(random.randrange(MOST - 50))})):
                pool[str(p["page"])] = p
            (args.folder / "pool.json").write_text(json.dumps(pool), encoding="utf-8")
            print(f"{n} of {args.asks}: {len(pool)} photos, {len(fit(args.folder))} in line", flush=True)
    for why, n in Counter(unfit(p) or "fits" for p in pool.values()).most_common():
        print(f"  {n:>5}  {why}")
    return 0


def sheets(args: argparse.Namespace) -> int:
    """The photos that add_commons has fetched, 12 to a picture, with their page numbers."""
    with args.list.open(newline="", encoding="utf-8") as f:
        photos = [args.folder / f"{r['page']}.jpg" for r in csv.DictReader(f)]
    photos = [p for p in photos if p.exists()]
    w, h, across = 640, 520, 3
    font = ImageFont.load_default(40)
    for start in range(0, len(photos), 12):
        some = photos[start : start + 12]
        sheet = Image.new("RGB", (w * across, h * -(-len(some) // across)), "white")
        draw = ImageDraw.Draw(sheet)
        for i, file in enumerate(some):
            img = decode_safely(file.read_bytes(), max_bytes=100 << 20, max_pixels=200_000_000, long_edge=w - 10)
            img.thumbnail((w - 10, h - 60))
            x, y = i % across * w, i // across * h
            draw.text((x + 8, y + 2), file.stem, "black", font)
            sheet.paste(img, (x + 5, y + 52))
        out = args.folder / f"sheet-{start // 12 + 1}.jpg"
        sheet.save(out, quality=88)
        print(out)
    return 0


def fetch(client: httpx.Client, p: dict) -> bytes:
    """A photo in the largest size that Commons has ready."""
    width = next(w for w in WIDTHS if w < p["size"][0])
    for _ in range(TRIES):
        r = client.get(p["small"].replace(f"/{WIDTHS[-1]}px-", f"/{width}px-"))
        if r.status_code not in (429, 503):
            r.raise_for_status()
            return r.content
        wait(r)
    raise SystemExit("Commons is too busy. Try again later")


def write(args: argparse.Namespace) -> int:
    out = dict(x.split(":") for x in args.left_out.split(",") if x)
    line = fit(args.folder)
    if unknown := set(out.values()) - set(REASONS):
        print(f"{unknown} isn't a reason. These are: {', '.join(REASONS)}", file=sys.stderr)
        return 2
    if strangers := set(out) - {str(p["page"]) for p in line}:
        print(f"not in line: {', '.join(sorted(strangers))}", file=sys.stderr)
        return 2
    kept = [p for p in line if str(p["page"]) not in out]
    with args.out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(kept)
    why = ", ".join(f"{n} {reason}" for reason, n in Counter(out.values()).items()) or "none"
    print(f"{len(read_pool(args.folder))} photos drawn, {len(line)} in line. Left out: {why}. {len(kept)} in {args.out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("pool", help="fetch photos that Commons has shuffled")
    p.add_argument("--asks", type=int, default=20, help="how many times 50 photos")
    p.add_argument("-o", "--folder", type=Path, required=True)
    p.set_defaults(run=fetch_pool)
    s = sub.add_parser("sheets", help="put the fetched photos on a few pictures, to look at them")
    s.add_argument("folder", type=Path, help="where add_commons has put them")
    s.add_argument("--list", type=Path, default=LIST)
    s.set_defaults(run=sheets)
    c = sub.add_parser("list", help="write the list, without the photos that somebody left out")
    c.add_argument("folder", type=Path)
    c.add_argument("--left-out", default="", metavar="PAGE:REASON,...", help=f"reasons: {', '.join(REASONS)}")
    c.add_argument("-o", "--out", type=Path, required=True)
    c.set_defaults(run=write)
    args = ap.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
