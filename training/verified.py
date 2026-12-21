"""Independent, class-specific checks using human labels from the Open Images train split."""

from __future__ import annotations

import argparse
import re
from hashlib import sha256
from pathlib import Path

import numpy as np
from fetch_streets import DATA, PEOPLE
from weak import rgb_only

ROOT = DATA.parent / "open-images-verified"
LABELS = (
    "https://storage.googleapis.com/openimages/v7/oidv7-train-annotations-human-imagelabels.csv",
    2735816020,
    "0237e1e4080291b959ceb99484a8f2d723aeeb7d15b2adf60337f2c027174116",
)
INDEX = (
    "https://storage.googleapis.com/openimages/2018_04/train/train-images-boxable-with-rotation.csv",
    638407721,
    "05f3d68dbbb03728d1a37e51479f4f35c062b871e1a6cae8c4cefbe0e0c80ed0",
)
# Group the human vocabulary into the phone classes. A positive needs any
# associated label. An absence requires ALL associated labels to be negative.
GROUPS = (
    (b"/m/0bjyj5", b"/m/068kkx"),  # Waste container, recycling bin
    (b"/m/03b6pr", b"/m/04w67_"),  # Mailbox, post box
    (b"/m/015qbp",),  # Parking meter
    (b"/m/01mqdt", b"/m/02pv19", b"/m/04jph85"),  # Traffic, stop and street sign
    (b"/m/015qff",),  # Traffic light
)
BITS = {key: 1 << i for i, key in enumerate(k for group in GROUPS for k in group)}
REQUIRED = [sum(BITS[k] for k in group) for group in GROUPS]
EXCLUDE = {k.encode() for k in PEOPLE}


def candidates(rows):
    """Stream a sorted CSV. Never infer absence from an unannotated class."""
    if next(rows, b"").strip() != b"ImageID,Source,LabelName,Confidence":
        raise ValueError("Unexpected label schema")
    current = None
    pos = neg = 0
    blocked = False
    for row in rows:
        if not row:
            continue
        uid, source, key, value = row.rstrip().split(b",")
        if uid != current:
            if current is not None:
                if uid <= current:
                    raise ValueError("Expected sorted human labels")
                if not blocked and (pos or neg) and not pos & neg:
                    yield current, (pos, neg)
            current = uid
            pos = neg = 0
            blocked = False
        if key in EXCLUDE and value in (b"1", b"1.0"):
            blocked = True
        if blocked or key not in BITS or source not in (b"verification", b"crowdsource-verification"):
            continue
        if value in (b"1", b"1.0"):
            pos |= BITS[key]
        elif value in (b"0", b"0.0"):
            neg |= BITS[key]
        else:
            raise ValueError("Unexpected human label")
    if current is not None and not blocked and (pos or neg) and not pos & neg:
        yield current, (pos, neg)


def eligible(metadata, known):
    if not next(metadata, b"").startswith(b"ImageID,Subset,OriginalURL,OriginalLandingURL,License,"):
        raise ValueError("Unexpected training index schema")
    for row in metadata:
        # Only the first five fields matter. Discard URLs and attribution
        # fields immediately. Images come from the fixed public train mirror.
        if row[16:23] != b",train," or row[:16] not in known:
            continue
        uid, _, _, _, license, _ = row.split(b",", 5)
        if not re.fullmatch(rb"https?://creativecommons\.org/licenses/by/2\.0/?", license):
            continue
        if not re.fullmatch(rb"[a-f0-9]{16}", uid):
            raise ValueError("Invalid training identifier")
        yield uid


def selection(rows, metadata, reserved):
    known = {uid: (a, b) for uid, (a, b) in candidates(rows) if uid.decode("ascii") not in reserved}
    positive = [[] for _ in GROUPS]
    result = {}
    for uid in eligible(metadata, known):
        pos, neg = known[uid]
        key = uid.decode("ascii")
        if pos:
            for k, needed in enumerate(REQUIRED):
                if pos & needed:
                    positive[k].append(key)
        else:
            classes = sum(1 << k for k, needed in enumerate(REQUIRED) if neg & needed == needed)
            if classes:
                bucket = sha256(b"verification/" + uid).digest()[-1] % 2
                result[key] = (("dev", "audit")[bucket], "absent", classes)

    # Limit the presence check to 100 photos per class, rarest first so
    # that a multi-label image is used in just one partition and one class.
    for k in sorted(range(5), key=lambda j: len(positive[j])):
        choices = [i for i in positive[k] if i not in result]
        order = sorted(choices, key=lambda i: sha256(f"verified-present{k + 1}/{i}".encode()).digest())
        for j, key in enumerate(order[:100]):
            result[key] = (("dev", "audit")[j % 2], "present", 1 << k)
    return result


def paths(split):
    if split not in ("dev", "audit") or ROOT.is_symlink() or (ROOT / split).is_symlink():
        raise ValueError("Expected a public verification group")
    files = sorted((ROOT / split).glob("*/*/*.npz"))
    if not files:
        raise ValueError("Run fetch_boxes.py --verified first")
    return files


def measure(labels, masks):
    counts = {name: np.zeros((5, 2), dtype=int) for name in ("absent", "present")}
    for (status, classes), mask in zip(labels, masks, strict=True):
        if status not in counts or not 0 < classes < 32:
            raise ValueError("Invalid class check")
        for k in range(5):
            if classes & (1 << k):
                counts[status][k] += [int((mask == k + 1).any()), 1]
    return {name: list(map(tuple, table.tolist())) for name, table in counts.items()}


if __name__ == "__main__":
    from evaluate import phone

    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=("dev", "audit"), required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--wasm", action="store_true")
    args = parser.parse_args()
    files = paths(args.split)
    _, predicted = phone(args.model, (rgb_only(p) for p in files), wasm=args.wasm)
    results = measure(((p.parent.parent.name, int(p.parent.name)) for p in files), predicted)
    print("Photos", len(files))
    for name, scores in results.items():
        print(name, scores, "total", tuple(np.sum(scores, axis=0).tolist()))
