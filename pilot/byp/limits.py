"""Abuse and spend limits, in memory.

These hold per process. On Modal the check function is capped at one
container for the pilot. When SUPABASE_URL and SUPABASE_SECRET_KEY are set,
the weekly photo limit lives in Supabase instead (salted fingerprints only,
kept 7 days; see ``store.py``), and the in-memory one is the fallback for
local runs.
"""

from __future__ import annotations

import math
import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass, field

WEEK_S = 7 * 24 * 3600


@dataclass
class SlidingWindowLimiter:
    limit: int
    window_s: float
    clock: Callable[[], float] = time.time
    _hits: dict[str, deque] = field(default_factory=lambda: defaultdict(deque))

    def allow(self, key: str, uses: int = 1) -> bool:
        """Take ``uses`` from the allowance, all or none."""
        now = self.clock()
        q = self._hits[key]
        while q and q[0] <= now - self.window_s:
            q.popleft()
        if len(q) + uses > self.limit:
            return False
        q.extend([now] * uses)
        return True

    def purge(self) -> None:
        now = self.clock()
        for key in list(self._hits):
            q = self._hits[key]
            while q and q[0] <= now - self.window_s:
                q.popleft()
            if not q:
                del self._hits[key]


def photo_limiter(per_week: int, clock: Callable[[], float] = time.time) -> SlidingWindowLimiter:
    """Scored checks per photo fingerprint per week. Keys are salted HMACs."""
    return SlidingWindowLimiter(limit=per_week, window_s=WEEK_S, clock=clock)


def client_limiter(per_hour: int, clock: Callable[[], float] = time.time) -> SlidingWindowLimiter:
    return SlidingWindowLimiter(limit=per_hour, window_s=3600, clock=clock)


@dataclass
class CallBudget:
    """How many paid model calls are left today. The day starts at midnight UTC."""

    daily_limit: int
    clock: Callable[[], float] = time.time
    _day: int = -1
    _used: int = 0

    def left(self) -> int:
        day = int(self.clock() // 86400)
        if day != self._day:
            self._day, self._used = day, 0
        return self.daily_limit - self._used

    def take(self, calls: int = 1) -> bool:
        if self.left() < calls:
            return False
        self._used += calls
        return True


@dataclass
class SpendGuard:
    """Global daily kill switch for API spend (estimated)."""

    daily_limit_usd: float
    clock: Callable[[], float] = time.time
    _day: int = -1
    _spent: float = 0.0

    def _roll(self) -> None:
        day = int(self.clock() // 86400)
        if day != self._day:
            self._day, self._spent = day, 0.0

    def can_spend(self, estimate_usd: float = 0.0) -> bool:
        self._roll()
        return (
            math.isfinite(estimate_usd)
            and estimate_usd >= 0
            and self._spent + estimate_usd <= self.daily_limit_usd
        )

    def record(self, usd: float) -> None:
        self._roll()
        self._spent += max(0.0, usd)

    def reserve(self, estimate: float) -> Reservation | None:
        """Include in-flight calls in the cap, even on timeout or cancellation."""
        if estimate < 0 or not self.can_spend(estimate):
            return None
        self.record(estimate)
        return Reservation(self, self._day, estimate)

    @property
    def spent_today(self) -> float:
        self._roll()
        return self._spent


@dataclass
class Reservation:
    guard: SpendGuard
    day: int
    estimate: float

    def settle(self, actual: float) -> None:
        self.guard._roll()
        if self.guard._day == self.day and math.isfinite(actual) and actual >= 0:
            self.guard._spent = max(0.0, self.guard._spent + actual - self.estimate)
        self.day = -1
