"""Photo privacy checker API.

POST /api/analyze   upload a photo, get metadata leaks, AI found clues, risk score
POST /api/sanitize  upload a photo plus boxes, get back a cleaned JPEG
GET  /health
"""
from __future__ import annotations

import io
import json
import os

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError

from . import metadata, redact, risk

app = FastAPI(title="Photo Privacy Checker")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_BYTES = 25 * 1024 * 1024


async def _load(file: UploadFile) -> Image.Image:
    raw = await file.read()
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "Image too large (25 MB max)")
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (UnidentifiedImageError, OSError):
        raise HTTPException(400, "Not a readable image")
    return img


@app.get("/health")
def health():
    return {"ok": True, "ai": bool(os.getenv("ANTHROPIC_API_KEY")) or os.getenv("PRIVACY_MOCK") == "1"}


@app.post("/api/analyze")
async def analyze(file: UploadFile = File(...), use_ai: bool = Form(True)):
    img = await _load(file)
    meta = metadata.scan_metadata(img)
    vision = None
    if use_ai:
        clean = metadata.strip_metadata(img)
        if os.getenv("PRIVACY_MOCK") == "1":
            from .mock import mock_analyze
            vision = mock_analyze(clean)
        else:
            from .vision import analyze_image
            try:
                vision = analyze_image(clean)
            except Exception as e:  # surface model errors to the frontend
                vision = {"error": str(e)[:300], "clues": [], "guess": None}
    return {
        "width": img.size[0],
        "height": img.size[1],
        "metadata": meta,
        "vision": vision,
        "risk": risk.score(meta, vision),
    }


@app.post("/api/sanitize")
async def sanitize(
    file: UploadFile = File(...),
    boxes: str = Form("[]", description='JSON list of [x1,y1,x2,y2] in original pixels'),
    method: str = Form("blur"),
    strength: int = Form(25),
):
    img = await _load(file)
    try:
        box_list = json.loads(boxes)
        assert isinstance(box_list, list)
        box_list = [[int(v) for v in b][:4] for b in box_list]
    except Exception:
        raise HTTPException(400, "boxes must be a JSON list of [x1,y1,x2,y2]")
    if method not in ("blur", "pixelate", "blackout"):
        raise HTTPException(400, "method must be blur, pixelate, or blackout")
    clean = metadata.strip_metadata(img)
    edited = redact.redact(clean, box_list, method=method, strength=strength)
    return Response(metadata.encode(edited), media_type="image/jpeg",
                    headers={"Content-Disposition": 'attachment; filename="cleaned.jpg"'})
