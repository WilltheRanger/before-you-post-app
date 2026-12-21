"""Index a complete public Places extract. Supply its published W S E N bounds."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from byp.business import index_places

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("geojsonseq", type=Path)
    p.add_argument("--bounds", type=float, nargs=4, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    with args.geojsonseq.open(encoding="utf-8") as f:
        index_places(
            (json.loads(line.lstrip("\x1e")) for line in f if line.strip()), args.output, tuple(args.bounds)
        )
