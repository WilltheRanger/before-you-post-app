"""Find visual geolocation clues with a vision model.

The model plays the attacker: it lists every clue that helps pin down where the
photo was taken (signs, plates, landmarks, storefronts, vegetation, road
markings) with pixel bounding boxes, then makes its best location guess.
"""
from __future__ import annotations

import base64
import io
import math
import os
from typing import Literal

from PIL import Image
from pydantic import BaseModel, Field

MODEL = os.getenv("PRIVACY_MODEL", "claude-opus-5-5")
EFFORT = os.getenv("PRIVACY_EFFORT", "medium")

# High resolution tier limits for the vision model.
MAX_EDGE = 2576
MAX_TOKENS = 4784

ClueType = Literal[
    "text_sign", "license_plate", "landmark", "storefront_brand", "street_furniture",
    "road_marking", "architecture", "vegetation", "terrain", "vehicle", "flag_symbol",
    "house_number", "person_face", "document_screen", "reflection", "other",
]


class Clue(BaseModel):
    type: ClueType
    description: str = Field(description="What the clue is and what it reveals about location")
    reveals: Literal["country", "region", "city", "neighborhood", "exact_address"]
    x1: int
    y1: int
    x2: int
    y2: int
    importance: int = Field(description="1 (weak hint) to 5 (gives location away)")


class LocationGuess(BaseModel):
    place: str = Field(description="Most specific place name you can give")
    country: str
    lat: float
    lon: float
    confidence: Literal["low", "medium", "high"]
    reasoning: str


class VisionReport(BaseModel):
    clues: list[Clue]
    guess: LocationGuess


SYSTEM = (
    "You are a privacy auditor for a tool that protects people from being located "
    "through photos they post online. Act like a skilled geolocation analyst so the "
    "user can see what an attacker would see. List every visual clue that narrows "
    "down where the photo was taken, with a tight bounding box in absolute pixel "
    "coordinates of the image as you receive it (origin top left). Include faces and "
    "screens only as privacy risks, never identify people. Then give your best guess "
    "of the location with coordinates."
)


def resized_size(width: int, height: int, max_edge: int = MAX_EDGE, max_tokens: int = MAX_TOKENS):
    def fits(w, h):
        return (math.ceil(w / 28) * 28 <= max_edge and math.ceil(h / 28) * 28 <= max_edge
                and math.ceil(w / 28) * math.ceil(h / 28) <= max_tokens)
    if fits(width, height):
        return width, height
    if height > width:
        h, w = resized_size(height, width, max_edge, max_tokens)
        return w, h
    aspect = width / height
    lo, hi = 1, width
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if fits(mid, max(round(mid / aspect), 1)):
            lo = mid
        else:
            hi = mid
    return lo, max(round(lo / aspect), 1)


def _prepare(img: Image.Image) -> tuple[str, float, float]:
    """Resize to what the model sees so returned boxes map back exactly."""
    w, h = resized_size(*img.size)
    small = img.convert("RGB").resize((w, h), Image.LANCZOS) if (w, h) != img.size else img.convert("RGB")
    buf = io.BytesIO()
    small.save(buf, format="JPEG", quality=90)
    return base64.standard_b64encode(buf.getvalue()).decode(), img.size[0] / w, img.size[1] / h


def analyze_image(img: Image.Image, client=None) -> dict:
    """Run the attacker model on an image (metadata already stripped)."""
    import anthropic

    client = client or anthropic.Anthropic()
    data, sx, sy = _prepare(img)
    resp = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        thinking={"type": "adaptive"},
        output_config={"effort": EFFORT},
        system=SYSTEM,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}},
                {"type": "text", "text": "Audit this photo for location leaks."},
            ],
        }],
        output_format=VisionReport,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        return {"error": "model_declined", "clues": [], "guess": None}

    report: VisionReport = resp.parsed_output
    W, H = img.size
    clues = []
    for i, c in enumerate(report.clues):
        box = [
            max(0, min(W, round(c.x1 * sx))), max(0, min(H, round(c.y1 * sy))),
            max(0, min(W, round(c.x2 * sx))), max(0, min(H, round(c.y2 * sy))),
        ]
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        d = c.model_dump(exclude={"x1", "y1", "x2", "y2"})
        d.update(id=f"c{i}", box=box)
        clues.append(d)
    return {"clues": clues, "guess": report.guess.model_dump(), "model": resp.model}


def guess_location(img: Image.Image, client=None) -> dict | None:
    """Attacker only: best guess lat/lon. Used by the benchmark."""
    out = analyze_image(img, client)
    return out.get("guess")
