"""Score the exported phone graph on fresh, synthetic training-split composites."""

from __future__ import annotations

import subprocess
from itertools import islice
from pathlib import Path
from typing import NamedTuple

import numpy as np
import onnxruntime as ort
from PIL import Image
from town import CLASSES, ROOT, illustration_crops, masks, scene

HERE = Path(__file__).resolve().parent
N = 1 + len(CLASSES)


def report(matrix: np.ndarray):
    true = matrix.sum(axis=1)[1:]
    predicted = matrix.sum(axis=0)[1:]
    correct = matrix.diagonal()[1:]
    iou = correct / np.maximum(1, true + predicted - correct)
    return {
        "iou": iou,
        "mean_iou": float(iou.mean()),
        "precision": correct / np.maximum(1, predicted),
        "recall": correct / np.maximum(1, true),
    }


def tiles(rgb):
    for top in [0, 64]:
        for left in [0, 64]:
            tile = Image.fromarray(rgb[top : top + 192, left : left + 192])
            yield np.asarray(tile.resize((256, 256), Image.Resampling.BILINEAR))


class Paint(NamedTuple):
    recolours: int
    fills: int
    peak_luma: float
    sharp: int
    diff: np.ndarray
    applied: np.ndarray


def wasm_phone(path: Path, images, *, context: bool, paint=None):
    """Run the exact bundled runtime on batches of anonymous, reduced RGB only."""
    command = ["node", str(HERE / "filter.mjs"), "--wasm", str(path)]
    if context:
        command.append("--context")
    if paint is not None:
        command.append("--paint")
    pixels = 2 * 64**2
    record = pixels + (8 + 256**2 + 64**2 if paint is not None else 0)
    items = iter(images)
    batches = []
    while batch := list(islice(items, 64 if context else 16)):
        views = []
        for x in batch:
            if x.shape != (256, 256, 3) or x.dtype != np.uint8:
                raise ValueError("Expected reduced RGB pixels")
            views.append(x)
            if not context:
                views.extend(tiles(x))
        result = subprocess.run(
            command, input=b"".join(v.tobytes() for v in views), stdout=subprocess.PIPE, check=True
        )
        if len(result.stdout) != len(batch) * record:
            raise ValueError("Unexpected WebAssembly output")
        frames = np.frombuffer(result.stdout, dtype=np.uint8).reshape(-1, record)
        batches.append(frames[:, :pixels].reshape(-1, 2, 64, 64))
        if paint is not None:
            for row in frames[:, pixels:]:
                peak_luma = int.from_bytes(row[2:4], "little") / 10000
                sharp = int.from_bytes(row[4:8], "little")
                diff = row[8 : 8 + 256**2].reshape(256, 256)
                applied = row[8 + 256**2 :].reshape(64, 64)
                paint.append(Paint(int(row[0]), int(row[1]), peak_luma, sharp, diff, applied))
    out = np.concatenate(batches)
    return out[:, 0], out[:, 1]


def phone(path: Path, images, *, wasm=False, paint=None):
    """Apply the shipped network and actual phone postprocessor in small batches."""
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    model = ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])
    raw, filtered, views = [], [], []
    tensors = {output.name: output for output in model.get_outputs()}
    names = set(tensors)
    context = names != {"masks"}
    outputs = ["masks", "patch", "local", "scene"] if context else ["masks"]
    if "recognition" in names:
        outputs.append("recognition")
    if names != set(outputs):
        raise ValueError("Incomplete town model")
    if wasm or paint is not None:
        del model
        return wasm_phone(path, images, context=context, paint=paint)
    command = ["node", str(HERE / "filter.mjs")]
    if context:
        command.append("--context")
    if "recognition" in outputs:
        shape = tuple(tensors["recognition"].shape)
        if shape not in {(1, 5, 64, 64), (1, 6, 64, 64)}:
            raise ValueError("Unexpected recognition channels")
        command.append("--containers" if shape[1] == 6 else "--recognition")
        command.append("--rgb")

    def predict(image):
        x = image.transpose(2, 0, 1)[None].astype(np.float32) / 255
        predictions = [scores[0] for scores in model.run(outputs, {"image": x})]
        if "recognition" in outputs:
            predictions.append(x[0])
        return predictions

    def flush():
        data = subprocess.run(
            command,
            input=b"".join(view.tobytes() for view in views),
            stdout=subprocess.PIPE,
            check=True,
        )
        filtered.append(np.frombuffer(data.stdout, dtype=np.uint8).reshape(-1, 64, 64))
        views.clear()

    for rgb in images:
        scores = predict(rgb)
        raw.append(scores[0].argmax(axis=0).astype(np.uint8))
        views.extend(scores)
        if not context:
            for tile in tiles(rgb):
                views.extend(predict(tile))
        if len(raw) % 32 == 0:
            flush()
    if views:
        flush()
    return np.stack(raw), np.concatenate(filtered)


def evaluate(split: str, path: Path, *, wasm=False):
    _, dev, audit = masks(ROOT)
    objects = dev if split == "dev" else audit
    backgrounds = illustration_crops(split)
    rng = np.random.default_rng(44117 if split == "dev" else 471396)
    print("Held-out train masks", list(map(len, objects)))
    images, labels = zip(*(scene(objects, backgrounds, rng) for _ in range(384)))
    expected = np.stack(labels).ravel()
    raw, filtered = phone(path, images, wasm=wasm)
    print("Classes", *CLASSES.values())
    for name, actual in [
        ("Raw graph", raw.ravel()),
        ("Phone components", filtered.ravel()),
    ]:
        if expected.shape != actual.shape:
            raise ValueError("Mismatched mask count")
        matrix = np.bincount(expected * N + actual, minlength=N * N).reshape((N, N))
        print(name)
        empty = ~np.stack(labels).any(axis=(1, 2))
        flags = actual.reshape(-1, 64, 64).any(axis=(1, 2))
        print("Flagged comparisons", int((empty & flags).sum()), "of", int(empty.sum()))
        for key, value in report(matrix).items():
            print(key, np.round(value, 4))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "audit"], default="audit")
    parser.add_argument("--model", type=Path, default=HERE.parent / "web/public/town.onnx")
    parser.add_argument("--wasm", action="store_true")
    args = parser.parse_args()
    evaluate(args.split, args.model, wasm=args.wasm)
