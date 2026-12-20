"""Edit photos to hide clues: blur, pixelate, or block out regions."""
from __future__ import annotations

from typing import Literal

from PIL import Image, ImageDraw, ImageFilter

Method = Literal["blur", "pixelate", "blackout"]


def _pad(box, W, H, pad):
    x1, y1, x2, y2 = box
    pw, ph = int((x2 - x1) * pad), int((y2 - y1) * pad)
    return max(0, x1 - pw), max(0, y1 - ph), min(W, x2 + pw), min(H, y2 + ph)


def redact(img: Image.Image, boxes: list[list[int]], method: Method = "blur",
           strength: int = 25, pad: float = 0.08) -> Image.Image:
    out = img.convert("RGB").copy()
    W, H = out.size
    for b in boxes:
        x1, y1, x2, y2 = _pad(b, W, H, pad)
        if x2 <= x1 or y2 <= y1:
            continue
        region = out.crop((x1, y1, x2, y2))
        if method == "blur":
            radius = max(strength, (x2 - x1) // 6)
            region = region.filter(ImageFilter.GaussianBlur(radius))
        elif method == "pixelate":
            cell = max(8, min(x2 - x1, y2 - y1) // max(3, 40 - strength))
            small = region.resize((max(1, (x2 - x1) // cell), max(1, (y2 - y1) // cell)), Image.BILINEAR)
            region = small.resize(region.size, Image.NEAREST)
        elif method == "blackout":
            ImageDraw.Draw(out).rectangle((x1, y1, x2, y2), fill=(0, 0, 0))
            continue
        out.paste(region, (x1, y1))
    return out
