"""Claude attacker, for the offline benchmark only (never in the app).

Server-side refusal fallbacks are deliberately NOT enabled here: the
benchmark must record a refusal from the model under test as "unknown", not
silently re-run the photo on a different model.

The same question can be asked now (``attack``), or be sent in a Message Batch
at half the price (``question`` and ``batched``, see eval/batches.py).
"""

from __future__ import annotations

import base64
import json

import anthropic
from anthropic.types import Message
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages import MessageBatchResult

from ..prompts import ATTACK_PROMPT, ATTACK_SCHEMA, ocr_evidence_block
from .base import AttackResult, Status
from .gemini_flash import parse_attack_payload

# $ per million tokens (input, output), from Anthropic's published prices.
PRICES = {
    "claude-opus-5-6": (4.0, 20.0),
    "claude-sonnet-5-6": (2.0, 10.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-fable-5-2": (8.0, 40.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
BATCH = 0.5  # in a Message Batch everything costs half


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
        self.client = client or anthropic.AsyncAnthropic()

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

    def question(self, image_jpeg: bytes, ocr_texts: list[str]) -> MessageCreateParamsNonStreaming:
        return MessageCreateParamsNonStreaming(
            model=self._model,
            max_tokens=16000,
            thinking={"type": "adaptive"},
            output_config={
                "effort": self._effort,
                "format": {"type": "json_schema", "schema": ATTACK_SCHEMA},
            },
            messages=self.build_messages(image_jpeg, ocr_texts),
        )

    async def attack(self, image_jpeg: bytes, *, ocr_texts: list[str]) -> AttackResult:
        try:
            resp = await self.client.messages.create(**self.question(image_jpeg, ocr_texts))
        except anthropic.RateLimitError:
            return AttackResult(status=Status.ERROR, detail="rate_limited")
        except anthropic.BadRequestError as exc:
            return AttackResult(status=Status.ERROR, detail=f"bad_request:{exc.status_code}")
        except anthropic.APIStatusError as exc:
            return AttackResult(status=Status.ERROR, detail=f"http_{exc.status_code}")
        except anthropic.APIConnectionError:
            return AttackResult(status=Status.ERROR, detail="connection")
        return self._read(resp, _cost(self._model, resp.usage))

    def batched(self, result: MessageBatchResult, *, require_three: bool = False) -> AttackResult:
        """What came of the question in a batch. Only an answer is billed."""
        if result.type == "succeeded":
            return self._read(result.message, BATCH * _cost(self._model, result.message.usage), require_three)
        why = result.error.error.type if result.type == "errored" else result.type
        return AttackResult(status=Status.ERROR, detail=f"batch_{why}")

    def _read(self, resp: Message, cost: float, require_three: bool = False) -> AttackResult:
        if resp.stop_reason == "refusal":
            category = getattr(getattr(resp, "stop_details", None), "category", None)
            return AttackResult(status=Status.REFUSED, detail=f"refusal:{category}", cost_usd=cost)
        text = next((b.text for b in resp.content if b.type == "text"), "")
        try:
            payload = json.loads(text)
        except (ValueError, TypeError, RecursionError):
            return AttackResult(status=Status.ERROR, detail=f"unparseable:{resp.stop_reason}", cost_usd=cost)
        if not isinstance(payload, dict):
            return AttackResult(status=Status.ERROR, detail="unparseable", cost_usd=cost)
        if require_three and payload.get("refused") is not True:
            # The usual parser drops invalid entries and truncates long lists. A one-shot comparison
            # needs exactly three real guesses and a complete answer, even if the last one was closest.
            guesses = payload.get("guesses")
            if (resp.stop_reason != "end_turn" or payload.get("refused") is not False
                    or sum(b.type == "text" for b in resp.content) != 1
                    or not isinstance(guesses, list) or len(guesses) != 3
                    or not all(isinstance(g, dict) and set(g) == {"lat", "lon"}
                               and all(type(n) in (float, int) for n in g.values())
                               and abs(g["lat"]) <= 90 and abs(g["lon"]) <= 180 for g in guesses)):
                return AttackResult(status=Status.ERROR, detail="incomplete_guesses", cost_usd=cost)
        result = parse_attack_payload(payload)
        result.cost_usd = cost
        return result


def _cost(model: str, usage) -> float:
    pin, pout = PRICES.get(model, (0.0, 0.0))
    try:
        return (usage.input_tokens * pin + usage.output_tokens * pout) / 1_000_000
    except AttributeError:
        return 0.0
