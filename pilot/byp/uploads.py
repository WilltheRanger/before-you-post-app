"""How much of a request we read, and for how long, before anything in it is looked at.

A photo comes before the fields that say what may be done with it, so its size is all we can go by at first.
Every request also takes one of the container's few places (``modal_app.py``) until all of it is here.
"""

from __future__ import annotations

import asyncio

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers
from starlette.formparsers import MultiPartParser
from starlette.types import ASGIApp, Message, Receive, Scope, Send

PHOTO_PATHS = {"/v1/check", "/v1/fix", "/v1/enhance", "/v1/score"}
FIELDS = 256 * 1024  # room for the other fields beside a photo
NO_PHOTO = 64 * 1024  # a whole request to anywhere else
ARRIVES_S = 90.0  # for all of a request. The app's photos are a megabyte or two

TOO_LARGE = "the request is too large"
TOO_SLOW = "the request took too long to arrive"

# 0 is no limit. By itself the form parser writes a photo over 1 MB to a temporary file, and we keep them off the disk.
MultiPartParser.spool_max_size = 0


def _announced(scope: Scope) -> int:
    try:
        return int(Headers(scope=scope).get("content-length", 0))
    except ValueError:
        return 0  # what really comes is counted in any case


class UploadLimit:
    """ASGI middleware: refuses a request by the length it announces, and stops reading one that grows past the
    limit or doesn't arrive in time."""

    def __init__(self, app: ASGIApp, max_photo: int) -> None:
        self.app = app
        self.max_photo = max_photo

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        left = self.max_photo + FIELDS if scope["path"] in PHOTO_PATHS else NO_PHOTO
        if _announced(scope) > left:
            return await JSONResponse({"detail": TOO_LARGE}, 400)(scope, receive, send)
        ends = asyncio.get_running_loop().time() + ARRIVES_S
        more = True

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
            left -= len(message.get("body", b""))
            if left < 0:
                raise HTTPException(400, TOO_LARGE)
            return message

        await self.app(scope, read, send)
