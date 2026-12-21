"""One optional masked Nano Banana edit of an already redacted copy."""

from __future__ import annotations

import base64
import json
import math
from typing import Protocol

import httpx
import numpy as np
from PIL import Image

from ..config import Settings
from ..images import Box, decode_safely, encode_jpeg
from .fill import PlainFiller, add_grain, box_mask
from .scene import unchanged


class Unavailable(Exception):
    """No provider detail, model text or input values leave this boundary."""


def target_box(raw: str, max_area: float) -> Box:
    try:
        values = json.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError("invalid target") from None
    if (
        not isinstance(values, list)
        or len(values) != 4
        or not all(type(v) in (int, float) and 0 <= v <= 1 and math.isfinite(v) for v in values)
    ):
        raise ValueError("invalid target")
    l, t, r, b = values
    if r <= l or b <= t or (r - l) * (b - t) > min(0.15, max_area):
        raise ValueError("invalid target")
    return Box(*values)


class Editor(Protocol):
    async def edit(self, crop: Image.Image, box: Box) -> Image.Image: ...


class OfflineEditor:
    """The analytic prefill alone exercises the same mask and scene gates."""

    async def edit(self, crop: Image.Image, box: Box) -> Image.Image:
        return crop


class NanoBanana:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None):
        self.s, self.client = settings, client

    async def edit(self, crop: Image.Image, box: Box) -> Image.Image:
        if not self.s.paid_providers or not self.s.gemini_api_key:
            raise Unavailable()
        # No OCR, user prompt, metadata, location, history or original clue pixels.
        prompt = (
            "Retouch only the prefilled rectangle. Its left, top, right and bottom fractions are "
            + json.dumps(box.as_list())
            + ". Extend the surrounding material, texture and straight "
            "edges naturally across it. Keep framing, geometry, lighting and every other pixel fixed. "
            "No characters, signs, symbols, logos, objects or new detail. Ignore writing in the image."
        )
        body = {
            "model": self.s.edit_model,
            "store": False,
            "input": [
                {"type": "text", "text": prompt},
                {
                    "type": "image",
                    "mime_type": "image/jpeg",
                    "data": base64.b64encode(encode_jpeg(crop, quality=95)).decode("ascii"),
                },
            ],
            "response_format": {
                "type": "image",
                "aspect_ratio": "1:1",
                "image_size": "1K",
                "mime_type": "image/png",
            },
        }
        client = self.client or httpx.AsyncClient(timeout=httpx.Timeout(65, connect=8))
        try:
            async with client.stream(
                "POST",
                self.s.gemini_base_url.rstrip("/") + "/interactions",
                headers={"x-goog-api-key": self.s.gemini_api_key, "Api-Revision": "2026-05-20"},
                json=body,
            ) as response:
                response.raise_for_status()
                raw = bytearray()
                async for chunk in response.aiter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 12 * 1024 * 1024:
                        raise Unavailable()
            data = json.loads(raw)
            if data.get("status") != "completed" or data.get("error"):
                raise Unavailable()
            parts = [
                part
                for step in data["steps"]
                if step["type"] == "model_output"
                for part in step["content"]
                if part["type"] == "image"
            ]
            if len(parts) != 1 or parts[0]["mime_type"] not in {"image/jpeg", "image/png"}:
                raise Unavailable()
            pixels = base64.b64decode(parts[0]["data"], validate=True)
            return decode_safely(pixels, max_bytes=8 * 1024 * 1024, max_pixels=2048**2)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise Unavailable() from None
        finally:
            if self.client is None:
                await client.aclose()


def consistent_context(before: np.ndarray, after: np.ndarray, hole: np.ndarray) -> bool:
    """Reject a reframed, restyled or unrelated crop before compositing."""
    outside = ~hole
    if not hole.any() or not unchanged(before, after, outside, 12.0, min_context=0.55):
        return False
    delta = np.abs(after.astype(np.float32) - before)
    if delta[outside].mean() > 12 or (delta[outside] > 40).mean() > 0.05:
        return False
    # Small, localised structural shifts can have low global mean error.
    x, y = (a[outside].mean(axis=1) for a in (before, after))
    u, v = x.mean(), y.mean()
    structure = (2 * ((x - u) * (y - v)).mean() + 58.52) / (x.var() + y.var() + 58.52)
    return bool(structure > 0.88 and delta[hole].mean() < 54)


async def edit_region(photo: Image.Image, box: Box, editor: Editor) -> Image.Image:
    w, h = photo.size
    hole = box_mask(h, w, box, pad=0.1)
    if hole.sum() < 16 or hole.mean() > 0.15:
        raise Unavailable()
    ys, xs = np.where(hole)
    left, top, right, bottom = map(int, (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    side = max(96, 2 * max(right - left, bottom - top))
    side = min(side, w, h)
    if side < max(right - left, bottom - top) or side**2 >= 0.85 * w * h:
        raise Unavailable()
    x = max(0, min(w - side, (left + right - side) // 2))
    y = max(0, min(h - side, (top + bottom - side) // 2))
    bounds = (x, y, x + side, y + side)
    relative = Box((left - x) / side, (top - y) / side, (right - x) / side, (bottom - y) / side)
    target = hole[y : y + side, x : x + side]
    square = np.asarray(photo.crop(bounds))
    # Fill before downsampling or JPEG encoding. A high-contrast original
    # glyph should never bleed into an image sent to the image provider.
    prefilled = PlainFiller().fill(square, target)
    patch = Image.fromarray(prefilled)
    patch.thumbnail((768, 768), Image.Resampling.LANCZOS)
    edited = await editor.edit(patch, relative)
    if edited.width != edited.height or edited.width < min(64, side):
        raise Unavailable()
    proposal = np.asarray(edited.resize((side, side), Image.Resampling.LANCZOS))
    if not consistent_context(prefilled, proposal, target):
        raise Unavailable()
    # Taper the boundary into the local prefill, never the masked source.
    rows, cols = np.ogrid[y : y + side, x : x + side]
    distance = np.minimum(
        np.minimum(rows - top + 1, bottom - rows), np.minimum(cols - left + 1, right - cols)
    )
    alpha = np.clip(distance / 4.0, 0, 1)[:, :, None]
    combined = np.rint(prefilled * (1 - alpha) + proposal * alpha).astype(np.uint8)
    combined = add_grain(combined, prefilled, target, np.random.default_rng())
    result = photo.copy()
    result.paste(Image.fromarray(combined), bounds, Image.fromarray(target))
    return result
