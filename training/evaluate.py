"""Score the exported phone graph on fresh, synthetic training-split composites."""

from __future__ import annotations

import subprocess
from pathlib import Path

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


def evaluate(split: str, path: Path):
    _, dev, audit = masks(ROOT)
    objects = dev if split == "dev" else audit
    backgrounds = illustration_crops(split)
    rng = np.random.default_rng(44117 if split == "dev" else 471396)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    model = ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])
    print("Held-out train masks", list(map(len, objects)))
    labels, outputs, filtered, views = [], [], [], []
    for _ in range(384):
        rgb, y = scene(objects, backgrounds, rng)

        def predict(image):
            x = image.transpose(2, 0, 1)[None].astype(np.float32) / 255
            (scores,) = model.run(["masks"], {"image": x})
            return scores[0]

        scores = predict(rgb)
        labels.append(y)
        outputs.append(scores)
        views.append(scores)
        for top in [0, 64]:
            for left in [0, 64]:
                tile = Image.fromarray(rgb[top : top + 192, left : left + 192])
                views.append(predict(np.asarray(tile.resize((256, 256), Image.Resampling.BILINEAR))))
        if len(labels) % 32 == 0:
            data = subprocess.run(
                ["node", str(HERE / "filter.mjs")],
                input=np.stack(views).tobytes(),
                stdout=subprocess.PIPE,
                check=True,
            )
            filtered.append(np.frombuffer(data.stdout, dtype=np.uint8))
            views.clear()
    expected = np.stack(labels).ravel()
    probabilities = np.stack(outputs)
    print("Classes", *CLASSES.values())
    for name, actual in [
        ("Raw graph", probabilities.argmax(axis=1).ravel()),
        ("Phone components", np.concatenate(filtered)),
    ]:
        if expected.shape != actual.shape:
            raise ValueError("Mismatched mask count")
        matrix = np.bincount(expected * N + actual, minlength=N * N).reshape((N, N))
        print(name)
        for key, value in report(matrix).items():
            print(key, np.round(value, 4))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "audit"], default="audit")
    parser.add_argument("--model", type=Path, default=HERE.parent / "web/public/town.onnx")
    args = parser.parse_args()
    evaluate(args.split, args.model)
