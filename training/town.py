"""First stage of the phone model. Learn shapes from SAM 3 masks.

All backgrounds are procedurally drawn or the project's fictional illustrations.
Only the train masks from fetch_masks.py are accepted. Development scenes use
a disjoint subset of these masks and their own fixed seeds. street.py adds
real street images in a separate training stage before the final export.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np
import torch
from fetch_masks import ROOT
from PIL import Image
from torch import nn
from torch.nn import functional as F
from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

SIZE = 256
# Channel zero is background. Keep in sync with worker/town.ts.
CLASSES = {
    "n02747177": "bin",
    "n03710193": "mailbox",
    "n03891332": "meter",
    "n06794110": "sign",
    "n06874185": "signal",
}
GROUPS = list[list[np.ndarray]]


def masks(folder: Path) -> tuple[GROUPS, GROUPS, GROUPS]:
    if folder.name != "sam3-train" or folder.is_symlink():
        raise ValueError("Expected the dedicated SAM 3 training folder")
    train, dev, audit = [], [], []
    for code in CLASSES:
        groups: tuple[list, list, list] = ([], [], [])
        seen = set()
        for path in sorted((folder / code).glob("*.png")):
            if path.is_symlink() or path.parent.is_symlink():
                raise ValueError("Unexpected mask link")
            with Image.open(path) as im:
                bits = np.asarray(im.convert("L"))
            n, labels, stats, _ = cv2.connectedComponentsWithStats((bits > 127).astype("uint8"))
            if n <= 1:
                continue
            label = 1 + int(stats[1:, 4].argmax())
            x, y, w, h, area = stats[label]
            if min(w, h) < 9 or area < 180 or area > bits.size * 0.93 or area < w * h * 0.13:
                continue
            mask = (labels[y : y + h, x : x + w] == label).astype("uint8") * 255
            if max(w, h) > 160:
                mask = cv2.resize(
                    mask, (max(1, round(w * 160 / max(w, h))), max(1, round(h * 160 / max(w, h))))
                )
            digest = sha256(mask.tobytes()).digest()
            if digest in seen:
                continue
            slot = len(seen) % 10
            seen.add(digest)
            groups[slot + 1 if slot <= 1 else 0].append(mask)
        if not all(groups):
            raise ValueError("Fetch the complete training split first")
        train.append(groups[0])
        dev.append(groups[1])
        audit.append(groups[2])
    return train, dev, audit


class Detector(nn.Module):
    def __init__(self, pretrained=True):
        super().__init__()
        weights = MobileNet_V3_Small_Weights.IMAGENET1K_V1 if pretrained else None
        base = mobilenet_v3_small(weights=weights).features
        self.low, self.mid, self.high = base[:2], base[2:4], base[4:9]
        self.context = nn.Sequential(
            base[9:11], nn.Conv2d(96, 32, 1, bias=False), nn.BatchNorm2d(32), nn.ReLU()
        )
        self.head = nn.Sequential(
            nn.Conv2d(16 + 24 + 48 + 32, 48, 3, padding=1, bias=False),
            nn.BatchNorm2d(48),
            nn.ReLU(),
            nn.Conv2d(48, 32, 3, padding=1, bias=False),
            nn.BatchNorm2d(32),
            nn.ReLU(),
            nn.Conv2d(32, 1 + len(CLASSES), 1),
        )
        for name, values in (("mean", [0.485, 0.456, 0.406]), ("std", [0.229, 0.224, 0.225])):
            self.register_buffer(name, torch.tensor(values).view(1, 3, 1, 1))

    def features(self, image):
        normalized = (image - self.mean) / self.std
        a = self.low(normalized)
        b = self.mid(a)
        c = self.high(b)
        combined = torch.cat(
            (
                a,
                F.interpolate(b, scale_factor=2),
                F.interpolate(c, scale_factor=4),
                F.interpolate(self.context(c), scale_factor=8),
            ),
            1,
        )
        return normalized, a, combined

    def forward(self, image):
        return self.head(self.features(image)[-1])


def illustration_crops(split: str) -> list[np.ndarray]:
    # No image-directory argument: only these versioned, AI-made app illustrations.
    root = ROOT.parents[1] / "web/src/assets/photos"
    if split == "train":
        paths = ["row/house-number", "row/subway", "row/boarding-pass", "row/car-plate", "row/ferry-tickets"]
    elif split == "dev":
        paths = ["pass-fixed", "row/city-selfie"]
    elif split == "audit":
        paths = ["row/window-skyline", "row/fountain"]
    else:
        raise ValueError("Unexpected background split")
    result = [
        np.array(Image.open(root / (name + ".webp")).convert("RGB").resize((512, 512))) for name in paths
    ]
    if split == "train":
        # Use just the right side of the illustration. The unlabelled
        # sign on the left must not teach the model to ignore signs.
        with Image.open(root / "porch-fixed.webp") as im:
            view = im.crop((int(0.41 * im.width), 0, im.width, im.height))
            result.append(np.array(view.convert("RGB").resize((512, 512))))
    return result


def scene(objects: GROUPS, backgrounds: list[np.ndarray], rng: np.random.Generator):
    rand = rng.integers
    if rng.random() < 0.72:
        edge = int(rand(190, 513))
        x, y = rand(513 - edge, size=2)
        canvas = cv2.resize(backgrounds[rand(len(backgrounds))][y : y + edge, x : x + edge], (SIZE, SIZE))
        if rand(2):
            canvas = cv2.flip(canvas, 1)
        canvas = cv2.convertScaleAbs(canvas, alpha=rng.uniform(0.55, 1.35), beta=int(rand(-28, 29)))
    else:
        canvas = cv2.resize(rand(25, 230, (5, 5, 3), dtype=np.uint8), (SIZE, SIZE))
        canvas = cv2.addWeighted(
            canvas, 0.2, cv2.cvtColor(cv2.cvtColor(canvas, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB), 0.8, 0
        )
    target = np.zeros((SIZE, SIZE), np.uint8)
    for _ in range(rand(0, 10)):
        x, y, w, h = map(int, rand(220, size=4))
        colour = tuple(map(int, rand(20, 230, size=3)))
        cv2.rectangle(canvas, (x, y), (x + w, y + h), colour, int(rng.choice([-1, 1, 3])))
    # A row of out-of-focus lights, or a window grid, should not look like
    # a lettered sign or traffic signal.
    if rand(3) == 0:
        x, y = map(int, rand(14, 202, size=2))
        dx, dy = int(rand(5, 19)), int(rand(-2, 3))
        for i in range(int(rand(4, 15))):
            c = int(rand(140, 236))
            cv2.circle(
                canvas,
                (x + i * dx, y + i * dy + int(rand(-3, 4))),
                int(rand(2, 6)),
                (c + 15, c, c - 80),
                -1,
                cv2.LINE_AA,
            )
    if rand(4) == 0:
        x, y = map(int, rand(120, size=2))
        dx = int(rand(9, 27))
        for row in range(5):
            for col in range(6):
                pos = (x + dx * col, y + dx * row)
                c = int(rand(22, 172))
                cv2.rectangle(canvas, pos, (pos[0] + dx - 5, pos[1] + dx - 4), (c, c, c + 6), -1)
    for kind in rng.choice(len(objects), size=int(rand(1, 5)) if rng.random() > 0.18 else 0, replace=False):
        mask = objects[kind][rand(len(objects[kind]))]
        h, w = mask.shape
        side = int(rand(22, 134))
        w, h = [int(np.clip(n / max(h, w) * side * rng.uniform(0.68, 1.38), 8, 150)) for n in (w, h)]
        if kind == 3 and rng.random() < 0.6:
            # Include narrow direction boards. Compress only the silhouette,
            # then typeset on that surface at the new aspect ratio.
            w = int(rand(48, 164))
            h = max(9, int(w * rng.uniform(0.14, 0.46)))
        mask = cv2.resize(mask, (w, h))
        if rand(2):
            mask = cv2.flip(mask, 1)
        base = rand(24, 202, 3)
        if kind == 3 and rng.random() < 0.7:
            base = np.array(
                rng.choice(
                    [
                        [9, 72, 65],
                        [40, 120, 80],
                        [38, 89, 161],
                        [183, 67, 48],
                        [200, 187, 112],
                        [202, 203, 195],
                    ]
                )
            )
        if kind == 4:
            base = base // 3
        surface = np.broadcast_to(base, (h, w, 3)).copy().astype(np.uint8)
        dark = tuple(map(int, base // 2))
        accent = tuple(map(int, rand(35, 190, 3)))
        if kind == 0:
            # Hinged lid, vertical ribs, hauler's plate, wheels.
            cv2.rectangle(surface, (0, 0), (w, h // 7), accent, -1)
            cv2.line(surface, (0, h // 7), (w, h // 7), dark, 2)
            for rib in [w // 8, 7 * w // 8]:
                cv2.line(surface, (rib, h // 6), (rib, h), dark, max(1, w // 24))
                cv2.circle(surface, (rib, h - 1), w // 9, (35, 34, 33), -1)
            cv2.rectangle(surface, (w // 3, h // 3), (w * 2 // 3, h // 2), (207, 210, 196), -1)
        if kind == 1:
            # Slot or flap, number strip and a flag on the side.
            cv2.rectangle(surface, (w // 7, h // 5), (6 * w // 7, 3 * h // 10), dark, -1)
            cv2.line(surface, (w // 6, h // 2), (2 * w // 3, h // 2), (219, 216, 215), max(1, h // 14))
            if rand(2):
                cv2.rectangle(surface, (4 * w // 5, h // 4), (w, h // 2), (188, 54, 45), -1)
        if kind == 2:
            # Metal column, meter window and payment reader.
            surface[:] = base.mean() * 0.6 + 60
            cv2.ellipse(surface, (w // 2, h // 5), (w // 3, h // 6), 0, 0, 360, dark, -1)
            cv2.line(surface, (w // 4, h // 5), (w * 3 // 4, h // 5), accent, max(1, h // 18))
            cv2.circle(surface, (w // 2, h * 2 // 5), max(1, w // 9), dark, -1)
        if kind == 3:
            if rand(3):
                cv2.rectangle(surface, (1, 1), (w - 2, h - 2), (219, 222, 215), 1)
            text = "".join(rng.choice(list("ABCDEFXZT7059"), size=rand(2, 10)))
            scale = min((w - 4) / (22 * len(text)), h / 38)
            cv2.putText(
                surface,
                text,
                (max(2, int(w / 2 - scale * 10 * len(text))), int(h / 2 + 10 * scale)),
                cv2.FONT_HERSHEY_SIMPLEX,
                scale,
                (235, 236, 230) if base.mean() < 128 else (34, 38, 32),
                int(rand(1, 3)),
                cv2.LINE_AA,
            )
        if kind == 4:
            for i, colour in enumerate(((220, 66, 46), (218, 165, 68), (49, 165, 80))):
                cv2.circle(surface, (w // 2, h * (i * 2 + 1) // 6), max(1, min(w // 3, h // 7)), colour, -1)
        # Vary the lighting, finish, view angle and sharpness independently
        # of the class. The same transform is applied to paint and SAM mask.
        shade = np.linspace(*rng.uniform(0.66, 1.24, size=2), w).reshape(1, w, 1)
        if rand(2):
            shade = shade * np.linspace(*rng.uniform(0.7, 1.22, size=2), h).reshape(h, 1, 1)
        surface = np.clip(surface * shade + rng.normal(0, rng.uniform(1, 8), (h, w, 1)), 0, 255).astype(
            np.uint8
        )
        if rand(4):
            angle = (19 if kind == 3 else 8) * rng.uniform(-1, 1)
            matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
            matrix[0, 1] += rng.uniform(-0.16, 0.16)
            pts = np.array([[0, 0], [w, 0], [0, h], [w, h]]) @ matrix[:, :2].T
            matrix[:, 2] = -pts.min(axis=0)
            w, h = (int(value) for value in np.ceil(np.ptp(pts, axis=0)))
            surface = cv2.warpAffine(surface, matrix, (w, h), borderMode=cv2.BORDER_REPLICATE)
            mask = cv2.warpAffine(mask, matrix, (w, h))
        x, y = int(rand(SIZE - w)), int(rand(SIZE - h))
        if (target[y : y + h, x : x + w] > 0).mean() > 0.05:
            continue
        if kind in (1, 2, 3, 4) and rand(3):
            cv2.line(canvas, (x + w // 2, y + h // 2), (x + w // 2, SIZE), (94, 96, 98), int(rand(1, 5)))
        part = canvas[y : y + h, x : x + w]
        alpha = mask[:, :, None] / 255.0
        if rand(4) == 0:
            # A few low-contrast surfaces in shade.
            alpha *= rng.uniform(0.65, 0.94)
        part[:] = surface * alpha + part * (1 - alpha)
        target[y : y + h, x : x + w][mask > 127] = kind + 1
    if rand(2):
        edge = int(rand(146, 250))
        canvas = cv2.resize(cv2.resize(canvas, (edge, edge)), (SIZE, SIZE))
    return canvas, cv2.resize(target, (SIZE // 4, SIZE // 4), interpolation=cv2.INTER_NEAREST)


def batch(objects, backgrounds, rng, count, device):
    x, y = zip(*(scene(objects, backgrounds, rng) for _ in range(count)))
    return (
        torch.from_numpy(np.stack(x)).to(device).permute(0, 3, 1, 2).contiguous().float() / 255,
        torch.from_numpy(np.stack(y)).to(device).long(),
    )


def export(model, path):
    path.parent.mkdir(exist_ok=True, parents=True)
    torch.onnx.export(
        nn.Sequential(model.cpu().eval(), nn.Softmax(1)).eval(),
        torch.zeros(1, 3, SIZE, SIZE),
        str(path),
        opset_version=17,
        input_names=["image"],
        output_names=["masks"],
        dynamo=False,
    )


@torch.no_grad()
def evaluate(model, dev, backgrounds, device):
    model.eval()
    rng = np.random.default_rng(28545)
    matrix = np.zeros((6, 6), dtype=np.int64)
    for _ in range(12):
        x, y = batch(dev, backgrounds, rng, 12, device)
        p = model(x).argmax(1)
        matrix += np.bincount((6 * y + p).flatten().cpu().numpy(), minlength=36).reshape(6, 6)
    tp = matrix.diagonal()
    iou = tp / np.maximum(1, matrix.sum(0) + matrix.sum(1) - tp)
    return iou[1:]


def train(steps, device, path):
    torch.manual_seed(92426)
    torch.set_num_threads(4)
    rng = np.random.default_rng(92426)
    train, dev, _ = masks(ROOT)
    backgrounds = illustration_crops("train")
    held_out = illustration_crops("dev")
    print("Train and validation masks by class", list(map(len, train)), list(map(len, dev)), flush=True)
    model = Detector().to(device)
    optim = torch.optim.AdamW(
        [
            {"params": list(model.low.parameters()) + list(model.mid.parameters()), "lr": 0.00018},
            {"params": list(model.high.parameters()) + list(model.context.parameters()), "lr": 0.0004},
            {"params": model.head.parameters(), "lr": 0.0025},
        ],
        weight_decay=0.005,
    )
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optim, steps)
    weights = torch.tensor([1.0, 3.0, 3.0, 5.0, 2.0, 5.0], device=device)
    best = -1
    for step in range(1, steps + 1):
        model.train()
        x, y = batch(train, backgrounds, rng, 12, device)
        optim.zero_grad(set_to_none=True)
        loss = F.cross_entropy(model(x).permute(0, 2, 3, 1).reshape(-1, 6), y.reshape(-1), weight=weights)
        loss.backward()
        optim.step()
        schedule.step()
        if step % 100 == 0 or step == steps:
            iou = evaluate(model, dev, held_out, device)
            print(step, "synthetic mask IoU", iou.round(3), "mean", round(iou.mean(), 3), flush=True)
            if iou.mean() > best:
                best = iou.mean()
                torch.save(model.state_dict(), path.with_suffix(".pt"))
    model.load_state_dict(torch.load(path.with_suffix(".pt"), map_location=device, weights_only=True))
    export(model, path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--steps", type=int, default=6000)
    parser.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu")
    parser.add_argument("--output", type=Path, default=ROOT.parents[1] / "out/town.onnx")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    train(args.steps, args.device, args.output)
