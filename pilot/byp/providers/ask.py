"""One question to a Gemini endpoint, asked again once when the network or the service hiccups.

A check that fails halfway is "unknown" and uses up one of the photo's two weekly checks, so a
dropped connection or a busy server gets one more try. Nothing else does here: a slow answer may already
have been billed, so asking again is up to ``again.second_try``, which pays for each try. Image edits
don't come through here at all.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

BUSY = {429, 500, 502, 503, 504}
RETRY_WAIT_S = 1.0
MAX_WAIT_S = 4.0


async def ask(client: httpx.AsyncClient, url: str, body: dict[str, Any], key: str) -> httpx.Response:
    """The reply, whatever its status. Raises ``httpx.HTTPError`` when there is none."""
    headers = {"x-goog-api-key": key}
    wait = RETRY_WAIT_S
    try:
        resp = await client.post(url, json=body, headers=headers)
        if resp.status_code not in BUSY:
            return resp
        wait = _asked_to_wait(resp)
    except httpx.TimeoutException:
        raise
    except httpx.TransportError:
        pass
    await asyncio.sleep(wait)
    return await client.post(url, json=body, headers=headers)


def _asked_to_wait(resp: httpx.Response) -> float:
    try:
        return min(MAX_WAIT_S, max(RETRY_WAIT_S, float(resp.headers.get("retry-after", ""))))
    except ValueError:
        return RETRY_WAIT_S


def json_of(resp: httpx.Response) -> dict[str, Any] | None:
    """The reply's JSON object, or None if it isn't one."""
    try:
        body = resp.json()
    except (ValueError, RecursionError):
        return None
    return body if isinstance(body, dict) else None
