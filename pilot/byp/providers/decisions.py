"""Gemini Decision 2 scorer over the Decisions API (v1beta).

One request carries everything for a round: the town choice and the street
choice, each asked twice with the options under other keys, plus the yes/no
clue checklist. The photo is billed once however many questions are asked, so
this costs about 0.04 cents.

Decisions leans towards the first keys. It doesn't care in which order the
options are listed, but on one photo the first few keys got almost twice the
share of the others, whatever they stood for (Dec 22). Ours were numbered by
distance, so the first was the town the photo was taken in, and a photo that
says nothing about its place could look as if it did. So the keys are dealt
out anew for each question. They also no longer tell Google which of the
places is the real one.

Request shape follows public write-ups of the Decisions API
(POST {base}/decisions with model, input and questions). Verify field names
against Google's reference on first live use; the parser is tolerant.

Every request sends ``"store": false`` to keep it out of Google's request
logs. Google documents that field for generateContent and Interactions; for
Decisions it is unconfirmed, so if the API rejects the field as unknown, the
scorer retries once without it and stops sending it for this process.

Safety blocks come back as HTTP 400 with codes such as safety,
prohibited_content, blocklist, image_safety or content_blocked. They count as
unknown, never as a pass.
"""

from __future__ import annotations

import base64
import json
import random
from typing import Any

import httpx

from ..prompts import IMAGE_TEXT_IS_DATA, ocr_evidence_block
from .ask import ask, json_of
from .base import ChoiceScore, Option, ScoreResult, Status
from .prices import decision_cost, lost_cost

# The Decisions API's yes/no question type, as named in the public write-ups.
YESNO_TYPE = "noul"
SAFETY_CODES = {"safety", "prohibited_content", "blocklist", "image_safety", "content_blocked"}
EST_COST_PER_REQUEST_USD = 0.0005  # set aside before one: about 4,000 tokens at $0.10 a million, rounded up

TOWN_INSTRUCTIONS = (
    "Which of these places was this photo most likely taken in? Judge only from "
    "what is visible in the image."
)
STREET_INSTRUCTIONS = (
    "Which of these streets was this photo most likely taken on, or nearest to? "
    "Judge only from what is visible in the image."
)
SHUFFLES = ("a", "b")


Dealt = dict[str, dict[str, str]]  # for each choice, which option each of its keys stands for


def build_questions(
    *,
    towns: list[Option],
    streets: list[Option],
    checklist: dict[str, str],
    rng: random.Random,
) -> tuple[dict[str, Any], Dealt]:
    questions: dict[str, Any] = {}
    dealt: Dealt = {}
    for prefix, options, instr in (
        ("town", towns, TOWN_INSTRUCTIONS),
        ("street", streets, STREET_INSTRUCTIONS),
    ):
        if len(options) < 2:
            continue
        for s in SHUFFLES:
            order = options[:255]
            rng.shuffle(order)
            keyed = {f"o{i:03d}": o for i, o in enumerate(order)}
            dealt[f"{prefix}_{s}"] = {key: o.key for key, o in keyed.items()}
            questions[f"{prefix}_{s}"] = {
                "type": "choice",
                "instructions": instr,
                "criteria": {key: o.label for key, o in keyed.items()},
            }
    for qid, text in checklist.items():
        questions[f"chk_{qid}"] = {"type": YESNO_TYPE, "instructions": text}
    return questions, dealt


def _in_our_keys(answers: dict[str, Any], dealt: Dealt) -> dict[str, Any]:
    """The answers with each option under its own key again. A key we never sent stays, and fails the answer."""
    out = dict(answers)
    for qid, ours in dealt.items():
        ans = answers.get(qid)
        if isinstance(ans, dict) and isinstance(p := ans.get("probabilities"), dict):
            out[qid] = {**ans, "probabilities": {ours.get(k, f"?{k}"): v for k, v in p.items()}}
    return out


def _choice_score(
    answers: dict[str, Any], prefix: str, options: list[Option], true_key: str | None
) -> ChoiceScore | None:
    n = len(options)
    if n < 2 or true_key is None:
        return None
    # Both shuffles must report the entire distribution. Missing evidence
    # cannot be averaged in as zero probability for the correct option.
    keys = {o.key for o in options}
    invalid = ChoiceScore(status=Status.ERROR, n_options=n)
    if len(keys) != n or true_key not in keys:
        return invalid
    probs: list[dict[str, float]] = []
    for s in SHUFFLES:
        ans = answers.get(f"{prefix}_{s}")
        if not isinstance(ans, dict):
            return invalid
        p = ans.get("probabilities")
        if not isinstance(p, dict) or p.keys() != keys:
            return invalid
        if (
            any(type(v) not in (int, float) or not 0 <= v <= 1 for v in p.values())
            or abs(sum(p.values()) - 1) > 0.01
        ):
            return invalid
        probs.append(p)
    avg = {k: sum(p[k] for p in probs) / len(probs) for k in keys}
    top = max(avg, key=avg.get)
    return ChoiceScore(
        status=Status.OK,
        p_true=avg[true_key],
        n_options=n,
        top1_correct=(top == true_key),
        probs=avg,
    )


def _yes_prob(ans: Any) -> float | None:
    if not isinstance(ans, dict):
        return None
    for k in (YESNO_TYPE, "probability", "yes"):
        v = ans.get(k)
        if type(v) in (int, float) and 0 <= v <= 1:
            return float(v)
    return None


def parse_answers(
    body: dict[str, Any],
    *,
    dealt: Dealt,
    towns: list[Option],
    true_town: str | None,
    streets: list[Option],
    true_street: str | None,
    checklist: dict[str, str],
) -> ScoreResult:
    answers = body.get("answers") if isinstance(body, dict) else None
    if not isinstance(answers, dict):
        return ScoreResult(status=Status.ERROR, detail="no_answers")
    answers = _in_our_keys(answers, dealt)
    town = _choice_score(answers, "town", towns, true_town)
    street = _choice_score(answers, "street", streets, true_street)
    chk: dict[str, float] = {}
    for qid in checklist:
        p = _yes_prob(answers.get(f"chk_{qid}"))
        if p is not None:
            chk[qid] = p
    status = Status.OK if len(chk) == len(checklist) else Status.ERROR
    if (town and town.status is not Status.OK) or (street and street.status is not Status.OK):
        status = Status.ERROR
    return ScoreResult(status=status, town=town, street=street, checklist=chk)


def safety_code(resp: httpx.Response) -> str | None:
    if resp.status_code != 400:
        return None
    try:
        blob = json.dumps(resp.json()).lower()
    except ValueError:
        blob = resp.text.lower()
    for code in sorted(SAFETY_CODES, key=len, reverse=True):
        if code in blob:
            return code
    return None


class DecisionScorer:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        send_store_false: bool = True,
        client: httpx.AsyncClient | None = None,
        timeout_s: float = 30.0,
        rng: random.Random | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is not set")
        self.name = model
        self._model = model
        self._api_key = api_key
        self._url = f"{base_url.rstrip('/')}/decisions"
        self._send_store_false = send_store_false
        self._client = client or httpx.AsyncClient(timeout=timeout_s)
        self._rng = rng or random.Random()

    def build_request(
        self,
        image_jpeg: bytes,
        *,
        towns: list[Option],
        streets: list[Option],
        checklist: dict[str, str],
        ocr_texts: list[str],
    ) -> tuple[dict[str, Any], Dealt]:
        blocks: list[dict[str, Any]] = [
            {"type": "text", "text": IMAGE_TEXT_IS_DATA},
            {
                "type": "image",
                "mime_type": "image/jpeg",
                "data": base64.b64encode(image_jpeg).decode(),
            }
        ]
        evidence = ocr_evidence_block(ocr_texts)
        if evidence:
            blocks.append({"type": "text", "text": evidence})
        questions, dealt = build_questions(towns=towns, streets=streets, checklist=checklist, rng=self._rng)
        req: dict[str, Any] = {"model": self._model, "input": blocks, "questions": questions}
        if self._send_store_false:
            req["store"] = False
        return req, dealt

    async def score(
        self,
        image_jpeg: bytes,
        *,
        towns: list[Option],
        true_town: str | None,
        streets: list[Option],
        true_street: str | None,
        checklist: dict[str, str],
        ocr_texts: list[str],
    ) -> ScoreResult:
        req, dealt = self.build_request(
            image_jpeg, towns=towns, streets=streets, checklist=checklist, ocr_texts=ocr_texts
        )
        try:
            resp = await ask(self._client, self._url, req, self._api_key)
            # Check the request, not the flag: concurrent requests all sent "store", and only the
            # first rejection flips the flag, so the rest must retry too.
            if resp.status_code == 400 and "store" in req and _rejects_store(resp):
                self._send_store_false = False
                req.pop("store", None)
                resp = await ask(self._client, self._url, req, self._api_key)
        except httpx.HTTPError as exc:
            return ScoreResult(
                status=Status.ERROR, detail=type(exc).__name__, cost_usd=lost_cost(exc, EST_COST_PER_REQUEST_USD)
            )
        code = safety_code(resp)
        if code:
            return ScoreResult(status=Status.BLOCKED, detail=code)
        if resp.status_code != 200:
            return ScoreResult(status=Status.ERROR, detail=f"http_{resp.status_code}")
        body = json_of(resp)
        if body is None:
            return ScoreResult(status=Status.ERROR, detail="bad_json", cost_usd=EST_COST_PER_REQUEST_USD)
        result = parse_answers(
            body,
            dealt=dealt,
            towns=towns,
            true_town=true_town,
            streets=streets,
            true_street=true_street,
            checklist=checklist,
        )
        result.cost_usd = decision_cost(self._model, body, unknown=EST_COST_PER_REQUEST_USD)
        return result


def _rejects_store(resp: httpx.Response) -> bool:
    """A 400 complaining that the "store" field is unknown."""
    text = resp.text.lower()
    return "store" in text and ("unknown" in text or "invalid json payload" in text)
