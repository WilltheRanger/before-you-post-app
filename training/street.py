"""Adapt the SAM 3 trained model with Open Images training examples."""

from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np
import torch
from evaluate import phone, report
from fetch_streets import DATA, MORE
from torch.nn import functional as F
from town import (
    CLASSES,
    ROOT,
    Detector,
    evaluate,
    export,
    illustration_crops,
    masks,
    scene,
)

OUTPUT = ROOT.parents[1] / "out"
Example = tuple[np.ndarray, np.ndarray]
KINDS = {"bin": 1, "sign": 4, "signal": 5, "other": 0}


def groups(root: Path, split: str, *, extra: bool):
    expected = MORE if extra else DATA
    splits = ("train", "dev", "audit" if extra else "review")
    if root.name != expected.name or root.is_symlink() or split not in splits:
        raise ValueError("Expected the public training dataset")
    for name in KINDS:
        paths = sorted((root / split / name).glob("*.npz"))
        if not paths:
            raise ValueError("Run fetch_streets.py first")
        yield paths


def example(path: Path) -> Example:
    if path.is_symlink() or path.parent.is_symlink() or path.parent.parent.is_symlink():
        raise ValueError("Unexpected link")
    with np.load(path, allow_pickle=False) as a:
        if set(a.files) != {"rgb", "labels"}:
            raise ValueError("Only pixels and class labels are allowed")
        x, y = a["rgb"], a["labels"]
    code = KINDS[path.parent.name]
    if (
        x.dtype != np.uint8
        or y.dtype != np.uint8
        or x.shape != (256, 256, 3)
        or y.shape != (256, 256)
        or not set(np.unique(y)) <= {0, 1, 4, 5}
        or not (y == code).any()
        or (code == 0 and y.any())
    ):
        raise ValueError("Invalid pixels or labels")
    return x, y


def load(split: str, root: Path = DATA) -> list[Example]:
    return [example(p) for paths in groups(root, split, extra=False) for p in paths]


def load_more(split: str, root: Path = MORE) -> list[Example]:
    return [example(p) for paths in groups(root, split, extra=True) for p in paths]


def _fingerprint(gray):
    dct = cv2.dct(gray)[:8, :8].ravel()[1:]
    return int.from_bytes(np.packbits(dct > np.median(dct)).tobytes(), "big")


def verify_partitions(original: Path = DATA, extra: Path = MORE, *, supplements=()) -> int:
    """Check public data before training. Never print IDs, labels or images."""
    seen, pixels, thumbnails = set(), set(), []

    def check_partition(items):
        current = []
        for key, x in items:
            digest = sha256(x.tobytes()).digest()
            if key in seen or digest in pixels:
                raise ValueError("Found a duplicate public example")
            seen.add(key)
            pixels.add(digest)
            tiny = cv2.resize(x, (32, 32), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(tiny, cv2.COLOR_RGB2GRAY).astype(np.float32)
            # Horizontal reflection is a training augmentation. A flipped copy
            # in a different partition would give an optimistic estimate.
            fingerprint = _fingerprint(gray)
            for code, view in ((fingerprint, gray), (_fingerprint(gray[:, ::-1]), gray[:, ::-1])):
                for past, other in thumbnails:
                    if (past ^ code).bit_count() <= 10 and np.abs(view - other).mean() < 16:
                        raise ValueError("Found a near duplicate across public splits")
            current.append((fingerprint, gray))
        thumbnails.extend(current)

    for root, last in ((original, "review"), (extra, "audit")):
        for split in ("train", "dev", last):
            paths = groups(root, split, extra=root == extra)
            check_partition((p.stem, example(p)[0]) for col in paths for p in col)
    for items in supplements:
        check_partition(items)
    return len(seen)


def augment(example: Example, rng: np.random.Generator, dice: bool) -> Example:
    """Warp RGB and labels together, with nearest sampling on the labels."""
    x, y = example
    a = cv2.getRotationMatrix2D((127.5, 127.5), float(rng.uniform(-9, 9)), float(rng.uniform(0.72, 1.25)))
    if rng.integers(2):
        a[0] *= -1
        a[0, 2] += 255
    if dice:
        # Use a larger stretch about the image centre for the overlap loss.
        scale = rng.uniform(0.80, 1.24)
        a[0, :] *= scale
        a[0, 2] += (1 - scale) * 127.5
    else:
        a[0, :2] *= rng.uniform(0.87, 1.14)
    a[:, 2] += rng.integers(-19, 20, 2)
    image = cv2.warpAffine(x, a, (256, 256), borderMode=cv2.BORDER_REFLECT_101)
    labels = cv2.warpAffine(y, a, (256, 256), flags=cv2.INTER_NEAREST, borderMode=cv2.BORDER_REFLECT_101)
    image = cv2.convertScaleAbs(image, alpha=rng.uniform(0.74, 1.3), beta=float(rng.integers(-20, 21)))
    if rng.integers(4) == 0:
        image = cv2.GaussianBlur(image, (3, 3), rng.uniform(0.4, 1.2))
    if dice and rng.integers(5) == 0:
        image = cv2.cvtColor(cv2.cvtColor(image, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
    return image, labels[2::4, 2::4]


def measure(y, predicted):
    """Compare the largest known target class in each image with phone output."""
    if predicted.shape != y.shape:
        raise ValueError("Mismatched mask count")
    possible = flagged = 0
    found, targets = [0] * 6, [0] * 6
    for labels, guess in zip(y, predicted):
        counts = np.bincount(labels.ravel(), minlength=6)
        cls = 1 + counts[1:].argmax()
        size = counts[cls]
        if not size:
            possible += 1
            flagged += bool(guess.any())
        elif 11 <= size <= 0.14 * 64**2:
            targets[cls] += 1
            overlap = ((labels == cls) & (guess == cls)).sum()
            found[cls] += int(overlap >= max(5, 0.25 * size))
    matrix = np.bincount((6 * y + predicted).ravel(), minlength=36).reshape(6, 6)
    return {
        "targets": sum(targets),
        "found": sum(found),
        "by_class": {
            name: (found[i], targets[i]) for i, name in enumerate(CLASSES.values(), 1) if targets[i]
        },
        "comparison": possible,
        "flagged": flagged,
        "pixel_precision": float(matrix.diagonal()[1:].sum() / max(1, matrix[:, 1:].sum())),
        "iou": report(matrix)["iou"],
    }


def paint_summary(data, actions):
    """Use the full 256px annotations for spill, including small and outsize examples."""
    if len(actions) != len(data):
        raise ValueError("Mismatched paint count")
    photos = comparison = shifted = outside = 0
    for (_, y), edit in zip(data, actions):
        photos += edit.recolours > 0
        comparison += edit.recolours > 0 and not y.any()
        shifted += int((edit.diff >= 10).sum())
        outside += int(((edit.diff >= 10) & (y == 0)).sum())
    return {
        "recolours": sum(a.recolours for a in actions),
        "max_fill_candidates": sum(a.fills for a in actions),
        "photos": photos,
        "comparison_photos": comparison,
        "shift_10": shifted,
        "outside_labels_10": outside,
        "peak": int(max(a.diff.max() for a in actions)),
        "peak_luma": max(a.peak_luma for a in actions),
        "sharp_transitions": sum(a.sharp for a in actions),
    }


def message_copy(x):
    """Mirror and downscale a public development photo before a lossy round-trip."""
    bgr = cv2.resize(x[:, ::-1, ::-1], (192, 192), interpolation=cv2.INTER_AREA)
    ok, jpeg = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 65])
    if not ok:
        raise ValueError("JPEG encoding failed")
    restored = cv2.imdecode(jpeg, cv2.IMREAD_COLOR)
    return cv2.resize(restored, (256, 256), interpolation=cv2.INTER_LINEAR)[:, :, ::-1].copy()


def glare_controls():
    from glare import glare
    from weak import comparisons, rgb_only

    rng = np.random.default_rng(45016)
    for x, labels in load("dev"):
        if not labels.any():
            yield glare(x, rng), labels
    for household in (False, True):
        for path in comparisons("dev", household=household):
            yield glare(rgb_only(path), rng), np.zeros((256, 256), np.uint8)
    for x, labels in load_more("dev"):
        if not labels.any():
            yield glare(x, rng), labels


def compare(path, split, *, extra=False, wasm=False, paint=False, messaging=False):
    if messaging and split not in ("dev", "lookalikes", "household"):
        raise ValueError("Messaging stress is for development only")
    if split == "glare":
        data = list(glare_controls())
    elif split in ("lookalikes", "household"):
        from weak import comparisons, rgb_only

        paths = comparisons("dev", household=split == "household")
        data = [(rgb_only(p), np.zeros((256, 256), np.uint8)) for p in paths]
    else:
        data = load_more(split) if extra else load(split)
    expected = np.stack([y[2::4, 2::4] for x, y in data])
    edits = [] if paint else None
    images = (message_copy(x) if messaging else x for x, y in data)
    raw, actions = phone(path, images, wasm=wasm, paint=edits)
    if messaging:
        # Reflect predictions back. Flipping the full-size labels before
        # sampling the grid would change which targets are eligible.
        raw, actions = raw[:, :, ::-1], actions[:, :, ::-1]
        if edits is not None:
            edits = [a._replace(diff=a.diff[:, ::-1], applied=a.applied[:, ::-1]) for a in edits]
    print("Images", len(data))
    for label, y in [("Raw", raw), ("Phone", actions)]:
        print(label, measure(expected, y))
    if edits is not None:
        print("Recoloured masks", measure(expected, np.stack([a.applied for a in edits])))
        print("Town paint only", paint_summary(data, edits))


@torch.no_grad()
def quality(model, dev, device):
    model.eval()
    matrix = np.zeros((6, 6), np.int64)
    for i in range(0, len(dev), 12):
        xs, ys = zip(*dev[i : i + 12])
        x = torch.from_numpy(np.stack(xs)).to(device).permute(0, 3, 1, 2).contiguous().float() / 255
        labels = np.stack(ys)[:, 2::4, 2::4]
        predictions = model(x).argmax(1).cpu().numpy()
        matrix += np.bincount((labels * 6 + predictions).ravel(), minlength=36).reshape(6, 6)
    return report(matrix)["iou"][[0, 3, 4]]


def adapt(checkpoint: Path, path: Path, steps: int, device: str, *, dice: bool):
    torch.manual_seed(13652)
    torch.set_num_threads(4)
    rng = np.random.default_rng(13652)
    model = Detector(pretrained=False).to(device)
    model.load_state_dict(torch.load(checkpoint, map_location=device, weights_only=True))
    train, dev = load("train"), load("dev")
    objects, dev_objects, _ = masks(ROOT)
    backgrounds = illustration_crops("train")
    dev_bg = illustration_crops("dev")
    # Give the overlap run a higher proportion of the original app backgrounds.
    for x, y in train[::20] if dice else train:
        if not y.any():
            backgrounds.append(cv2.resize(x, (512, 512)))
    optim = torch.optim.AdamW(
        [
            {"params": list(model.low.parameters()) + list(model.mid.parameters()), "lr": 0.00007},
            {"params": list(model.high.parameters()) + list(model.context.parameters()), "lr": 0.00033},
            {"params": model.head.parameters(), "lr": 0.00072},
        ],
        weight_decay=0.01,
    )
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optim, steps)
    weights = torch.tensor([1.0, 3.0, 3.0, 4.0, 2.5, 4.0], device=device)
    best = -1
    print("Photos", len(train), len(dev), "Initial IoU", quality(model, dev, device).round(3), flush=True)
    for step in range(1, steps + 1):
        model.train()
        mixed = [scene(objects, backgrounds, rng) for _ in range(6)]
        mixed.extend(augment(train[i], rng, dice) for i in rng.integers(0, len(train), 6))
        xx, yy = zip(*mixed)
        x = torch.from_numpy(np.stack(xx)).to(device).permute(0, 3, 1, 2).contiguous().float() / 255
        y = torch.from_numpy(np.stack(yy)).to(device).long()
        optim.zero_grad(set_to_none=True)
        logits = model(x).permute(0, 2, 3, 1).reshape(-1, 6)
        loss = F.cross_entropy(logits, y.reshape(-1), weight=weights)
        if dice:
            probs = logits.softmax(dim=1)[:, 1:]
            truth = (torch.arange(1, 6, device=device) == y.reshape(-1, 1)).float()
            overlap = (2 * (probs * truth).sum(0) + 1) / (probs.sum(0) + truth.sum(0) + 1)
            loss = loss + 0.20 * (1 - overlap.mean())
        loss.backward()
        optim.step()
        schedule.step()
        if not step % 100 or step == steps:
            real = quality(model, dev, device)
            synthetic = evaluate(model, dev_objects, dev_bg, device)
            value = real.mean() * 0.7 + synthetic.mean() * 0.3
            print(
                step,
                "Photos",
                real.round(3),
                "SAM composites",
                synthetic.round(3),
                "score",
                round(value, 4),
                flush=True,
            )
            if value > best:
                best = value
                torch.save(model.state_dict(), path)
    return torch.load(path, map_location="cpu", weights_only=True)


def blend(a, b):
    """Average weights once at export. No second model runs on the phone."""
    return {k: v.lerp(b[k], 0.5) if v.is_floating_point() else v for k, v in a.items()}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu")
    p.add_argument("--steps", type=int, nargs=2, default=(2400, 2100))
    p.add_argument("--checkpoint", type=Path, default=OUTPUT / "town.pt")
    p.add_argument("--output", type=Path, default=OUTPUT / "adapted.onnx")
    p.add_argument("--verify-partitions", action="store_true")
    p.add_argument(
        "--compare", choices=["dev", "review", "extra-dev", "extra-audit", "lookalikes", "household", "glare"]
    )
    p.add_argument(
        "--messaging", action="store_true", help="Mirror, downscale and recompress development photos"
    )
    p.add_argument("--wasm", action="store_true", help="Use the WebAssembly runtime when comparing")
    p.add_argument("--paint", action="store_true", help="Also measure recolouring. Implies --wasm")
    args = p.parse_args()
    if args.messaging and not args.compare:
        p.error("--messaging requires a development comparison")
    if args.verify_partitions:
        print("Unique public examples", verify_partitions())
    elif args.compare:
        compare(
            args.output,
            args.compare.removeprefix("extra-"),
            extra=args.compare.startswith("extra-"),
            wasm=args.wasm,
            paint=args.paint,
            messaging=args.messaging,
        )
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        first = adapt(
            args.checkpoint, args.output.with_suffix(".ce.pt"), args.steps[0], args.device, dice=False
        )
        second = adapt(
            args.checkpoint, args.output.with_suffix(".dice.pt"), args.steps[1], args.device, dice=True
        )
        model = Detector(pretrained=False)
        model.load_state_dict(blend(first, second))
        export(model, args.output)
