"""The spot-the-edit test: adults see a photo and the copy we edited, and pick the edited one.

``eval/spot_the_edit.py`` makes the page and adds up the picks. This shows the page at /spot, which doesn't know the
answers, and scores the picks. It keeps them in Supabase: which pair, right or wrong, how many seconds they looked, and
a random number that the page makes for one person's go. No name, no address, and nobody sends a photo.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .limits import SlidingWindowLimiter
from .store import SupabaseStore

log = logging.getLogger("byp")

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
    photo: str
    seconds: int = Field(ge=0, le=3600)


class Picks(BaseModel):
    test: UUID
    picks: list[Pick] = Field(min_length=1, max_length=40)


class Page(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers.update(HEADERS)
        return response


def answer(pair: dict) -> dict:
    """What somebody hears about a pair in the end."""
    return {"pair": pair["id"], "credit": pair.get("credit")} | {k: pair[k] for k in ("edited", "blurred", "changed")}


def add_spot_test(app: FastAPI, folder: Path, store: SupabaseStore | None, client_key: Callable[[Request], str]) -> None:
    if not (folder / "page").is_dir():
        log.error("no spot test: the page in %s has the answers in it. Run python -m eval.spot_the_edit again", folder)
        return
    test = json.loads((folder / "pairs.json").read_text())
    pairs = {p["id"]: p for p in test["pairs"]}
    per_client = SlidingWindowLimiter(limit=PICKS_PER_HOUR, window_s=3600)

    def admit(picks: list[Pick], request: Request, uses: int) -> None:
        if not all(p.pair in pairs and p.photo in (pairs[p.pair]["untouched"], pairs[p.pair]["edited"]) for p in picks):
            raise HTTPException(400, "no such pair")
        if not per_client.allow(client_key(request), uses):
            raise HTTPException(429, "too many picks from this address")

    @app.post("/v1/spot")
    async def spot(body: Picks, request: Request):
        admit(body.picks, request, len(body.picks))
        scored = [{"pair": p.pair, "right": p.photo == pairs[p.pair]["edited"], "seconds": p.seconds} for p in body.picks]
        # The page keeps what wasn't saved and hands it in again, so a second copy of a pick doesn't count.
        if store is None or not await store.save_picks(body.test, scored):
            raise HTTPException(503, "the picks couldn't be saved")
        return {"saved": len(body.picks)}

    @app.post("/v1/spot/answers")
    async def answers(body: Picks, request: Request):
        if len({p.pair for p in body.picks}) < test["each"] + test["checks"]:
            raise HTTPException(400, "the answers come after the last pair")
        admit(body.picks, request, 1)
        return {"answers": [answer(pairs[p.pair]) for p in body.picks]}

    # Only this folder. The answers lie beside it.
    app.mount("/spot", Page(directory=folder / "page", html=True), name="spot")
