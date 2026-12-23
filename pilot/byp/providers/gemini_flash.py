"""Gemini attacker over the generateContent REST API.

Returns clues with boxes and 3 location guesses as structured output. A
refusal, a safety block or anything unparseable comes back as a non-OK
status, which the rules treat as "unknown", never as a pass.

Data handling: every request sends top-level ``"store": false``, which the
generateContent reference documents as overriding the project-level logging
setting. Also turn logging off in AI Studio (aistudio.google.com/logs,
Settings) and use a paid-tier key only.
"""

from __future__ import annotations

import base64
import json
from typing import Any

import httpx

from ..images import box_from_gemini
from ..prompts import ATTACK_PROMPT, ATTACK_SCHEMA, ocr_evidence_block
from .ask import ask, json_of
from .base import AttackResult, ClueFinding, Guess, Status, kind_of_writing, normalize_kind
from .prices import lost_cost, reply_cost

BLOCK_FINISH_REASONS = {
    "SAFETY",
    "PROHIBITED_CONTENT",
    "BLOCKLIST",
    "IMAGE_SAFETY",
    "SPII",
    "RECITATION",
}
# Set aside before one look at a photo (a 1,120-token picture and the prompt in, up to about 1,500 tokens
# out). Gemini 3.8 Flash really takes about a third of this until Jan 1, 2027, and two thirds after.
EST_COST_PER_CALL_USD = 0.007


def to_gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert our JSON schema to Gemini's OpenAPI-subset responseSchema."""
    out: dict[str, Any] = {}
    t = schema.get("type")
    if t:
        out["type"] = t.upper()
    if "enum" in schema:
        out["enum"] = list(schema["enum"])
    if "properties" in schema:
        out["properties"] = {k: to_gemini_schema(v) for k, v in schema["properties"].items()}
        out["propertyOrdering"] = list(schema["properties"].keys())
    if "required" in schema:
        out["required"] = list(schema["required"])
    if "items" in schema:
        out["items"] = to_gemini_schema(schema["items"])
    return out


def parse_attack_payload(payload: dict[str, Any]) -> AttackResult:
    """Parse our attack JSON (shared by Gemini and Claude providers)."""
    if payload.get("refused") is True:
        return AttackResult(status=Status.REFUSED, detail="model_refused")
    listed, found = payload.get("guesses"), payload.get("clues")
    if not isinstance(found, list):
        return AttackResult(status=Status.ERROR, detail="no_clue_list")  # not the same as no clues
    guesses: list[Guess] = []
    for g in listed if isinstance(listed, list) else []:
        try:
            lat, lon = float(g["lat"]), float(g["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            guesses.append(Guess(lat, lon))
    clues: list[ClueFinding] = []
    for c in found:
        if not isinstance(c, dict):
            continue
        text = c.get("text")
        text = (str(text).strip()[:200] if text else None) or None
        kind = kind_of_writing(normalize_kind(c.get("kind") or "other"), text)
        clues.append(ClueFinding(kind=kind, text=text, box=box_from_gemini(c.get("box_2d"))))
    if not guesses:
        # No usable guess is the same as a refusal for scoring purposes.
        return AttackResult(status=Status.REFUSED, clues=clues, detail="no_guess")
    return AttackResult(status=Status.OK, guesses=guesses[:3], clues=clues)


def three_guesses(payload: dict[str, Any]) -> bool:
    """Whether there are exactly three real places. The parser above drops bad ones and cuts long lists, which is no use
    when somebody gets a single try: the one it dropped may have been the closest."""
    guesses = payload.get("guesses")
    return (
        payload.get("refused") is False
        and isinstance(guesses, list)
        and len(guesses) == 3
        and all(isinstance(g, dict) and set(g) == {"lat", "lon"} for g in guesses)
        and all(type(n) in (float, int) for g in guesses for n in g.values())
        and all(abs(g["lat"]) <= 90 and abs(g["lon"]) <= 180 for g in guesses)
    )


def parse_generate_content(body: Any) -> AttackResult:
    try:
        feedback = body.get("promptFeedback") or {}
        if feedback.get("blockReason"):
            return AttackResult(status=Status.BLOCKED, detail=str(feedback["blockReason"]))
        candidates = body.get("candidates") or []
        if not candidates:
            return AttackResult(status=Status.ERROR, detail="no_candidates")
        cand = candidates[0]
        finish = str(cand.get("finishReason") or "")
        if finish in BLOCK_FINISH_REASONS:
            return AttackResult(status=Status.BLOCKED, detail=finish)
        parts = (cand.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    except (AttributeError, KeyError, TypeError):
        return AttackResult(status=Status.ERROR, detail="bad_reply")
    try:
        payload = json.loads(text)
    except (ValueError, RecursionError):
        return AttackResult(status=Status.ERROR, detail=f"unparseable:{finish or 'no_finish'}")
    if not isinstance(payload, dict):
        return AttackResult(status=Status.ERROR, detail="not_an_object")
    return parse_attack_payload(payload)


class GeminiAttacker:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        client: httpx.AsyncClient | None = None,
        timeout_s: float = 60.0,
        flex: bool = False,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is not set")
        self.name = model
        self.last_usage: dict[str, Any] = {}
        self._flex = flex
        self._api_key = api_key
        self._url = f"{base_url.rstrip('/')}/models/{model}:generateContent"
        self._client = client or httpx.AsyncClient(timeout=timeout_s)

    def build_request(self, image_jpeg: bytes, ocr_texts: list[str]) -> dict[str, Any]:
        # The task is the system instruction; the user turn holds only the photo
        # and quoted evidence, so text in the photo can't pass for our instructions.
        parts: list[dict[str, Any]] = [
            {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(image_jpeg).decode()}},
            {"text": "Here is the photo to test. Follow your system instructions."},
        ]
        evidence = ocr_evidence_block(ocr_texts)
        if evidence:
            parts.append({"text": evidence})
        return {
            "systemInstruction": {"parts": [{"text": ATTACK_PROMPT}]},
            "contents": [{"role": "user", "parts": parts}],
            "store": False,
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": to_gemini_schema(ATTACK_SCHEMA),
            },
        }

    async def attack(self, image_jpeg: bytes, *, ocr_texts: list[str]) -> AttackResult:
        req = self.build_request(image_jpeg, ocr_texts)
        try:
            resp = await ask(self._client, self._url, req, self._api_key, flex=self._flex)
        except httpx.HTTPError as exc:
            return AttackResult(
                status=Status.ERROR, detail=type(exc).__name__, cost_usd=lost_cost(exc, EST_COST_PER_CALL_USD)
            )
        if resp.status_code == 400 and _looks_like_safety(resp):
            return AttackResult(status=Status.BLOCKED, detail="http_400_safety", cost_usd=0.0)
        if resp.status_code != 200:
            return AttackResult(status=Status.ERROR, detail=f"http_{resp.status_code}")
        body = json_of(resp)
        result = parse_generate_content(body)
        self.last_usage = (body or {}).get("usageMetadata") or {}
        result.cost_usd = reply_cost(self.name, self.last_usage, unknown=EST_COST_PER_CALL_USD)
        return result


def _looks_like_safety(resp: httpx.Response) -> bool:
    try:
        text = json.dumps(resp.json()).lower()
    except ValueError:
        return False
    return any(k in text for k in ("safety", "prohibited", "blocklist", "blocked"))
