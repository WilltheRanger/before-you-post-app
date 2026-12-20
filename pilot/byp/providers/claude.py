"""Claude attacker, for the offline benchmark only (never in the app).

Server-side refusal fallbacks are deliberately NOT enabled here: the
benchmark must record a refusal from the model under test as "unknown", not
silently re-run the photo on a different model.
"""

from __future__ import annotations

import base64
import json

import anthropic

from ..prompts import ATTACK_PROMPT, ATTACK_SCHEMA, ocr_evidence_block
from .base import AttackResult, Status
from .gemini_flash import parse_attack_payload

# $ per million tokens (input, output), from Anthropic's published prices.
PRICES = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-fable-5-2": (8.0, 40.0),
    "claude-haiku-5-5": (0.10, 0.50),
}


class ClaudeAttacker:
    def __init__(
        self,
        *,
        model: str = "claude-opus-5-5",
        effort: str = "high",
        client: anthropic.AsyncAnthropic | None = None,
    ) -> None:
        self.name = model
        self._model = model
        self._effort = effort
        self._client = client or anthropic.AsyncAnthropic()

    def build_messages(self, image_jpeg: bytes, ocr_texts: list[str]) -> list[dict]:
        content: list[dict] = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",
                    "data": base64.b64encode(image_jpeg).decode(),
                },
            },
            {"type": "text", "text": ATTACK_PROMPT},
        ]
        evidence = ocr_evidence_block(ocr_texts)
        if evidence:
            content.append({"type": "text", "text": evidence})
        return [{"role": "user", "content": content}]

    async def attack(self, image_jpeg: bytes, *, ocr_texts: list[str]) -> AttackResult:
        try:
            resp = await self._client.messages.create(
                model=self._model,
                max_tokens=16000,
                thinking={"type": "adaptive"},
                output_config={
                    "effort": self._effort,
                    "format": {"type": "json_schema", "schema": ATTACK_SCHEMA},
                },
                messages=self.build_messages(image_jpeg, ocr_texts),
            )
        except anthropic.RateLimitError:
            return AttackResult(status=Status.ERROR, detail="rate_limited")
        except anthropic.BadRequestError as exc:
            return AttackResult(status=Status.ERROR, detail=f"bad_request:{exc.status_code}")
        except anthropic.APIStatusError as exc:
            return AttackResult(status=Status.ERROR, detail=f"http_{exc.status_code}")
        except anthropic.APIConnectionError:
            return AttackResult(status=Status.ERROR, detail="connection")

        cost = _cost(self._model, resp.usage)
        if resp.stop_reason == "refusal":
            category = getattr(getattr(resp, "stop_details", None), "category", None)
            return AttackResult(status=Status.REFUSED, detail=f"refusal:{category}", cost_usd=cost)
        text = next((b.text for b in resp.content if b.type == "text"), "")
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return AttackResult(status=Status.ERROR, detail=f"unparseable:{resp.stop_reason}", cost_usd=cost)
        result = parse_attack_payload(payload)
        result.cost_usd = cost
        return result


def _cost(model: str, usage) -> float:
    pin, pout = PRICES.get(model, (0.0, 0.0))
    try:
        return (usage.input_tokens * pin + usage.output_tokens * pout) / 1_000_000
    except AttributeError:
        return 0.0
