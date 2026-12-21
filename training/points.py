"""Check overlap on annotated pixels of independent Open Images train photos."""

from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np
from fetch_streets import DATA
from verified import EXCLUDE, GROUPS, eligible
from weak import rgb_only

ROOT = DATA.parent / "open-images-clicks"
LABELS = (
    "https://storage.googleapis.com/openimages/v7/oidv7-train-annotations-point-labels.csv",
    3526778704,
    "b63e9a946344abcc0abdb918fd93f4c8d73ed6984c58f6791058194dd4b2d78f",
)
KINDS = {key: k for k, group in enumerate(GROUPS, 1) for key in group}
HEADER = b"ImageId,X,Y,Label,EstimatedYesNo,Source,YesVotes,NoVotes,UnsureVotes,TextLabel"


def candidates(rows):
    """Keep verified foreground clicks. Discard free-form labels and out-of-frame clicks."""
    if next(rows, b"").strip() != HEADER:
        raise ValueError("Unexpected point schema")
    previous = None
    marks = []
    blocked = False
    for row in rows:
        if not row:
            continue
        uid, x, y, label, status, source, yes, _, _, _ = row.split(b",", 9)
        if uid != previous:
            if previous is not None and previous >= uid:
                raise ValueError("Expected sorted points")
            if marks and not blocked:
                yield previous, marks
            previous, blocked, marks = uid, False, []
        if blocked or status != b"yes":
            continue
        if label in EXCLUDE:
            blocked = True
        if label not in KINDS or (source != b"ff" and int(yes) < 2):
            continue
        u, v = float(x), float(y)
        if 0 <= u <= 1 and 0 <= v <= 1:
            marks.append((KINDS[label], min(int(64 * u), 63), min(int(64 * v), 63)))
    if marks and not blocked:
        yield previous, marks


def selection(rows, metadata, reserved):
    known = {uid: m for uid, m in candidates(rows) if uid.decode("ascii") not in reserved}
    available = {i.decode("ascii"): known[i] for i in eligible(metadata, known)}
    result = {}
    for k in (2, 3, 1, 4, 5):
        choices = [
            i for i, marks in available.items() if i not in result and any(c == k for c, _, _ in marks)
        ]
        choices.sort(key=lambda i: sha256(f"points-{k}/{i}".encode()).digest())
        for i in choices[: 150 if k in (2, 3) else 180]:
            result[i] = (k, available[i])
    return result


def save(selected):
    folder = ROOT / "marks"
    folder.mkdir(exist_ok=True, parents=True)
    for uid, (kind, marks) in selected.items():
        if (ROOT / str(kind) / f"{uid}.npz").is_file():
            np.savez_compressed(folder / f"{uid}.npz", marks=np.asarray(marks, dtype=np.uint8))


def paths():
    files = sorted(ROOT.glob("[1-5]/*.npz"))
    if not files or ROOT.is_symlink():
        raise ValueError("Prepare public point checks with fetch_boxes.py --points")
    return files


def load(path):
    source = ROOT / "marks" / path.name
    if source.is_symlink() or source.parent.is_symlink():
        raise ValueError("Unexpected label link")
    with np.load(source, allow_pickle=False) as data:
        marks = data["marks"]
        if marks.dtype != np.uint8 or marks.shape[1:] != (3,) or not len(marks):
            raise ValueError("Expected labelled pixels")
        return marks.tolist()


def measure(groups, masks):
    """Count correct classes and point coverage separately. Unknown pixels are never negatives."""
    counts = np.zeros((5, 5), dtype=np.int64)
    for marks, mask in zip(groups, masks, strict=True):
        if mask.shape != (64, 64) or not all(
            1 <= k <= 5 and 0 <= u < 64 and 0 <= v < 64 for k, u, v in marks
        ):
            raise ValueError("Invalid point or grid")
        for k in {c for c, _, _ in marks}:
            hits = [mask[v, u] == k for c, u, v in marks if c == k]
            counts[k - 1] += [(mask == k).any(), any(hits), 1, sum(hits), len(hits)]
    return counts


if __name__ == "__main__":
    from evaluate import phone

    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--wasm", action="store_true")
    args = parser.parse_args()
    images = paths()
    _, predictions = phone(args.model, (rgb_only(p) for p in images), wasm=args.wasm)
    counts = measure((load(p) for p in images), predictions)
    print("Photos", len(images))
    print("Class found, class at any mark, labelled image-class pairs, marks covered, total marks")
    print(counts.tolist(), "total", counts.sum(0).tolist())
