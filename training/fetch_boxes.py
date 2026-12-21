"""Supplement the public training masks with weaker Open Images box annotations."""

from __future__ import annotations

import argparse
import csv
import io
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256

import cv2
import httpx
import numpy as np
from fetch_streets import (
    CHUNK,
    CODES,
    DATA,
    MORE,
    PEOPLE,
    TYPES,
    annotations,
    portion,
    select,
    select_more,
)
from PIL import Image
from street import example, groups
from weak import CLUTTER, EXTRA, LABELS, UNKNOWN, annotate, rgb_only
from weak import HOUSEHOLD as HOUSEHOLD_ROOT

SOURCE = "https://storage.googleapis.com/openimages/v6/oidv6-train-annotations-bbox.csv"
LENGTH = 2258447590
DIGEST = "dfc9637907a6b105f87e435bac91a5ee9b29af3ff8391168f86c1d63879786b6"
CLASSES = {k.encode(): CODES[v] for k, v in TYPES.items()}
CLASSES[b"/m/015qbp"] = 3  # Parking meter
DISTRACTORS = {
    "/m/050k8": ("phone", 160),
    "/m/0dv5r": ("camera", 110),
    "/m/02522": ("screen", 75),
    "/m/0bh9flk": ("tablet", 70),
    "/m/02p5f1q": ("cup", 70),
    "/m/02jvh9": ("mug", 65),
    "/m/01x3z": ("clock", 50),
}
HOUSEHOLD = {
    "/m/0fm3zh": ("flowerpot", 195),
    "/m/025dyy": ("box", 180),
    "/m/01s55n": ("suitcase", 120),
    "/m/02zn6n": ("barrel", 100),
    "/m/047j0r": ("cabinet", 40),
    "/m/01pns0": ("hydrant", 110),
    "/m/01940j": ("backpack", 75),
}


def observe(rows, candidates, excluded, *, categories=DISTRACTORS):
    """Collect possible lookalikes during the same digest-checked segmentation pass."""
    for row in rows:
        cls, i = row["LabelName"], row["ImageID"]
        if cls in PEOPLE or cls in TYPES or cls == "/m/015qbp":
            excluded.add(i)
        elif cls in categories and i not in excluded:
            x, y, r, b = (float(row[k]) for k in ("BoxXMin", "BoxYMin", "BoxXMax", "BoxYMax"))
            area = (r - x) * (b - y)
            if (
                0.004 <= area <= 0.65
                and float(row["PredictedIoU"]) >= 0.78
                and (i not in candidates or area > candidates[i][0])
            ):
                candidates[i] = (area, cls)
        yield row


def distractors(candidates, excluded, *, household=False):
    categories = HOUSEHOLD if household else DISTRACTORS
    prefix = "household/" if household else "clutter/"
    by_class = defaultdict(list)
    for i, (_, category) in candidates.items():
        if i not in excluded:
            by_class[category].append(i)
    chosen = {}
    for category, (name, count) in categories.items():
        order = sorted(by_class[category], key=lambda i: sha256((prefix + i).encode()).digest())
        for j, i in enumerate(order[:count]):
            chosen[i] = ("dev" if j % 6 == 0 else "train", name)
    return chosen


def stream(client, source=SOURCE, size=LENGTH, expected=DIGEST):
    """Verify the complete CSV without saving a multi-gigabyte file."""
    digest = sha256()
    tail = b""
    for start in range(0, size, CHUNK):
        for attempt in range(4):
            try:
                data, length = portion(client, source, start, min(start + CHUNK, size) - 1)
                if length != size:
                    raise ValueError("Unexpected Open Images file length")
                break
            except httpx.HTTPError:
                if attempt == 3:
                    raise
                time.sleep(attempt + 1)
        digest.update(data)
        rows = (tail + data).split(b"\n")
        tail = rows.pop()
        yield from rows
    if digest.hexdigest() != expected:
        raise ValueError("Unexpected Open Images revision")
    if tail:
        yield tail


def boxes(rows, original):
    held = {i.encode() for i, v in original.items() if v[0] != "train"}
    people = {label.encode() for label in PEOPLE}
    rejected, candidates = set(), defaultdict(list)
    for row in rows:
        if not row:
            continue
        i, _, cls, rest = row.split(b",", 3)
        if i in held:
            continue
        if cls in people:
            rejected.add(i)
        if cls not in CLASSES:
            continue
        if not re.fullmatch(rb"[a-f0-9]{16}", i):
            raise ValueError("Unexpected image identifier")
        confidence, l, r, t, b, _, _, grouped, depiction, inside, *_ = rest.split(b",")
        if confidence != b"1" or b"1" in (grouped, depiction, inside):
            continue
        l, r, t, b = map(float, (l, r, t, b))
        if not (0 <= l <= r <= 1 and 0 <= t <= b <= 1):
            raise ValueError("Invalid public box")
        area = (r - l) * (b - t)
        if 0.0004 <= area <= 0.70:
            candidates[i].append((CLASSES[cls], (l, t, r, b), round(area, 5)))
    linked = {i.decode(): items for i, items in candidates.items() if i.decode() in original}
    extra = {
        i.decode(): items
        for i, items in candidates.items()
        if i.decode() not in original and i not in rejected
    }
    return linked, extra


def candidate(items):
    kind, _, area = max(items, key=lambda x: x[2])
    return kind if area >= 0.0012 and (kind == 3 or area <= 0.55) else 0


def prepare(client, i, folder):
    path = folder / (i + ".npz")
    if path.is_file():
        rgb_only(path)
        return "cached"
    for attempt in range(4):
        try:
            response = client.get(f"https://open-images-dataset.s3.amazonaws.com/train/{i}.jpg")
            response.raise_for_status()
            break
        except httpx.HTTPError:
            if attempt == 3:
                raise RuntimeError("Public training image unavailable") from None
            time.sleep(2**attempt)
    with Image.open(io.BytesIO(response.content)) as im:
        if max(im.size) > 2400:
            return "oversize"
        x = np.asarray(im.convert("RGB").resize((256, 256), Image.Resampling.BILINEAR))
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, rgb=x)
    return "prepared"


def supplement(linked, extra):
    LABELS.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    files = [p for root in (DATA, MORE) for col in groups(root, "train", extra=root == MORE) for p in col]
    files.extend(
        EXTRA / str(candidate(items)) / (i + ".npz") for i, items in extra.items() if candidate(items)
    )
    for p in files:
        if p.parent.parent == EXTRA:
            if not p.exists():
                continue
            x = rgb_only(p)
            y = np.zeros((256, 256), np.uint8)
            items = extra[p.stem]
        else:
            items = linked.get(p.stem)
            if not items:
                continue
            x, y = example(p)
        z = annotate(x, y, items)
        if (z > UNKNOWN).any():
            np.savez_compressed(LABELS / p.name, labels=z)
            counts["extra" if p.parent.parent == EXTRA else "supplemented"] += 1
    return dict(counts)


def fetch(*, verified=False, points=False):
    cv2.setNumThreads(1)
    with httpx.Client(timeout=80, transport=httpx.HTTPTransport(retries=3)) as client:
        chosen = select(csv.DictReader(annotations(client)))
        candidates, containers, excluded = {}, {}, set()
        masks = csv.DictReader(annotations(client, full=True))
        masks = observe(masks, candidates, excluded)
        chosen.update(select_more(observe(masks, containers, excluded, categories=HOUSEHOLD), chosen))
        rows = stream(client)
        if not next(rows).startswith(b"ImageID,Source,LabelName,Confidence,XMin,XMax,YMin,YMax,"):
            raise ValueError("Unexpected box schema")
        linked, extra = boxes(rows, chosen)
        reserved = excluded | chosen.keys() | extra.keys()
        negatives = distractors(candidates, reserved)
        # Keep the original split stable when a photo has both kinds of label.
        household = distractors(containers, reserved | negatives.keys(), household=True)
        folders = {i: EXTRA / str(candidate(items)) for i, items in extra.items() if candidate(items)}
        folders.update({i: CLUTTER / split / kind for i, (split, kind) in negatives.items()})
        folders.update({i: HOUSEHOLD_ROOT / split / kind for i, (split, kind) in household.items()})
        if verified or points:
            import verified as checks

            selected = checks.selection(
                stream(client, *checks.LABELS),
                stream(client, *checks.INDEX),
                chosen.keys() | extra.keys() | folders.keys(),
            )
            folders.update(
                {i: checks.ROOT / split / status / str(mask) for i, (split, status, mask) in selected.items()}
            )
        if points:
            import points as clicks

            marked = clicks.selection(
                stream(client, *clicks.LABELS),
                stream(client, *checks.INDEX),
                chosen.keys() | extra.keys() | folders.keys(),
            )
            folders.update({i: clicks.ROOT / str(k) for i, (k, _) in marked.items()})
        with ThreadPoolExecutor(max_workers=5) as pool:
            print(
                "Public candidates",
                dict(Counter(pool.map(lambda i: prepare(client, i, folders[i]), sorted(folders)))),
            )
        if points:
            clicks.save(marked)
    print("Training labels", supplement(linked, extra))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verified", action="store_true", help="Also prepare class-specific human checks")
    parser.add_argument("--points", action="store_true", help="Prepare human checks and point coverage")
    fetch(**vars(parser.parse_args()))
