"""Download a fill model and check it's the exact file we tested.

    python scripts/fetch_models.py migan    # 28 MB, MIT: quick
    python scripts/fetch_models.py lama     # 208 MB, Apache-2.0: slower, looks better on patterns
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import httpx

HF = "https://huggingface.co"
MODELS = {
    "migan": (
        f"{HF}/andraniksargsyan/migan/resolve/406830d0fa60666da0071c342ad2fbc8f30c5c64/migan_pipeline_v2.onnx",
        "6f1f3530a1a2324b19752018ce756088b07973cda8d7d890034ace5c8a48c40b",
    ),
    "lama": (
        f"{HF}/Carve/LaMa-ONNX/resolve/c3c0c9e468934d62e79c329e35d82dd09ff8c444/lama_fp32.onnx",
        "1faef5301d78db7dda502fe59966957ec4b79dd64e16f03ed96913c7a4eb68d6",
    ),
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", choices=MODELS)
    ap.add_argument("--dir", default="models")
    args = ap.parse_args()
    url, sha256 = MODELS[args.model]
    dest = Path(args.dir) / url.rsplit("/", 1)[1]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        part = dest.with_suffix(".part")
        digest = hashlib.sha256()
        with httpx.stream("GET", url, follow_redirects=True, timeout=60) as r, part.open("wb") as f:
            r.raise_for_status()
            for chunk in r.iter_bytes():
                f.write(chunk)
                digest.update(chunk)
        if digest.hexdigest() != sha256:
            part.unlink()
            raise SystemExit("download doesn't match the expected checksum; nothing was saved")
        part.rename(dest)
    print(f"BYP_FILLER={args.model}\nBYP_FILL_MODEL={dest.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
