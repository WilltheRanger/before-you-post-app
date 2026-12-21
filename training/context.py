"""Combine the SAM 3 shape model with a frozen, image-wide visual encoder."""

from pathlib import Path
from tempfile import TemporaryDirectory

import torch
from encoder import Encoder, Recognition
from pack_weights import pack
from torch import nn
from torch.nn import functional as F
from town import SIZE, Detector
from weak import UNKNOWN


def conv(channels, outputs, kernel=3):
    return nn.Sequential(
        nn.Conv2d(channels, outputs, kernel, padding=kernel // 2, bias=False),
        nn.BatchNorm2d(outputs),
        nn.ReLU(inplace=True),
    )


class Fusion(nn.Module):
    """Retain separate local and contextual predictions for the phone's agreement check."""

    def __init__(self):
        super().__init__()
        self.local = Detector(pretrained=False)
        self.context = nn.Sequential(
            nn.BatchNorm2d(768),
            nn.Dropout2d(0.20),
            conv(768, 128, 1),
            nn.Dropout2d(0.15),
            conv(128, 64, 1),
        )
        self.patch = nn.Conv2d(64, 6, 1)
        self.global_head = nn.Sequential(nn.BatchNorm1d(384), nn.Dropout(0.35), nn.Linear(384, 5))
        self.merge = nn.Sequential(conv(64 + 32 + 16 + 3, 64), conv(64, 48), conv(48, 32))
        self.classes = nn.Conv2d(32, 6, 1)

    def forward(self, image, features, cls):
        normalized, contours, local = self.local.features(image)
        detail = self.local.head[:-1](local)
        base = self.local.head[-1](detail)
        context = F.interpolate(self.context(features), (64, 64), mode="bilinear", align_corners=False)
        edges = self.merge(torch.cat([context, detail, contours, F.avg_pool2d(normalized, 4)], 1))
        patches = self.patch(context)
        masks = self.classes(edges) + 0.24 * base + 0.45 * patches
        return masks, self.global_head(cls), patches, base


class Town(nn.Module):
    def __init__(self, folder: Path, grid: int):
        super().__init__()
        self.folder = folder
        self.encoder = Encoder(folder, grid)
        self.head = Fusion()

    def forward(self, image):
        features, cls = self.encoder(image.to(self.encoder.mean.dtype))
        return self.head(image, features.float().contiguous(), cls.float().contiguous())


def objective(outputs, y, ids, weights, *, weak=False):
    """Balance small foregrounds. In refinement, ignore uncertain box edges."""
    pred, scene, patch, base = outputs
    if weak:
        certainty = (y < UNKNOWN).float() + 0.40 * (y > UNKNOWN).float()
        y = y % UNKNOWN
    truth = (y[:, None] == ids[None, :, None, None]).float()
    counts = truth.sum((2, 3))
    factor = ((88 if weak else 100) / counts.clamp_min(1)).sqrt()
    factor = factor.clamp(0.7, 2.8) if weak else factor.clamp(0.72, 2.5)
    weight = 1 + ((weights[None, 1:] * factor - 1)[:, :, None, None] * truth).sum(1)
    if weak:
        weight = weight * certainty

    def cross_entropy(logits):
        flat = logits.permute(0, 2, 3, 1).reshape(-1, 6)
        values = F.cross_entropy(flat, y.flatten(), reduction="none")
        return (values * weight.flatten()).sum() / weight.sum().clamp_min(1)

    p = pred.softmax(1)[:, 1:].contiguous()
    if weak:
        tp = (truth * p * certainty[:, None]).sum((2, 3))
        total = ((truth + p) * certainty[:, None]).sum((2, 3))
    else:
        tp = (truth * p).sum((2, 3))
        total = counts + p.sum((2, 3))
    dice = (2 * tp + 1) / (total + 1)
    active = (counts >= 5).float()
    overlap = ((1 - dice) * active).sum() / active.sum().clamp_min(1)
    presence = F.binary_cross_entropy_with_logits(scene, (counts >= 3).float())
    if weak:
        # Penalize a small number of highly confident false detections, even
        # when most pixels of a comparison frame are classified correctly.
        empty = (counts.sum(1) == 0).float()
        stress = ((p * certainty[:, None]).flatten(1).topk(12, 1).values ** 2).mean(1)
        false = (stress * empty).sum() / empty.sum().clamp_min(1)
        return (
            cross_entropy(pred)
            + 0.16 * overlap
            + 0.09 * presence
            + 0.14 * cross_entropy(patch)
            + 0.08 * cross_entropy(base)
            + 0.055 * false
        )
    return (
        cross_entropy(pred)
        + 0.14 * overlap
        + 0.12 * presence
        + 0.17 * cross_entropy(patch)
        + 0.075 * cross_entropy(base)
    )


def margin(outputs, y, ids):
    """Train robust peaks for genuine objects and suppress isolated peaks in empty frames."""
    mask, cls, patch, _ = outputs
    label = (y % UNKNOWN)[:, None] == ids[None, :, None, None]
    truth = label.float()
    counts = truth.sum((2, 3))
    strong = ((y[:, None] < UNKNOWN) & label).float().sum((2, 3))
    reliable = (strong >= 6).float() + 0.25 * ((strong < 6) & (counts >= 6)).float()

    def top(p):
        return p.flatten(2).topk(5, dim=2).values.mean(2)

    pixels = 0.72 * mask.softmax(1)[:, 1:] + 0.28 * patch.softmax(1)[:, 1:]
    positive = top(pixels * truth)
    conf = 0.90 * positive + 0.10 * cls.sigmoid()
    penalty = ((1 - conf) ** 2 * reliable).sum() / reliable.sum().clamp_min(1)
    empty = (counts.sum(1) == 0).float()
    neg = top(pixels * (y[:, None] != UNKNOWN).float()).amax(1)
    rare = (F.relu(neg - 0.58) ** 2 * empty).sum() / empty.sum().clamp_min(1)
    return 0.095 * penalty + 0.20 * rare


def rank_margin(outputs, y, ids):
    """Use the phone score at strong labels only. Uncertain boxes never count as empty."""
    main, scene, patch, _ = outputs
    truth = (y[:, None] == ids[None, :, None, None]).float()
    n = truth.flatten(2).sum(2)
    m = main.softmax(1)[:, 1:].contiguous()
    p = patch.softmax(1)[:, 1:].contiguous()

    def score(a, b):
        def peak(x):
            return x.flatten(2).topk(4, 2).values.mean(2)

        return 0.70 * peak(a) + 0.20 * peak(b) + 0.10 * scene.sigmoid()

    good = score(m * truth, p * truth)
    bad = score(m, p).amax(1)
    positive = (n >= 5).float()
    empty = (y.flatten(1).amax(1) == 0).float()

    def avg(a, mask):
        return (a * mask).sum() / mask.sum().clamp_min(1)

    pos = avg(F.relu(0.97 - good) ** 2, positive)
    neg = avg(F.relu(bad - 0.48) ** 2, empty)
    return 0.21 * pos + 0.24 * neg


class Phone(nn.Module):
    def __init__(self, model):
        super().__init__()
        self.m = model
        self.recognition = Recognition(model.folder)

    def forward(self, image):
        features, cls = self.m.encoder(image)
        masks, scene, patch, local = self.m.head(image, features, cls)
        hints = self.recognition(features, cls)
        return masks.softmax(1), scene.sigmoid(), patch.softmax(1), local.softmax(1), hints


def export(model, destination: Path):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as folder:
        raw = Path(folder) / "weights.onnx"
        torch.onnx.export(
            Phone(model.float().cpu()).eval(),
            torch.zeros(1, 3, SIZE, SIZE),
            raw,
            input_names=["image"],
            output_names=["masks", "scene", "patch", "local", "recognition"],
            opset_version=17,
            dynamo=False,
        )
        pack(raw, destination)
