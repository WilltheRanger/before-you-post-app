"""List the open map files of one Overture release, and the area each file covers, for ``byp/open_map.py``.

    python scripts/open_map_files.py                 # the newest release
    python scripts/open_map_files.py 2026-12-16.0

Overture keeps a release for about two months, then its files are gone and the map can't answer any more. So run this
again before that, and commit the file it writes. It reads the end of every file (about 900 MB in all) and takes a
minute or two. No key, no account.
"""

from __future__ import annotations

import math
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pyarrow as pa
import pyarrow.parquet as pq

BUCKET = "https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/"
OUT = Path(__file__).resolve().parent.parent / "byp" / "open_map_files.py"
TYPES = {
    "division": "divisions",
    "division_area": "divisions",
    "segment": "transportation",
    "place": "places",
    "address": "addresses",
    "land_use": "base",
    "infrastructure": "base",
    "water": "base",
    "land": "base",
    "building": "buildings",
}
SIDES = ("bbox.xmin", "bbox.ymin", "bbox.xmax", "bbox.ymax")


def get(client: httpx.Client, url: str, **kw) -> httpx.Response:
    for last in (False, False, True):
        try:
            return client.get(url, **kw).raise_for_status()
        except httpx.HTTPError:
            if last:
                raise
    raise AssertionError


def newest(client: httpx.Client) -> str:
    listed = get(client, BUCKET, params={"list-type": "2", "prefix": "release/", "delimiter": "/"}).text
    return max(re.findall(r"<Prefix>release/(\d{4}-\d\d-\d\d\.\d+)/</Prefix>", listed))


def covers(client: httpx.Client, key: str, size: int) -> tuple[str, int, int, float, float, float, float]:
    """Its name, its size, how long its end is, and the area it covers: west, south, east, north."""
    end = get(client, BUCKET + key, headers={"Range": f"bytes={size - 8}-{size - 1}"}).content
    assert end[4:] == b"PAR1", key
    footer = int.from_bytes(end[:4], "little")
    tail = get(client, BUCKET + key, headers={"Range": f"bytes={size - footer - 8}-{size - 1}"}).content
    meta = pq.read_metadata(pa.BufferReader(tail))
    first = meta.row_group(0)
    at = {first.column(i).path_in_schema: i for i in range(first.num_columns)}
    boxes = [[meta.row_group(g).column(at[s]).statistics for s in SIDES] for g in range(meta.num_row_groups)]
    down, up = (lambda v: math.floor(v * 1000) / 1000), (lambda v: math.ceil(v * 1000) / 1000)
    return (
        key.rsplit("/", 1)[1],
        size,
        footer,
        down(min(b[0].min for b in boxes)),
        down(min(b[1].min for b in boxes)),
        up(max(b[2].max for b in boxes)),
        up(max(b[3].max for b in boxes)),
    )


def main() -> None:
    with httpx.Client(timeout=60, limits=httpx.Limits(max_connections=16)) as client:
        release = sys.argv[1] if len(sys.argv) > 1 else newest(client)
        out = [
            '"""The files of one Overture release and the area each one covers. Written by scripts/open_map_files.py."""',
            "",
            f'RELEASE = "{release}"',
            f'BASE = "{BUCKET}release/{release}/"',
            "# kind: (folder, [(name, bytes, bytes of its end, west, south, east, north), ...])",
            "FILES: dict[str, tuple[str, list[tuple[str, int, int, float, float, float, float]]]] = {",
        ]
        for kind, theme in TYPES.items():
            folder = f"theme={theme}/type={kind}/"
            text = get(client, BUCKET, params={"list-type": "2", "prefix": f"release/{release}/{folder}"}).text
            found = re.findall(r"<Key>([^<]+\.parquet)</Key>.*?<Size>(\d+)</Size>", text, flags=re.S)
            keys = sorted((k, int(z)) for k, z in found)
            assert keys and "<IsTruncated>true" not in text, kind
            with ThreadPoolExecutor(12) as pool:
                rows = list(pool.map(lambda k: covers(client, *k), keys))
            out += [f'    "{kind}": (', f'        "{folder}",', "        ["]
            out += [f'            ("{name}", {", ".join(map(str, row))}),' for name, *row in rows]
            out += ["        ],", "    ),"]
            print(f"{kind}: {len(rows)} files, {sum(r[1] for r in rows) / 1e9:.1f} GB", flush=True)
        OUT.write_text("\n".join([*out, "}"]) + "\n", encoding="utf-8")
        print(f"wrote {OUT.name} for {release}")


if __name__ == "__main__":
    main()
