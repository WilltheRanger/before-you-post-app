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
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

WEEK_S = 7 * 24 * 3600


@dataclass
class SlidingWindowLimiter:
    limit: int
    window_s: float
    clock: Callable[[], float] = time.time
    _hits: dict[str, deque] = field(default_factory=lambda: defaultdict(deque))
    _purged: float = 0.0

    def allow(self, key: str, uses: int = 1) -> bool:
        """Take ``uses`` from the allowance, all or none."""
        now = self.clock()
        if now - self._purged > self.window_s / 10:
            self._purged = now
            self.purge()  # or every device and photo ever seen stays in memory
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
    """Money set aside for one request, and what the request has really used of it."""

    guard: SpendGuard
    day: int
    estimate: float
    spent: float = 0.0

    def draw(self, usd: float) -> bool:
        """Right before a paid call: pay for it from what was set aside, or set more aside.
        False means the day's money is gone, and the call must not be made."""
        short = self.spent + usd - self.estimate
        if short > 1e-9:
            if not self.guard.can_spend(short):
                return False
            self.guard.record(short)
            self.estimate += short
        self.spent += usd
        return True

    def correct(self, usd: float) -> None:
        """The call turned out to cost ``usd`` more (or, below zero, less) than was drawn for it."""
        if math.isfinite(usd):
            self.spent = max(0.0, self.spent + usd)

    def settle(self, actual: float | None = None) -> None:
        """Give back what wasn't used: what was drawn, or ``actual`` for a request that drew nothing.
        Only the first call counts."""
        actual = self.spent if actual is None else actual
        self.guard._roll()
        if self.guard._day == self.day and math.isfinite(actual) and actual >= 0:
            self.guard._spent = max(0.0, self.guard._spent + actual - self.estimate)
        self.day = -1


# The request being served right now, for the wrappers in providers/budget.py. None outside a request.
paying: ContextVar[Reservation | None] = ContextVar("paying", default=None)


@contextmanager
def paid_from(reservation: Reservation) -> Iterator[None]:
    """Every paid call inside draws on this reservation. However the request ends (a result, an
    error, a phone that hung up), only what was used stays spent."""
    token = paying.set(reservation)
    try:
        yield
    finally:
        paying.reset(token)
        reservation.settle()
