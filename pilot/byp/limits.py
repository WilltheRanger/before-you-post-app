"""Abuse and spend limits, and where each one is kept.

On Modal the server runs in one container, which stops after a quiet minute.
What is only in memory starts again with the next one.

- The day's paid calls and dollars: here, and as plain totals in Supabase when
  SUPABASE_URL and SUPABASE_SECRET_KEY are set (``DailyBudget``), so a new
  container counts on from where the last one stopped.
- The weekly photo limit: in Supabase then (salted fingerprints only, kept 7
  days; see ``store.py``), and in memory for local runs.
- The hourly limit per device: only ever in memory. Keeping it would mean
  storing a key made from somebody's address. It slows one visitor down while
  the server is awake; the two daily totals are what bounds the cost.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections import defaultdict, deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Protocol
from uuid import UUID, uuid4

log = logging.getLogger("byp")

WEEK_S = 7 * 24 * 3600
WAIT_S = 2.0  # the longest that one visitor waits for the day's totals
REST_S = 60.0  # how long an answer about them is good for, and how long nobody waits after getting none
KEEP_S = 5.0  # between two updates of them while requests run; after a miss it doubles, up to REST_S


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
    """How many paid model calls are left today. The day starts at midnight UTC.

    None are left either for ``rest_s`` seconds after a service has said that our account can't pay. It would turn
    down every further call as well, so nothing is sent, and visitors hear at once that there are no checks for now.
    Then the next photo finds out whether somebody has added money."""

    daily_limit: int
    clock: Callable[[], float] = time.time
    others: int = 0  # made today by other runs of the server (``DailyBudget``)
    rest_s: float = 0.0
    _day: int = -1
    _used: int = 0
    _unpaid_until: float = -math.inf

    @property
    def unpaid(self) -> bool:
        return self.clock() < self._unpaid_until

    def turned_down(self) -> None:
        if self.rest_s > 0 and not self.unpaid:
            log.warning("our account can't pay for a model call: no checks for %.0f minutes", self.rest_s / 60)
        self._unpaid_until = self.clock() + self.rest_s

    def left(self) -> int:
        day = int(self.clock() // 86400)
        if day != self._day:
            self._day, self._used, self.others = day, 0, 0
        return 0 if self.unpaid else self.daily_limit - self._used - self.others

    def take(self, calls: int = 1) -> bool:
        if self.left() < calls:
            return False
        self._used += calls
        if tab := paying.get():
            tab.calls = max(0, tab.calls - calls)
        return True


@dataclass
class SpendGuard:
    """Global daily kill switch for API spend (estimated)."""

    daily_limit_usd: float
    clock: Callable[[], float] = time.time
    others: float = 0.0  # spent today by other runs of the server (``DailyBudget``)
    _day: int = -1
    _spent: float = 0.0

    def _roll(self) -> None:
        day = int(self.clock() // 86400)
        if day != self._day:
            self._day, self._spent, self.others = day, 0.0, 0.0

    def can_spend(self, estimate_usd: float = 0.0) -> bool:
        self._roll()
        return (
            math.isfinite(estimate_usd)
            and estimate_usd >= 0
            and self._spent + self.others + estimate_usd <= self.daily_limit_usd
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
        return self._spent + self.others


@dataclass
class Reservation:
    """Money set aside for one request, and what the request has really used of it."""

    guard: SpendGuard
    day: int
    estimate: float
    spent: float = 0.0
    calls: int = 0  # paid calls it is expected to make, less those it has made
    unpaid: int = 0  # calls it went without, because of the day's limits or because our account can't pay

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


class Unanswered(Exception):
    """The database didn't answer, or not with something we can use. The message is for the log."""


class DailyUse(Protocol):
    async def note_daily_use(self, run: UUID, day: date, calls: int, usd: float) -> tuple[int, float]:
        """Keep what this run of the server has used that day. Returns what its other runs have, or
        raises ``Unanswered``."""


class DailyBudget:
    """The day's two limits together, and their totals in the database.

    What a request usually takes is set aside and written down before its first paid call, and the answer says
    what the server's other runs have used. The rest follows every few seconds while requests run, without
    anybody waiting, and once more when the server stops. Every run writes its own totals so far, so one that
    is written twice counts once.

    Without an answer this process counts alone, from its own start, and says so in the log once. For a minute
    no visitor asks again. The server does, by itself, until all is written down.
    """

    def __init__(self, calls: CallBudget, spend: SpendGuard, store: DailyUse | None = None) -> None:
        self.calls, self.spend, self._store = calls, spend, store
        self._run = uuid4()
        self._open: list[Reservation] = []
        self._told: tuple[int, int, float] | None = None
        self._told_at = self._rest_until = -math.inf
        self._alone = False
        self._telling = asyncio.Lock()
        self._keeper: asyncio.Task | None = None

    def has(self, usd: float, calls: int) -> bool:
        """Whether the day still has this much, besides what is set aside."""
        room = self.spend.can_spend(usd) and self.calls.left() - self._expected() >= calls
        if not room:
            self._keep()  # another run may have given something back since we last heard
        return room

    async def reserve(self, usd: float, calls: int) -> Reservation | None:
        """Set aside what a request usually takes. None: the day doesn't have that much any more."""
        if not self.has(usd, calls) or (pending := self.spend.reserve(usd)) is None:
            return None
        pending.calls = calls
        self._open.append(pending)
        self._keep()
        try:
            await self._tell(waiting=True)
        except BaseException:  # the request was called off
            pending.settle()
            raise
        if self.has(0.0, 0):  # also with what the others used, if this is the first we hear of it
            return pending
        pending.settle()
        return None

    def _expected(self) -> int:
        """Paid calls that the requests now running have yet to make."""
        self.spend._roll()
        self._open = [r for r in self._open if r.day >= 0]  # a settled one has no day
        return sum(r.calls for r in self._open if r.day == self.spend._day)

    def _total(self) -> tuple[int, int, float]:
        """The day, and what this process has used of it or set aside."""
        expected = self._expected()
        self.calls.left()  # past midnight it starts again
        return self.spend._day, self.calls._used + expected, round(self.spend._spent, 4)

    async def _tell(self, waiting: bool = False) -> bool:
        """Write down our totals and hear the others'. False: the database can't say, or a visitor is ``waiting``
        and it couldn't a moment ago."""
        if self._store is None or (waiting and self.spend.clock() < self._rest_until):
            return False
        try:
            async with asyncio.timeout(WAIT_S), self._telling:
                now = self._total()
                if now == self._told and self.spend.clock() < self._told_at + REST_S:
                    return True  # somebody who was here before us has done it
                day = date(1970, 1, 1) + timedelta(days=now[0])
                self._told = None  # without an answer nobody knows which of the two is written down
                calls, usd = await self._store.note_daily_use(self._run, day, *now[1:])
        except (Unanswered, TimeoutError) as exc:
            self._rest_until = self.spend.clock() + REST_S
            if not self._alone:
                log.warning("the daily budget is in memory only: %s", str(exc) or f"no answer in {WAIT_S:g} s")
            self._alone = True
            return False
        self._told, self._told_at, self._alone = now, self.spend.clock(), False
        if self._total()[0] == now[0]:
            self.calls.others, self.spend.others = calls, usd
        return True

    def _keep(self) -> None:
        if self._store is not None and (self._keeper is None or self._keeper.done()):
            self._keeper = asyncio.create_task(self._keep_telling())

    async def _keep_telling(self) -> None:
        """Until no request runs and all is written down."""
        pause = KEEP_S
        while True:
            await asyncio.sleep(pause)
            heard = await self._tell()
            if heard and not self._open and self._total() == self._told:
                return
            pause = KEEP_S if heard else min(2 * pause, REST_S)

    async def finish(self) -> None:
        """When the server stops: write down now what would have followed."""
        if self._keeper and not self._keeper.done():
            await self._tell()
