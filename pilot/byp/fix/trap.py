"""A bounded, location-independent GeoCLIP edit. No change to the scorer.

A candidate must reduce the most concentrated prediction and increase
entropy on BOTH JPEG encodings. It can still be located. The normal check
also runs GeoCLIP against the finished file and can veto the result.
"""

from __future__ import annotations

import asyncio
import io
import math
import os
import threading

import numpy as np
from PIL import Image, ImageChops, ImageFilter

from ..images import encode_jpeg, social_compress
from ..providers.base import AttackResult, Guess, Status

EPSILON = 7  # luma levels out of 255, before JPEG
Stats = list[tuple[float, float]]
EXTRA_ENCODINGS = ((720, 65), (1440, 85))


def encodings(jpeg: bytes, *, long_edge: int = 1080, quality: int = 75, verify: bool = False) -> list[bytes]:
    """Reserve two resize settings for the independent location check."""
    settings = [(long_edge, quality)]
    if verify:
        settings.extend(EXTRA_ENCODINGS)
    with Image.open(io.BytesIO(jpeg)) as photo:
        rgb = photo.convert("RGB")
        return [jpeg] + [social_compress(rgb, long_edge=size, quality=q) for size, q in settings]


def improves(before: Stats, after: Stats) -> bool:
    return len(before) == len(after) == 2 and all(
        all(map(math.isfinite, (p0, h0, p1, h1))) and 0 < p1 <= 0.9 * p0 and h1 >= h0
        for (p0, h0), (p1, h1) in zip(before, after)
    )


def detail_budget(image: Image.Image) -> np.ndarray:
    """Keep changes under a single luma step on flat sky and smooth walls."""
    w, h = image.size
    side = min(w, h)
    x, y = (w - side) // 2, (h - side) // 2
    grey = image.crop((x, y, x + side, y + side)).convert("L").resize((224, 224), Image.Resampling.BICUBIC)
    contrast = ImageChops.difference(grey, grey.filter(ImageFilter.BoxBlur(1.5)))
    texture = np.asarray(contrast.filter(ImageFilter.BoxBlur(2)), dtype=np.float32)
    limit = 1 + (EPSILON - 1) * np.clip((texture - 1) / 8, 0, 1)
    # CLIP's square ends *inside* most photos. Taper it to zero before
    # reaching the surrounding pixels to avoid a rectangular grain seam.
    axis = np.linspace(0, 1, 224, dtype=np.float32)
    u = np.minimum(1, np.minimum(axis, 1 - axis) / 0.12)
    edge = u * u * (3 - 2 * u)
    if w > side:
        limit *= edge[None, :]
    if h > side:
        limit *= edge[:, None]
    return np.asarray(Image.fromarray(limit).resize((side, side), Image.Resampling.BILINEAR))


def apply_delta(image: Image.Image, delta: np.ndarray, budget: np.ndarray | None = None) -> Image.Image:
    w, h = image.size
    side = min(w, h)
    y, x = (h - side) // 2, (w - side) // 2
    # Undo CLIP's centre crop. Interpolation can overshoot, so project last.
    expanded = Image.fromarray(delta).resize((side, side), Image.Resampling.BICUBIC)
    if budget is None:
        budget = detail_budget(image)
    shift = np.clip(np.asarray(expanded), -budget, budget).round().clip(-EPSILON, EPSILON).astype(np.int16)
    result = np.array(image)
    square = result[y : y + side, x : x + side]
    square[:] = (square + shift[:, :, None]).clip(0, 255)
    return Image.fromarray(result)


class GeoClipTrap:
    name = "geoclip"

    def __init__(self, model=None, device=None, *, steps=8, long_edge=1080, quality=75):
        import torch
        import torch.nn.functional as F

        if model is None:
            from geoclip import GeoCLIP

            model = GeoCLIP(clip_path=os.environ.get("BYP_CLIP_PATH"))
        self.device = device or (
            "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
        )
        self.model = model.eval().requires_grad_(False).to(self.device)
        self.steps = min(12, max(1, steps))
        self.long_edge, self.quality = long_edge, quality
        self._lock = threading.Lock()
        # Cache only public gallery embeddings. Never cache a user's features.
        with torch.no_grad():
            self.gallery = torch.cat(
                [F.normalize(model.location_encoder(chunk), dim=1) for chunk in model.gps_gallery.split(4096)]
            ).T.contiguous()

    def _pixels(self, files):
        import torch

        return torch.cat(
            [
                self.model.image_encoder.preprocess_image(Image.open(io.BytesIO(raw)).convert("RGB"))
                for raw in files
            ]
        ).to(self.device)

    def _logits(self, pixels):
        from torch.nn.functional import normalize

        features = normalize(self.model.image_encoder(pixels), dim=1)
        return self.model.logit_scale.exp() * (features @ self.gallery)

    def _views(self, jpeg, *, verify=False):
        return encodings(jpeg, long_edge=self.long_edge, quality=self.quality, verify=verify)

    def measure(self, files) -> Stats:
        import torch

        with torch.no_grad():
            log_p = self._logits(self._pixels(files)).log_softmax(dim=1)
            entropy = -(log_p.exp() * log_p).sum(dim=1)
            return list(zip(log_p.amax(dim=1).exp().tolist(), entropy.tolist()))

    def top_three(self, jpeg):
        import torch

        with torch.no_grad():
            logits = self._logits(self._pixels([jpeg]))
            if not torch.isfinite(logits).all().item():
                raise ValueError("invalid scores")
            ids = logits.softmax(dim=1).topk(3, dim=1).indices[0]
            return self.model.gps_gallery.index_select(0, ids).cpu()

    def protect(self, jpeg: bytes) -> bytes | None:
        import torch

        # Backpropagate through the frozen image encoder. Recompute the exact
        # decoded input at each iteration, approximating only the derivative
        # of resampling and JPEG quantisation by the identity.
        with self._lock, torch.enable_grad():
            image = Image.open(io.BytesIO(jpeg)).convert("RGB")
            budget = detail_budget(image)
            delta = np.zeros((224, 224), dtype=np.float32)
            baseline = self.measure(self._views(jpeg))
            best, best_ratio = None, 1.0
            candidate = jpeg
            for step in range(self.steps):
                pixels = self._pixels(self._views(candidate)).requires_grad_(True)
                log_p = self._logits(pixels).log_softmax(dim=1)
                # Penalise spikes as well as overall concentration. No input
                # location or desired false location enters the optimisation.
                loss = ((log_p.exp() * log_p).sum(dim=1) + (log_p * 3).logsumexp(dim=1) / 3).sum()
                (grad,) = torch.autograd.grad(loss, pixels)
                direction = grad.mean(dim=(0, 1))
                if not torch.isfinite(direction).all().item() or direction.abs().max().item() == 0:
                    break
                delta -= (2.5 if step < 4 else 1.25) * direction.sign().cpu().numpy()
                np.clip(delta, -EPSILON, EPSILON, out=delta)
                candidate = encode_jpeg(apply_delta(image, delta, budget), quality=95)
                stats = self.measure(self._views(candidate))
                if improves(baseline, stats):
                    ratio = max(a[0] / b[0] for a, b in zip(stats, baseline))
                    if ratio < best_ratio:
                        best, best_ratio = candidate, ratio
                    if best_ratio <= 0.55:
                        break
            return best

    def _attack(self, jpeg):
        with self._lock:
            return [
                Guess(float(lat), float(lon))
                for raw in self._views(jpeg, verify=True)
                for lat, lon in self.top_three(raw).tolist()
            ]

    async def attack(self, image_jpeg: bytes, *, ocr_texts: list[str]) -> AttackResult:
        try:
            guesses = await asyncio.to_thread(self._attack, image_jpeg)
        except Exception:  # noqa: BLE001 - convert any native model failure to an unknown result
            return AttackResult(status=Status.ERROR)
        return AttackResult(status=Status.OK, guesses=guesses)
