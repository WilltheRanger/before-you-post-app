"""Prepare a deterministic slice of the public Open Images training split.

The CSV, archive offsets and original files are transient. Only reduced RGB and
class labels are saved. There is no user-selected input source or destination.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import httpx
import numpy as np
from PIL import Image

DATA = Path(__file__).resolve().parents[1] / "data/open-images-train"
MORE = DATA.parent / "open-images-more"
SOURCE = "https://storage.googleapis.com/openimages/v5"
CHUNK = 8 * 1024**2
PREFIX_SIZE = 288 * 1024**2
PREFIX = "70dfa713e7d13a46fbd7835f19b0316fa5637b93663960a9b920b701c0c5fae3"
FULL = "d0c3c35d7209ad792d1d5acaafd490f234778010c7ecbad829d3455fceb4ae34"
TYPES = {"/m/0bjyj5": "bin", "/m/015qff": "signal", "/m/01mqdt": "sign", "/m/02pv19": "sign"}
CODES = {"bin": 1, "sign": 4, "signal": 5}
# Open Images boxable class ids. Distractors include vehicles, buildings,
# windows, benches and street lights. Exclude labelled people and clothing.
OTHERS = {
    "/m/0k4j",
    "/m/01bjv",
    "/m/0h2r6",
    "/m/04_sv",
    "/m/083wq",
    "/m/079cl",
    "/m/07r04",
    "/m/0cgh4",
    "/m/03jm5",
    "/m/01mzpv",
    "/m/0d4v4",
    "/m/06msq",
    "/m/033rq4",
    "/m/01x3z",
    "/m/0dtln",
    "/m/01fdzj",
    "/m/02dgv",
    "/m/07jdr",
    "/m/0cvnqh",
    "/m/01bqk0",
    "/m/03120",
    "/m/0fm3zh",
}
PEOPLE = {
    "/m/01g317",
    "/m/04yx4",
    "/m/03bt1vf",
    "/m/05r655",
    "/m/01bl7v",
    "/m/0dzct",
    "/m/02p0tk3",
    "/m/0k65p",
    "/m/04hgtk",
    "/m/09j2d",
    "/m/01xyhv",
    "/m/0fly7",
    "/m/01d40f",
    "/m/0dzf4",
    "/m/03q69",
    "/m/031n1",
    "/m/035r7c",
    "/m/0283dt1",
    "/m/014sv8",
}


def _buckets(rows, reserved=()):
    annotations = defaultdict(list)
    excluded, backgrounds = set(), set()
    for r in rows:
        cls, i = r["LabelName"], r["ImageID"]
        if not re.fullmatch("[a-f0-9]{16}", i):
            raise ValueError("Invalid Open Images identifier")
        if i in reserved:
            continue
        if cls in PEOPLE:
            excluded.add(i)
        if cls in OTHERS:
            backgrounds.add(i)
        if cls in TYPES:
            box = [float(r[key]) for key in ("BoxXMin", "BoxYMin", "BoxXMax", "BoxYMax")]
            area = (box[2] - box[0]) * (box[3] - box[1])
            annotations[i].append(
                (TYPES[cls], r["MaskPath"], round(area, 5), round(float(r["PredictedIoU"]), 3), box)
            )
    buckets = defaultdict(list)
    buckets["other"] = backgrounds - excluded - annotations.keys()
    minimum, quality = (0.004, 0.76) if reserved else (0.005, 0.78)
    for i, items in annotations.items():
        if i in excluded or not any(minimum <= a <= 0.6 and q >= quality for _, _, a, q, _ in items):
            continue
        items.sort(key=lambda r: (-r[2], r[1]))
        cls, _, area, *_ = items[0]
        if area <= 0.45:
            buckets[cls].append(i)
    return buckets, annotations


def select(rows):
    """Keep the original groups fixed, including any rejected downloads."""
    buckets, annotations = _buckets(rows)
    chosen = {}
    for cls, n in [("bin", 350), ("sign", 520), ("signal", 360), ("other", 480)]:
        ordered = sorted(buckets[cls], key=lambda i: sha256(("town1/" + i).encode()).digest())
        for j, i in enumerate(ordered[:n]):
            split = {0: "dev", 1: "review"}.get(j % 10, "train")
            chosen[i] = (split, cls, annotations.get(i, []))
    return chosen


def select_more(rows, reserved):
    """Use the complete training CSV with every original candidate excluded."""
    if not reserved:
        raise ValueError("Determine the original groups first")
    buckets, annotations = _buckets(rows, reserved)
    chosen = {}
    for cls in ("bin", "signal", "sign", "other"):
        order = sorted(buckets[cls], key=lambda i: sha256(("street2/" + i).encode()).digest())
        # Hold back a larger share of comparison scenes to measure rare false alarms.
        if cls == "other":
            order = order[:2400]
        divisor = 5 if cls == "other" else 10
        for j, i in enumerate(order):
            split = {0: "audit", 1: "dev"}.get(j % divisor, "train")
            chosen[i] = (split, cls, annotations.get(i, []))
    return chosen


def portion(client, url, start, end):
    with client.stream("GET", url, headers={"Range": f"bytes={start}-{end}"}) as h:
        span = h.headers.get("Content-Range", "")
        if h.status_code != 206 or not span.startswith(f"bytes {start}-{end}/"):
            raise ValueError("Cannot retrieve the requested byte range")
        raw = h.read()
        if len(raw) != end - start + 1:
            raise ValueError("Truncated response")
        return raw, int(span.split("/")[-1])


def annotations(client, *, full=False):
    # The original sample ended at 288 MiB, dropping a partial row. In the
    # complete stream retain that fragment and finish it with the next chunk.
    digest = sha256()
    leftover = b""
    start, limit = 0, PREFIX_SIZE
    while start < limit:
        end = min(start + CHUNK, limit)
        raw, length = portion(client, SOURCE + "/train-annotations-object-segmentation.csv", start, end - 1)
        digest.update(raw)
        if end == PREFIX_SIZE:
            if digest.hexdigest() != PREFIX:
                raise ValueError("Unexpected annotation revision")
            if full:
                limit = length
        rows = (leftover + raw).split(b"\n")
        leftover = rows.pop()
        for row in rows:
            yield row.decode("ascii")
        start = end
    if full and digest.hexdigest() != FULL:
        raise ValueError("Unexpected annotation revision")
    if full and leftover:
        yield leftover.decode("ascii")


class Archive(io.RawIOBase):
    """Let ZipFile read only the central directory and selected PNGs over HTTPS."""

    def __init__(self, client, shard):
        self.client = client
        self.url = f"{SOURCE}/train-masks/train-masks-{shard}.zip"
        _, self.length = portion(client, self.url, 0, 0)
        self.pos = 0
        self.start = 0
        self.cache = b""

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = max(0, (0, self.pos, self.length)[whence] + offset)
        return self.pos

    def read(self, n=-1):
        n = min(n if n >= 0 else self.length, self.length - self.pos)
        if n <= 0:
            return b""
        if n > 32 * 1024**2:
            raise ValueError("Unexpected mask directory size")
        if self.pos < self.start or self.pos + n > self.start + len(self.cache):
            self.start = self.pos
            end = min(self.length, self.pos + max(4096, n))
            self.cache, _ = portion(self.client, self.url, self.start, end - 1)
        at = self.pos - self.start
        self.pos += n
        return self.cache[at : at + n]


def sample(client, z, i, entry, *, extra=False):
    split, kind, items = entry
    path = (MORE if extra else DATA) / split / kind / f"{i}.npz"
    if path.is_file():
        return "cached"
    path.parent.mkdir(parents=True, exist_ok=True)
    response = client.get(f"https://open-images-dataset.s3.amazonaws.com/train/{i}.jpg")
    response.raise_for_status()
    with Image.open(io.BytesIO(response.content)) as im:
        if max(im.size) > 2400:
            return "oversize"
        x = np.asarray(im.convert("RGB").resize((256, 256), Image.Resampling.BILINEAR))
    y = np.zeros((256, 256), np.uint8)
    for cls, name, area, _, box in items:
        if area < 0.0004:
            continue
        if not name.startswith(i + "_") or z.getinfo(name).file_size > 1024**2:
            raise ValueError("Unexpected mask")
        with Image.open(io.BytesIO(z.read(name))) as im:
            mask = np.asarray(im.convert("L").resize((256, 256), Image.Resampling.NEAREST)) > 0
        if not mask.any() or mask.mean() > area * 1.1 + 0.001:
            return "invalid mask"
        ys, xs = np.where(mask)
        actual = np.array([xs.min(), ys.min(), xs.max() + 1, ys.max() + 1]) / 256
        if np.max(np.abs(actual - box)) > 0.08:
            return "misaligned mask"
        y[mask] = CODES[cls]
    if kind != "other" and not (y == CODES[kind]).any():
        return "empty"
    temporary = path.with_suffix(".tmp.npz")
    np.savez_compressed(temporary, rgb=x, labels=y)
    temporary.replace(path)
    return "prepared"


def fetch(*, extra=False):
    with httpx.Client(timeout=75, transport=httpx.HTTPTransport(retries=3)) as client:
        selected = select(csv.DictReader(annotations(client)))
        if extra:
            selected = select_more(csv.DictReader(annotations(client, full=True)), selected)
        root = MORE if extra else DATA
        stats = Counter()
        for shard in "0123456789abcdef":
            batch = [
                i
                for i, (split, cls, _) in selected.items()
                if i.startswith(shard) and not (root / split / cls / f"{i}.npz").exists()
            ]
            if not batch:
                continue
            with ZipFile(Archive(client, shard)) as z, ThreadPoolExecutor(max_workers=4) as pool:
                stats.update(pool.map(lambda i: sample(client, z, i, selected[i], extra=extra), batch))
            print(shard, dict(stats), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--extra", action="store_true", help="Prepare the disjoint extension")
    fetch(extra=parser.parse_args().extra)
