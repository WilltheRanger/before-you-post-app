"""One question to a Gemini endpoint, asked again when the network or the service hiccups.

A check that fails halfway is "unknown", after a minute of waiting, so a dropped connection or a busy
server gets one more try. An image edit gets three, each after a longer wait: a fix asks for up to eleven
at the same moment, which is when Google says it is busy, and a fix without its edits isn't one. A request
that ends in an error like that isn't billed.

Nothing else is tried again here: a slow answer may already have been billed, so asking again is up to
``again.second_try``, which pays for each try.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from contextlib import suppress
from contextvars import ContextVar
from typing import Any

import httpx

BUSY = {429, 500, 502, 503, 504}
RETRY_WAIT_S = 1.0
MAX_WAIT_S = 4.0
EDIT_WAITS_S = (2.0, 5.0, 12.0)
MAX_EDIT_WAIT_S = 20.0  # three of these outlast any limit that counts per minute
TODAY_S = 90.0  # a service that asks for more than this has a limit per day, which no wait outlasts
# Google's half-price tier answers in 1 to 15 minutes, and turns requests away while it is full, for the big
# models a quarter of an hour and more: https://ai.google.dev/gemini-api/docs/generate-content/flex-inference
FLEX_TIMEOUT_S = 900.0
FLEX_WAITS_S = (15.0, 60.0, 120.0, 300.0, 600.0, 900.0)
# Set when a benchmark is being stopped. Being turned away is free, so nobody waits for room from then on.
stopped: ContextVar[asyncio.Event | None] = ContextVar("stopped", default=None)


async def ask(
    client: httpx.AsyncClient, url: str, body: dict[str, Any], key: str, *, flex: bool = False
) -> httpx.Response:
    """The reply, whatever its status. Raises ``httpx.HTTPError`` when there is none. ``flex``: at half the price,
    for when nobody is waiting for it."""
    headers = {"x-goog-api-key": key}
    if flex:
        body = body | {"serviceTier": "flex"}
        headers["X-Server-Timeout"] = f"{FLEX_TIMEOUT_S:.0f}"  # by itself Google gives up after ten minutes
        return await keep_asking(
            lambda: client.post(url, json=body, headers=headers, timeout=FLEX_TIMEOUT_S),
            FLEX_WAITS_S,
            FLEX_WAITS_S[-1],
            spread=0.5,
            stop=stopped.get(),
        )
    return await keep_asking(lambda: client.post(url, json=body, headers=headers), (RETRY_WAIT_S,), MAX_WAIT_S)


async def keep_asking(
    send: Callable[[], Awaitable[httpx.Response]],
    waits: tuple[float, ...],
    longest: float,
    spread: float = 0.0,
    stop: asyncio.Event | None = None,
) -> httpx.Response:
    """What ``send`` gets back, sent again after each of ``waits`` while the service is busy. It is given
    the time it asks for, up to ``longest``. ``spread``: wait up to this much longer (0.5 is half as long
    again), so that edits turned down together don't all come back together. Once ``stop`` is set, nothing is sent
    again."""
    for wait in waits:
        broken = None
        try:
            resp = await send()
            if resp.status_code not in BUSY:
                return resp
            asked = _asked_to_wait(resp)
            if asked > TODAY_S:
                return resp
            wait = min(longest, max(wait, asked))
        except httpx.TimeoutException:
            raise
        except httpx.TransportError as e:
            broken = e
        if not await _waited(wait * random.uniform(1.0, 1.0 + spread), stop):
            if broken:
                raise broken
            return resp
    return await send()


async def _waited(seconds: float, stop: asyncio.Event | None) -> bool:
    """Wait, and say whether to go on. ``stop`` ends the wait, and then it is no."""
    if stop is None:
        await asyncio.sleep(seconds)
        return True
    with suppress(TimeoutError):
        await asyncio.wait_for(stop.wait(), seconds)
    return not stop.is_set()


def _asked_to_wait(resp: httpx.Response) -> float:
    """How many seconds the service asks for: in a header, or where Google puts it, ``"retryDelay": "31s"``
    among the details of the error."""
    error = (json_of(resp) or {}).get("error")
    details = error.get("details") if isinstance(error, dict) else None
    said = [d.get("retryDelay") for d in details if isinstance(d, dict)] if isinstance(details, list) else []
    for text in (resp.headers.get("retry-after"), *said):
        try:
            return max(0.0, float(str(text).removesuffix("s")))
        except ValueError:
            continue
    return 0.0


def json_of(resp: httpx.Response) -> dict[str, Any] | None:
    """The reply's JSON object, or None if it isn't one."""
    try:
        body = resp.json()
    except (ValueError, RecursionError):
        return None
    return body if isinstance(body, dict) else None
