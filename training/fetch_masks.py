"""Download only SAM 3 silhouettes, never photographs or evaluation rows."""

from __future__ import annotations

from pathlib import Path

import duckdb

REVISION = "d7ee943821bc1150591ba70abb66baf219ab01f0"
ROOT = Path(__file__).resolve().parents[1] / "data/sam3-train"
SOURCE = "https://huggingface.co/datasets/TNauen/Sam3-ImageNet-Segmentations/resolve"
# The pinned train split is sorted by WordNet class. DuckDB reads just the relevant row groups.
SHARDS = {2: ("n02747177",), 3: ("n03710193", "n03891332"), 4: ("n06794110", "n06874185")}


def fetch() -> None:
    with duckdb.connect(config={"threads": 2, "memory_limit": "400MB"}) as db:
        db.execute("INSTALL httpfs; LOAD httpfs; SET http_timeout=90")
        for shard, classes in SHARDS.items():
            url = f"{SOURCE}/{REVISION}/data/train-{shard:05d}-of-00005.parquet"
            for code in classes:
                rows = db.execute(
                    "SELECT mask.bytes FROM read_parquet(?) WHERE wnid=? LIMIT 650", [url, code]
                ).fetchall()
                if len(rows) != 650:
                    raise ValueError("Missing SAM 3 training masks")
                folder = ROOT / code
                folder.mkdir(parents=True, exist_ok=True)
                for i, (png,) in enumerate(rows):
                    (folder / f"{i:04d}.png").write_bytes(png)


if __name__ == "__main__":
    fetch()
