"""What becomes of an error that nobody expected.

Its own words may hold what was read on a photo, or an address that was looked up. So the app gets a sentence
of ours, and the log gets the kind of error and where it came through our code.
"""

from __future__ import annotations

import logging
import traceback
from pathlib import Path

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("byp")

OUR_FAULT = "Something went wrong on our side. Please try again."
OURS = Path(__file__).parent


def place(exc: BaseException) -> str:
    """ "KeyError < planner.py:390 < edit_loop.py:812": its kind, and the last three lines of ours on its way."""
    came = [(Path(frame.f_code.co_filename), line) for frame, line in traceback.walk_tb(exc.__traceback__)]
    lines = [f"{file.name}:{line}" for file, line in came if file.is_relative_to(OURS)]
    return " < ".join([type(exc).__name__, *lines[:-4:-1]])


class OurFault:
    """ASGI middleware: answers before the web server does, which would write all of the error into the log."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        begun = False

        async def answer(message: Message) -> None:
            nonlocal begun
            begun = True
            await send(message)

        try:
            await self.app(scope, receive, answer)
        except Exception as exc:  # noqa: BLE001 - whatever it is
            log.error("path=%r error=%s", scope["path"], place(exc))
            if begun:
                raise RuntimeError("the answer broke off") from None  # so that the app doesn't take it for complete
            await JSONResponse({"detail": OUR_FAULT}, 500)(scope, receive, send)
