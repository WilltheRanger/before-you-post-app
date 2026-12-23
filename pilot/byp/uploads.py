"""How much of a request we read, for how long, and how many from one address at a time, before we look at any of it.

A photo comes before the fields that say what may be done with it, so its size is all we can go by at first.
Every request also takes one of the container's few places (``modal_app.py``) until all of it is here: Modal starts
us with its headers and passes the body on as it comes (https://modal.com/blog/serverless-http).
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Callable

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers
from starlette.formparsers import MultiPartParser
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

PHOTO_PATHS = {"/v1/check", "/v1/fix", "/v1/enhance", "/v1/score"}
FIELDS = 256 * 1024  # room for the other fields beside a photo
NO_PHOTO = 64 * 1024  # a whole request to anywhere else
ARRIVES_S = 90.0  # for all of a request. The app's photos are a megabyte or two
AT_ONCE = 4  # arriving from one address, which may be a whole school's. A photo is here in seconds

TOO_LARGE = "the request is too large"
TOO_SLOW = "the request took too long to arrive"
TOO_MANY = "Too many photos are on their way from your network. Please try again in a minute."

# 0 is no limit. By itself the form parser writes a photo over 1 MB to a temporary file, and we keep them off the disk.
MultiPartParser.spool_max_size = 0


def _announced(scope: Scope) -> int:
    try:
        return int(Headers(scope=scope).get("content-length", 0))
    except ValueError:
        return 0  # what really comes is counted in any case


class UploadLimit:
    """ASGI middleware: refuses a request by the length it announces, stops reading one that grows past the limit or
    doesn't arrive in time, and keeps one address from filling all places with requests that never end."""

    def __init__(self, app: ASGIApp, max_photo: int, who: Callable[[Request], str]) -> None:
        self.app = app
        self.max_photo = max_photo
        self.who = who
        self.arriving: Counter[str] = Counter()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        left = self.max_photo + FIELDS if scope["path"] in PHOTO_PATHS else NO_PHOTO
        if _announced(scope) > left:
            return await JSONResponse({"detail": TOO_LARGE}, 400)(scope, receive, send)
        who = self.who(Request(scope)) if scope["method"] == "POST" else ""  # nothing else has a body that we read
        if self.arriving[who] >= AT_ONCE:
            # The app tells this from the hourly limit by the header.
            return await JSONResponse({"detail": TOO_MANY}, 429, {"Retry-After": "60"})(scope, receive, send)
        ends = asyncio.get_running_loop().time() + ARRIVES_S
        more = True

        def arrived() -> None:
            nonlocal who
            if who:
                self.arriving[who] -= 1
                if not self.arriving[who]:
                    del self.arriving[who]
            who = ""

        async def read() -> Message:
            nonlocal left, more
            if not more:
                return await receive()  # only a hang-up can follow now
            try:
                async with asyncio.timeout_at(ends):
                    message = await receive()
            except TimeoutError:
                raise HTTPException(408, TOO_SLOW) from None
            more = message.get("more_body", False)
            if not more:
                arrived()
            left -= len(message.get("body", b""))
            if left < 0:
                raise HTTPException(400, TOO_LARGE)
            return message

        if who:
            self.arriving[who] += 1
        try:
            await self.app(scope, read, send)
        finally:
            arrived()
