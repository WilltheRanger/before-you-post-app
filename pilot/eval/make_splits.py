"""Assign photos to train / calibration / tune / test splits.

- Photos are grouped by photographer, so one person's photos never land in
  two splits ("Where or Who?" found mixing them inflates accuracy).
- Locked sources (DoxBench, VLM-GeoPrivacyBench, Im2GPS3k, YFCC4k, the pilot)
  always go to test and are never used for training or distillation.
- The test split's sorted ids are hashed; publish the hash before the build
  and open the test set only for the lock run.

Manifest CSV columns (extra columns are kept):
    photo_id, path, lat, lon, source, photographer, place_type, condition

Usage:
    python -m eval.make_splits manifest.csv -o splits.csv [--seed 20261220]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys

LOCKED_SOURCES = {"doxbench", "vlm-geoprivacybench", "im2gps3k", "yfcc4k", "pilot"}
# Shares for unlocked photographer groups.
DEFAULT_SHARES = (("train", 0.5), ("calib", 0.2), ("tune", 0.15), ("test", 0.15))


def _bucket(key: str, seed: int) -> float:
    h = hashlib.sha256(f"{seed}:{key}".encode()).digest()
    return int.from_bytes(h[:8], "big") / 2**64


def assign(rows: list[dict], seed: int, shares=DEFAULT_SHARES) -> list[dict]:
    out = []
    for row in rows:
        source = (row.get("source") or "").strip().lower()
        if source in LOCKED_SOURCES:
            split = "test"
        else:
            group = (row.get("photographer") or "").strip() or f"solo:{row['photo_id']}"
            u, acc, split = _bucket(group, seed), 0.0, shares[-1][0]
            for name, share in shares:
                acc += share
                if u < acc:
                    split = name
                    break
        out.append({**row, "split": split})
    return out


def sealed_hash(rows: list[dict]) -> str:
    ids = sorted(r["photo_id"] for r in rows if r["split"] == "test")
    return hashlib.sha256("\n".join(ids).encode()).hexdigest()


def in_both(rows: list[dict]) -> set[str]:
    """Photographers with locked photos (always test) and others outside test: the one way a person can
    still end up on both sides."""
    where: dict[str, set[bool]] = {}
    for r in rows:
        if (r.get("photographer") or "").strip():
            where.setdefault(r["photographer"].strip(), set()).add(r["split"] == "test")
    return {who for who, sides in where.items() if len(sides) == 2}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("manifest")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--seed", type=int, default=20261220)
    args = ap.parse_args(argv)

    with open(args.manifest, newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        print("empty manifest", file=sys.stderr)
        return 1
    rows = assign(rows, args.seed)
    fields = list(rows[0].keys())
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["split"]] = counts.get(r["split"], 0) + 1
    print("split counts:", dict(sorted(counts.items())))
    if both := in_both(rows):
        print(
            f"note: {len(both)} photographers have locked test photos and others outside test. "
            "Leave those others out of training, or say so in the write-up.",
            file=sys.stderr,
        )
    print("sealed test-set hash (publish this before the build):", sealed_hash(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
