"""What the server keeps, in Supabase (tables in ``supabase/migrations``).

1. The weekly photo limit: salted photo fingerprints, kept 7 days, through the
   ``take_photo_slot`` RPC. It holds across containers and restarts, which the
   in-memory limiter in ``limits.py`` can't.
2. Daily counts per band, through the ``count_check`` RPC. No per-check rows.
3. How many paid calls each run of the server has made in a day, and for how
   many dollars, through the ``note_daily_use`` RPC, for the daily limits.
4. When accounts are on (``accounts.py``): the accounts, in Supabase Auth, and
   salted keys for the login limits, kept a day.
5. While the spot-the-edit test runs (``spot.py``), what people picked in it,
   through the ``save_spot_picks`` RPC.

Nothing else is sent: no photos, locations, guesses, distances, model text or
OCR text. The service key comes from ``SUPABASE_SECRET_KEY`` and is never
logged.

Without ``SUPABASE_URL`` and ``SUPABASE_SECRET_KEY`` the server falls back to
the in-memory limiter and keeps no counts (local runs and tests). With them
set, a Supabase outage fails the photo limit closed: no result is shown without
it. ``/v1/check`` is refused for now, and ``/v1/fix`` hands the fixed photo back
unscored. The daily limits then go by what this process has used itself. Counts
are best effort, and no answer waits for them.
"""

from __future__ import annotations

import logging
import math
from datetime import date
from typing import Protocol
from uuid import UUID

import httpx

from .limits import SlidingWindowLimiter, Unanswered

log = logging.getLogger("byp")

BANDS = {"block", "town", "far", "unknown"}


class PhotoSlots(Protocol):
    async def take(self, fp: str, uses: int) -> bool | None:
        """True if this photo may have ``uses`` more scored checks this week (and takes them),
        False if it hit its limit, None if the store couldn't answer."""


class MemoryPhotoSlots:
    """The in-memory limiter, for runs without Supabase."""

    def __init__(self, limiter: SlidingWindowLimiter) -> None:
        self.limiter = limiter

    async def take(self, fp: str, uses: int) -> bool | None:
        return self.limiter.allow(fp, uses)


class SupabaseStore:
    def __init__(
        self,
        *,
        url: str,
        key: str,
        per_week: int,
        client: httpx.AsyncClient | None = None,
        timeout_s: float = 5.0,
    ) -> None:
        if not url or not key:
            raise ValueError("SUPABASE_URL and SUPABASE_SECRET_KEY are both needed")
        self._rpc = f"{url.rstrip('/')}/rest/v1/rpc"
        self._headers = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        self.per_week = per_week
        self._client = client or httpx.AsyncClient(timeout=timeout_s)

    async def _ask(self, fn: str, body: dict) -> httpx.Response:
        try:
            resp = await self._client.post(f"{self._rpc}/{fn}", json=body, headers=self._headers)
        except httpx.HTTPError as exc:
            raise Unanswered(f"store fn={fn} error={type(exc).__name__}") from None
        if resp.status_code >= 300:
            raise Unanswered(f"store fn={fn} status={resp.status_code}")
        return resp

    async def _call(self, fn: str, body: dict) -> httpx.Response | None:
        try:
            return await self._ask(fn, body)
        except Unanswered as exc:
            log.warning("%s", exc)
            return None

    async def take(self, fp: str, uses: int) -> bool | None:
        """All or none: a comparison takes two slots, so the first must leave room for the second."""
        for i in range(uses):
            # The i-th slot needs (uses - i - 1) more free after it.
            resp = await self._call("take_photo_slot", {"p_fp": fp, "p_limit": self.per_week - (uses - i - 1)})
            if resp is None:
                return None
            try:
                ok = resp.json()
            except ValueError:
                return None
            if ok is not True:
                return False
        return True

    async def count(self, band: str, passed: bool, after_fix: bool) -> None:
        if band not in BANDS:
            return
        # The table refuses a pass that isn't far; the rules never make one, but don't send it.
        await self._call(
            "count_check", {"p_band": band, "p_passed": bool(passed and band == "far"), "p_after_fix": after_fix}
        )

    async def note_daily_use(self, run: UUID, day: date, calls: int, usd: float) -> tuple[int, float]:
        """``limits.DailyUse``. A 404 means that the migration for it hasn't been applied yet."""
        body = {"p_day": day.isoformat(), "p_run": str(run), "p_calls": calls, "p_usd": usd}
        resp = await self._ask("note_daily_use", body)
        try:
            (others,) = resp.json()
            calls, usd = int(others["calls"]), float(others["usd"])
        except (ValueError, TypeError, KeyError, OverflowError):
            calls, usd = -1, 0.0
        if calls < 0 or not 0 <= usd < math.inf:
            raise Unanswered("store fn=note_daily_use answer=unreadable")
        return calls, usd

    async def save_picks(self, test: UUID, picks: list[dict]) -> bool:
        """What one person picked in the spot-the-edit test. A pair they already picked in stays as it was."""
        return await self._call("save_spot_picks", {"p_test": str(test), "p_picks": picks}) is not None


class NoCounts:
    async def count(self, band: str, passed: bool, after_fix: bool) -> None:
        return None
