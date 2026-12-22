"""The spot-the-edit test: adults see a photo and the copy we edited, and pick the edited one.

``eval/spot_the_edit.py`` makes the page and adds up the picks. This shows the page at /spot and keeps the picks in
Supabase: which pair, right or wrong, how many seconds they looked, and a random number that the page makes for one
person's go. No name, no address, and nobody sends a photo.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .limits import SlidingWindowLimiter
from .store import SupabaseStore

# Enough for a room full of people behind one address, and too little to fill the table.
PICKS_PER_HOUR = 1200
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


class Pick(BaseModel):
    pair: str
    right: bool
    seconds: int = Field(ge=0, le=3600)


class Picks(BaseModel):
    test: UUID
    picks: list[Pick] = Field(min_length=1, max_length=40)


class Page(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers.update(HEADERS)
        return response


def add_spot_test(app: FastAPI, folder: Path, store: SupabaseStore | None, client_key: Callable[[Request], str]) -> None:
    pairs = {p["id"] for p in json.loads((folder / "pairs.json").read_text())["pairs"]}
    per_client = SlidingWindowLimiter(limit=PICKS_PER_HOUR, window_s=3600)

    @app.post("/v1/spot")
    async def spot(body: Picks, request: Request):
        if not all(p.pair in pairs for p in body.picks):
            raise HTTPException(400, "no such pair")
        if not per_client.allow(client_key(request), len(body.picks)):
            raise HTTPException(429, "too many picks from this address")
        # The page keeps what wasn't saved and hands it in again, so a second copy of a pick doesn't count.
        if store is None or not await store.save_picks(body.test, [p.model_dump() for p in body.picks]):
            raise HTTPException(503, "the picks couldn't be saved")
        return {"saved": len(body.picks)}

    app.mount("/spot", Page(directory=folder, html=True), name="spot")
