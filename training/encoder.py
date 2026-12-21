"""Frozen DINOv2-S/14 image features for the town segmenter.

Use the published tensor file directly. No remote code or external image
processing service runs during export or when a photo is checked.
"""

from hashlib import sha256
from pathlib import Path

import httpx
import torch
from safetensors.torch import load_file
from torch import nn
from torch.nn import functional as F

REVISION = "ed25f3a31f01632728cabb09d1542f84ab7b0056"
DIGEST = "ae1e99fcefd534ed978cdeb8326f08030c96e28b7a81ffcbc98a857c84d14be1"
WIDTH = 384


CLASSIFIER_DIGEST = "74d2e1e9e662cd2f614edb87866352fd956d0377f62ff2ba110e1e5e848b65b5"
CLASSIFIER = "https://dl.fbaipublicfiles.com/dinov2/dinov2_vits14/dinov2_vits14_linear_head.pth"


def checked(folder: Path, filename: str, url: str, digest: str):
    path = folder / filename
    folder.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Unexpected encoder digest")
        return path
    with httpx.stream("GET", url, follow_redirects=True, timeout=90) as response:
        response.raise_for_status()
        weights = response.read()
    if sha256(weights).hexdigest() != digest:
        raise ValueError("Unexpected encoder digest")
    path.write_bytes(weights)
    return path


def checkpoint(folder: Path):
    url = f"https://huggingface.co/facebook/dinov2-small/resolve/{REVISION}/model.safetensors"
    return checked(folder, "dinov2-small.safetensors", url, DIGEST)


class Recognition(nn.Module):
    """Category hints for lookalike objects. Never used as paint masks."""

    def __init__(self, folder: Path):
        super().__init__()
        path = checked(folder, "dinov2-small-head.pth", CLASSIFIER, CLASSIFIER_DIGEST)
        state = torch.load(path, map_location="cpu", weights_only=True)
        # ImageNet ashcan, mailbox, parking meter, street sign, traffic light.
        clues = [412, 637, 704, 919, 920]
        # Backpack, barrel, bookcase, carton, china cabinet, packet,
        # pencil box, flowerpot, rain barrel, shopping basket, vase.
        containers = [414, 427, 453, 478, 495, 692, 709, 738, 756, 790, 883]
        rows = clues + containers
        self.register_buffer("weight", state["weight"][rows])
        self.register_buffer("bias", state["bias"][rows])

    def forward(self, features, cls):
        tokens = features[:, :WIDTH]
        summary = torch.cat((cls, tokens.mean((2, 3))), 1)
        scene = F.linear(summary, self.weight, self.bias)
        # Apply the class-token part of the same projection at each patch.
        local = F.conv2d(tokens, self.weight[:, :WIDTH, None, None], self.bias)
        # Clip activation strength for the phone. This is not a posterior.
        score = (0.7 * local[:, :5] + 0.3 * scene[:, :5, None, None]) / 20
        # Only veto a bin where the *same* competing category wins in
        # the scene by a wide margin and at the individual patch.
        credible = (scene[:, 5:] >= 12) & (scene[:, 5:] >= scene[:, :1] + 5)
        overlap = credible[:, :, None, None] & (local[:, 5:] > local[:, :1])
        conflict = overlap.float().amax(1, keepdim=True)
        hints = torch.cat((score.clamp(0, 1), conflict), 1)
        return F.interpolate(hints, (64, 64), mode="bilinear", align_corners=False)


class Block(nn.Module):
    """One pre-normalized attention block, packing all heads into a single projection."""

    @torch.no_grad()
    def __init__(self, weights, index):
        super().__init__()
        self.norm1 = nn.LayerNorm(WIDTH, eps=1e-6)
        self.norm2 = nn.LayerNorm(WIDTH, eps=1e-6)
        self.qkv = nn.Linear(WIDTH, WIDTH * 3)
        self.proj = nn.Linear(WIDTH, WIDTH)
        self.ff1 = nn.Linear(WIDTH, 4 * WIDTH)
        self.ff2 = nn.Linear(4 * WIDTH, WIDTH)
        prefix = f"encoder.layer.{index}."
        for part in ("weight", "bias"):
            for layer, key in (
                (self.norm1, "norm1"),
                (self.norm2, "norm2"),
                (self.proj, "attention.output.dense"),
                (self.ff1, "mlp.fc1"),
                (self.ff2, "mlp.fc2"),
            ):
                getattr(layer, part).copy_(weights[f"{prefix}{key}.{part}"])
            qkv = [weights[f"{prefix}attention.attention.{key}.{part}"] for key in ("query", "key", "value")]
            getattr(self.qkv, part).copy_(torch.cat(qkv))
        self.register_buffer("a", weights[prefix + "layer_scale1.lambda1"])
        self.register_buffer("b", weights[prefix + "layer_scale2.lambda1"])

    def forward(self, x):
        batch, length, channels = x.shape
        qkv = self.qkv(self.norm1(x)).reshape(batch, length, 3, 6, 64)
        q, k, v = qkv.permute(2, 0, 3, 1, 4).unbind(0)
        attended = F.scaled_dot_product_attention(q, k, v)
        x = x + self.a * self.proj(attended.transpose(1, 2).reshape(batch, length, channels))
        return x + self.b * self.ff2(F.gelu(self.ff1(self.norm2(x))))


class Encoder(nn.Module):
    @torch.no_grad()
    def __init__(self, folder: Path, grid: int = 28):
        super().__init__()
        self.grid = grid
        weights = load_file(str(checkpoint(folder)))
        self.conv = nn.Conv2d(3, WIDTH, 14, stride=14)
        self.norm = nn.LayerNorm(WIDTH, eps=1e-6)
        for key in ("weight", "bias"):
            getattr(self.conv, key).copy_(weights[f"embeddings.patch_embeddings.projection.{key}"])
            getattr(self.norm, key).copy_(weights[f"layernorm.{key}"])
        self.blocks = nn.ModuleList([Block(weights, i) for i in range(12)])

        # Compute the fixed-size position table once. There is no bicubic
        # position interpolation in the phone graph.
        pos = weights["embeddings.position_embeddings"]
        patches = pos[:, 1:].reshape(1, 37, 37, WIDTH).permute(0, 3, 1, 2)
        loc = F.interpolate(patches, size=(grid, grid), mode="bicubic", align_corners=False)
        self.register_buffer("pos", loc.flatten(2).transpose(1, 2).contiguous())
        self.register_buffer("cls", pos[:, :1] + weights["embeddings.cls_token"])
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1))
        # Train the head on the same rounded features that the app will use.
        for layer in self.modules():
            if isinstance(layer, (nn.Linear, nn.Conv2d)):
                w = layer.weight
                dims = tuple(range(1, w.ndim))
                step = w.abs().amax(dims, keepdim=True).clamp_min(1e-8) / 127
                w.copy_((w / step).round().clamp(-127, 127) * step)
        self.eval().requires_grad_(False)

    def forward(self, image):
        length = self.grid * 14
        x = F.interpolate(
            (image - self.mean) / self.std, (length, length), mode="bilinear", align_corners=False
        )
        patches = self.conv(x).flatten(2).transpose(1, 2) + self.pos
        x = torch.cat([self.cls.expand(image.shape[0], -1, -1), patches], dim=1)
        for i, block in enumerate(self.blocks):
            x = block(x)
            if i == 7:
                detail = F.layer_norm(x[:, 1:], (WIDTH,), eps=1e-6)
        x = self.norm(x)
        fused = torch.cat([x[:, 1:], detail], dim=-1).transpose(1, 2)
        return fused.reshape(image.shape[0], 2 * WIDTH, self.grid, self.grid), x[:, 0]
