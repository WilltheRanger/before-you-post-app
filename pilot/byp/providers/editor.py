"""The fix loop's hands: the image model makes targeted edits to the regions
the planner picked.

The model gets the photo and a numbered list of boxes, each with what to do
(blank, swap, remove) and an optional far-away decoy style for swaps. It never
gets OCR or clue text, so a sign can't talk to it. Whatever it returns, only
the planned regions are pasted back into our copy (see ``composite`` in
``fix/edit_loop.py``), so nothing outside them can change.

Safety blocks, refusals (no image back), errors and a misaligned result come
back as BLOCKED, REFUSED or ERROR; the loop then stops editing.
"""

from __future__ import annotations

import base64
import io
import json
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
import numpy as np
from PIL import Image

from ..fix.fill import PlainFiller, box_mask
from ..fix.regions import Region
from ..fix.standins import draw_text
from ..images import Box, decode_safely
from .base import Status
from .gemini_flash import BLOCK_FINISH_REASONS, _looks_like_safety
from .planner import Decoy, EditStep

# Third-party price for one ~1-2K Nano Banana 3 edit (Dec 2026), rounded up.
# Check Google's pricing page.
EST_COST_PER_EDIT_USD = 0.06

KIND_WORDS = {
    "house_number": "a house number",
    "street_sign": "a street sign",
    "yard_sign": "a yard sign",
    "community_sign": "a neighbourhood or community sign",
    "business_name": "a shop or business sign",
    "license_plate": "a vehicle licence plate",
    "bin_hauler": "a bin or truck with a company name",
    "utility_tag": "a utility tag or meter label",
    "landmark": "a recognisable building or landmark",
    "boarding_pass": "a ticket or boarding pass",
    "map_or_address_text": "printed address or map text",
    "qr_code": "a QR code or barcode",
    "reflection": "a reflection",
    "skyline": "a skyline or distant hills",
    "other": "something that hints at the place",
}


@dataclass(frozen=True)
class Write:
    """Stand-in text this server made up, to go on a part that is already blank."""

    kind: str
    box: Box
    text: str


@dataclass
class EditResult:
    status: Status
    rgb: np.ndarray | None = None  # same size as the input
    detail: str = ""
    cost_usd: float = 0.0


class Editor(Protocol):
    name: str

    async def edit(self, rgb: np.ndarray, edits: list[EditStep], decoy: Decoy | None) -> EditResult: ...

    async def write(self, rgb: np.ndarray, writes: list[Write]) -> EditResult: ...


def _box_1000(step: EditStep | Write) -> str:
    b = step.box.clamp()
    return f"[{round(b.y0 * 1000)}, {round(b.x0 * 1000)}, {round(b.y1 * 1000)}, {round(b.x1 * 1000)}]"


def edit_prompt(edits: list[EditStep], decoy: Decoy | None) -> str:
    lines = [
        "Edit this personal photo so it no longer shows where it was taken.",
        (
            "Change ONLY the numbered areas below. Keep every other part of the photo exactly as it is: "
            "same framing, size, people, lighting, colours and grain. Do not crop, zoom or move anything."
        ),
        "Never add letters, numbers, names, logos, QR codes or anything readable.",
        (
            "Every edit must look like part of the original photo: match its light, angle, focus, noise and "
            "JPEG softness, with no seams or smudges."
        ),
        "Areas, as boxes [ymin, xmin, ymax, xmax] on a 0-1000 scale:",
    ]
    for i, e in enumerate(edits, 1):
        what = KIND_WORDS.get(e.kind, KIND_WORDS["other"])
        if e.action == "blank":
            todo = "keep the object, but take off every letter, number and logo so it is plain"
        elif e.action == "remove":
            todo = "take the object out and continue the background behind it naturally"
        else:
            style = f", typical of {decoy.description}" if decoy else ""
            todo = f"repaint it as an ordinary look-alike{style}, with nothing readable"
        lines.append(f"{i}. {_box_1000(e)}: {what}. {todo[0].upper()}{todo[1:]}.")
    if decoy:
        lines.append(
            f"Where a change is needed, lean the details towards {decoy.description}, "
            "without adding anything readable."
        )
    return "\n".join(lines)


def write_prompt(writes: list[Write]) -> str:
    lines = [
        (
            "Some signs in this photo are blank. Letter each numbered area below with exactly the text given, "
            "as if it had always been there: the same lettering style, colour, size, angle, lighting, wear, "
            "focus and grain as a real sign of that kind in this photo."
        ),
        "Change nothing else in the photo: same framing and size. Do not add any other text.",
        "Areas, as boxes [ymin, xmin, ymax, xmax] on a 0-1000 scale:",
    ]
    for i, w in enumerate(writes, 1):
        what = KIND_WORDS.get(w.kind, KIND_WORDS["other"])
        lines.append(f"{i}. {_box_1000(w)}: {what}. Text: {w.text}")
    return "\n".join(lines)


def _encode(rgb: np.ndarray, long_edge: int) -> tuple[bytes, tuple[int, int]]:
    img = Image.fromarray(rgb)
    img.thumbnail((long_edge, long_edge), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    return buf.getvalue(), img.size


def parse_image(body: dict[str, Any]) -> tuple[Status, bytes | None, str]:
    feedback = body.get("promptFeedback") or {}
    if feedback.get("blockReason"):
        return Status.BLOCKED, None, str(feedback["blockReason"])
    cands = body.get("candidates") or []
    if not cands:
        return Status.ERROR, None, "no_candidates"
    finish = str(cands[0].get("finishReason") or "")
    if finish in BLOCK_FINISH_REASONS:
        return Status.BLOCKED, None, finish
    if finish and finish != "STOP":
        return Status.ERROR, None, "incomplete"
    for p in (cands[0].get("content") or {}).get("parts") or []:
        inline = p.get("inlineData") or p.get("inline_data")
        if inline and not p.get("thought") and inline.get("data"):
            return Status.OK, base64.b64decode(inline["data"], validate=True), ""
    return Status.REFUSED, None, f"no_image:{finish or 'no_finish'}"


class NanoBananaEditor:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        long_edge: int = 2048,
        client: httpx.AsyncClient | None = None,
        timeout_s: float = 120.0,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is not set")
        self.name = model
        self._api_key = api_key
        self._url = f"{base_url.rstrip('/')}/models/{model}:generateContent"
        self._long_edge = long_edge
        self._client = client or httpx.AsyncClient(timeout=timeout_s)

    def build_request(self, jpeg: bytes, edits: list[EditStep], decoy: Decoy | None) -> dict[str, Any]:
        return self._request(jpeg, edit_prompt(edits, decoy))

    def _request(self, jpeg: bytes, prompt: str) -> dict[str, Any]:
        return {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}},
                        {"text": prompt},
                    ],
                }
            ],
            "store": False,
            "generationConfig": {"responseModalities": ["IMAGE"]},
        }

    async def edit(self, rgb: np.ndarray, edits: list[EditStep], decoy: Decoy | None) -> EditResult:
        if not edits:
            return EditResult(status=Status.OK, rgb=rgb)
        return await self._call(rgb, edit_prompt(edits, decoy))

    async def write(self, rgb: np.ndarray, writes: list[Write]) -> EditResult:
        """Letter stand-ins this server made up onto parts that are already blank."""
        if not writes:
            return EditResult(status=Status.OK, rgb=rgb)
        return await self._call(rgb, write_prompt(writes))

    async def _call(self, rgb: np.ndarray, prompt: str) -> EditResult:
        jpeg, _ = _encode(rgb, self._long_edge)
        try:
            async with self._client.stream(
                "POST", self._url, json=self._request(jpeg, prompt), headers={"x-goog-api-key": self._api_key}
            ) as resp:
                raw = bytearray()
                async for chunk in resp.aiter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 24 * 1024 * 1024:
                        return EditResult(
                            status=Status.ERROR, detail="oversize", cost_usd=EST_COST_PER_EDIT_USD
                        )
        except httpx.HTTPError as exc:
            return EditResult(status=Status.ERROR, detail=type(exc).__name__, cost_usd=EST_COST_PER_EDIT_USD)
        if resp.status_code == 400 and _looks_like_safety(httpx.Response(400, content=bytes(raw))):
            return EditResult(status=Status.BLOCKED, detail="http_400_safety", cost_usd=EST_COST_PER_EDIT_USD)
        if resp.status_code != 200:
            return EditResult(
                status=Status.ERROR, detail=f"http_{resp.status_code}", cost_usd=EST_COST_PER_EDIT_USD
            )
        try:
            status, data, detail = parse_image(json.loads(raw))
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
            return EditResult(status=Status.ERROR, detail="bad_reply", cost_usd=EST_COST_PER_EDIT_USD)
        if status is not Status.OK or data is None:
            return EditResult(status=status, detail=detail, cost_usd=EST_COST_PER_EDIT_USD)
        try:
            im = decode_safely(data, max_bytes=16 * 1024 * 1024, max_pixels=4096**2)
            h, w = rgb.shape[:2]
            if abs(im.width * h / (im.height * w) - 1) > 0.04:
                return EditResult(status=Status.ERROR, detail="wrong_aspect", cost_usd=EST_COST_PER_EDIT_USD)
            out = im.resize((w, h), Image.LANCZOS)
        except Exception:  # noqa: BLE001 - any undecodable output is an error, never a pass
            return EditResult(status=Status.ERROR, detail="bad_image", cost_usd=EST_COST_PER_EDIT_USD)
        return EditResult(status=Status.OK, rgb=np.asarray(out), cost_usd=EST_COST_PER_EDIT_USD)


class FakeEditor:
    """Offline: fills each region from its edges, like a plain blank."""

    name = "fake-editor"

    def __init__(self) -> None:
        self._fill = PlainFiller()

    async def edit(self, rgb: np.ndarray, edits: list[EditStep], decoy: Decoy | None) -> EditResult:
        out = rgb
        h, w = rgb.shape[:2]
        for e in edits:
            out = self._fill.fill(out, box_mask(h, w, e.box, 0.05))
        return EditResult(status=Status.OK, rgb=out)

    async def write(self, rgb: np.ndarray, writes: list[Write]) -> EditResult:
        img = Image.fromarray(rgb)
        for w in writes:
            img = draw_text(img, Region(w.kind, w.box), w.text, (255, 255, 255))
        return EditResult(status=Status.OK, rgb=np.asarray(img))
