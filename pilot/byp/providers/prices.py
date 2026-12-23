"""What a call to Google costs, so each one is counted at its real price.

US dollars per million tokens on the paid tier, from Google's own page, read on Dec 21, 2026:
https://ai.google.dev/gemini-api/docs/pricing. Thinking is billed as output, and a picture an image model
makes has its own price. Gemini 3.8 Flash doubles on Jan 1, 2027, in the middle of judging.

Every reply says how many tokens it used, and that is what a call is priced from. The ``EST_`` figures in
the providers are for the moment before a call, when money is set aside for it, and for an answer that never
came or doesn't say. A request that ends in an HTTP error costs nothing
(https://ai.google.dev/gemini-api/docs/billing).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

import httpx

NEW_YEAR = date(2027, 1, 1)
# A picture the image model makes: 1,120 tokens up to 1,024 x 1,024 pixels, 1,680 up to 2,048 x 2,048.
IMAGE_TOKENS_1K = 1120
IMAGE_TOKENS_2K = 1680


@dataclass(frozen=True)
class Price:
    text_in: float  # words and pictures we send
    text_out: float  # words and thinking that come back
    image_out: float = 0.0  # pictures that come back


# From which day on each price holds, oldest first.
_PRICES: dict[str, tuple[tuple[date, Price], ...]] = {
    "gemini-3.8-flash": ((date.min, Price(0.75, 3.75)), (NEW_YEAR, Price(1.50, 7.50))),
    "gemini-3.6-flash": ((date.min, Price(0.75, 3.75)), (NEW_YEAR, Price(1.50, 7.50))),
    "gemini-3.5-flash-lite": ((date.min, Price(0.30, 2.50)),),
    "gemini-3.1-flash-lite": ((date.min, Price(0.25, 1.50)),),
    "gemini-3.1-pro-preview": ((date.min, Price(2.00, 12.00)),),  # prompts up to 200,000 tokens
    "gemini-4-hydrogen": ((date.min, Price(1.50, 7.50)),),
    "gemini-4-neon": ((date.min, Price(3.00, 15.00)),),
    "gemini-4-carbon": ((date.min, Price(4.00, 20.00)),),
    "gemini-4-argon": ((date.min, Price(4.00, 20.00)),),
    "gemini-nano-banana-3": ((date.min, Price(1.50, 7.50, 30.00)),),
    "gemini-nano-banana-2.1": ((date.min, Price(1.50, 7.50, 30.00)),),
    "gemini-3.1-flash-lite-image": ((date.min, Price(0.25, 1.50, 30.00)),),
    # Decisions: only what goes in is billed, the photo once however many questions are asked about it.
    "gemini-decision-2": ((date.min, Price(0.10, 0.0)),),
}
FLEX = 0.5  # the "flex" tier answers in minutes, for half the price
CACHED = 0.1  # a prompt Google still had in its cache costs a tenth
MOST_TOKENS = 10_000_000  # no request comes near this
GROUNDED_USD = 0.014  # one answer looked up with Google Search or Maps, after the month's first 5,000 free ones


def price_of(model: str, on: date | None = None) -> Price | None:
    """Today's price, or that of another day. None: a model we have no price for."""
    on = on or datetime.now(timezone.utc).date()
    known = [price for start, price in _PRICES.get(model, ()) if start <= on]
    return known[-1] if known else None


def _count(usage: dict[str, Any], key: str) -> int:
    n = usage.get(key)
    return n if type(n) is int and 0 < n < MOST_TOKENS else 0


def _pictures(usage: dict[str, Any], made: int) -> int:
    """How many of the ``made`` tokens an image model sent back are pictures. All, if it doesn't say."""
    kinds = usage.get("candidatesTokensDetails")
    if not isinstance(kinds, list) or not kinds:
        return made
    return min(made, sum(_count(k, "tokenCount") for k in kinds if isinstance(k, dict) and k.get("modality") == "IMAGE"))


def reply_cost(model: str, usage: Any, *, unknown: float, on: date | None = None) -> float:
    """What a generateContent reply cost, from its ``usageMetadata``. ``unknown``: what to count when the
    reply doesn't say, or the model isn't in the list."""
    price = price_of(model, on)
    if price is None or not isinstance(usage, dict) or not _count(usage, "promptTokenCount"):
        return unknown
    cached = min(_count(usage, "cachedContentTokenCount"), _count(usage, "promptTokenCount"))
    sent = _count(usage, "promptTokenCount") - cached * (1 - CACHED) + _count(usage, "toolUsePromptTokenCount")
    made = _count(usage, "candidatesTokenCount")
    pictures = _pictures(usage, made) if price.image_out else 0
    words = made - pictures + _count(usage, "thoughtsTokenCount")
    usd = (sent * price.text_in + words * price.text_out + pictures * price.image_out) / 1e6
    return usd * FLEX if usage.get("serviceTier") == "flex" else usd


def lost_cost(exc: Exception, estimate: float) -> float:
    """What to count when no reply came. Google may have done the work, unless the request never got there."""
    return 0.0 if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)) else estimate


def decision_cost(model: str, reply: Any, *, unknown: float, on: date | None = None) -> float:
    """What a Decisions reply cost, from its ``usage``."""
    price = price_of(model, on)
    usage = reply.get("usage") if isinstance(reply, dict) else None
    tokens = _count(usage, "total_input_tokens") if isinstance(usage, dict) else 0
    return tokens * price.text_in / 1e6 if price and tokens else unknown
