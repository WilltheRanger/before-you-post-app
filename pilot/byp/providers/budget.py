"""Checks the day's limits right before every paid model call.

Two limits: how many calls a day, and how much money. The endpoints also check
both up front so people get a clear message, and set a typical amount aside.
This is the backstop: each call draws its price from that amount first, and a
busier photo sets more aside as it goes, so the daily cap holds without every
fix holding its worst case. A check that runs out halfway comes back as an
error, which the rules treat as "unknown", never as a pass.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TypeVar

from ..limits import CallBudget, paying
from .again import DAILY_LIMIT as DETAIL
from .again import second_try
from .base import Attacker, AttackResult, Scorer, ScoreResult, Status
from .decisions import EST_COST_PER_REQUEST_USD
from .editor import EST_COST_PER_EDIT_USD, EST_COST_PER_SHEET_USD, EditResult
from .gemini_flash import EST_COST_PER_CALL_USD
from .planner import EST_COST_PER_PLAN_USD, Plan
from .reader import EST_COST_PER_READ_USD
from .spotter import EST_COST_TOGETHER_USD, Looks, Spotted

T = TypeVar("T")


async def paid(
    budget: CallBudget, usd: float, call: Callable[[], Awaitable[T]], cost: Callable[[T], float], calls: int = 1
) -> T | None:
    """Make one paid call if today's limits allow it. None: they don't, and nothing was sent."""
    tab = paying.get()
    if budget.left() < calls or (tab is not None and not tab.draw(usd)):
        return None
    budget.take(calls)
    # A call that is cut off keeps its estimate: it may still be billed.
    out = await call()
    if tab is not None:
        tab.correct(cost(out) - usd)
    return out


class BudgetedAttacker:
    def __init__(self, inner: Attacker, budget: CallBudget, calls: int = 1, usd: float = EST_COST_PER_CALL_USD) -> None:
        self.name = inner.name
        self._inner, self._budget = inner, budget
        self.calls, self.usd = calls, usd  # the most one attack can take

    async def attack(self, image_jpeg: bytes, *, ocr_texts: list[str]) -> AttackResult:
        out = await paid(
            self._budget,
            self.usd,
            lambda: self._inner.attack(image_jpeg, ocr_texts=ocr_texts),
            lambda r: r.cost_usd,
            self.calls,
        )
        return out or AttackResult(status=Status.ERROR, detail=DETAIL)


class BudgetedScorer:
    """``again_s``, here and below: how long to wait for an answer before asking a second time."""

    def __init__(self, inner: Scorer, budget: CallBudget, again_s: float = 0.0) -> None:
        self.name = inner.name
        self._inner, self._budget, self._again_s = inner, budget, again_s

    async def score(self, image_jpeg: bytes, **kwargs) -> ScoreResult:
        async def once() -> ScoreResult:
            out = await paid(
                self._budget,
                EST_COST_PER_REQUEST_USD,
                lambda: self._inner.score(image_jpeg, **kwargs),
                lambda r: r.cost_usd,
            )
            return out or ScoreResult(status=Status.ERROR, detail=DETAIL)

        return await second_try(once, self._again_s)


class BudgetedPlanner:
    def __init__(self, inner, budget: CallBudget, again_s: float = 0.0) -> None:
        self.name = inner.name
        self._inner, self._budget, self._again_s = inner, budget, again_s

    async def plan(self, rgb, candidates, decoys, grid_cutoff=None) -> Plan:
        async def once() -> Plan:
            out = await paid(
                self._budget,
                EST_COST_PER_PLAN_USD,
                lambda: self._inner.plan(rgb, candidates, decoys, grid_cutoff=grid_cutoff),
                lambda r: r.cost_usd,
            )
            return out or Plan(status=Status.ERROR, detail=DETAIL)

        return await second_try(once, self._again_s)


class BudgetedEditor:
    def __init__(self, inner, budget: CallBudget) -> None:
        self.name = inner.name
        self._inner, self._budget = inner, budget

    async def edit(self, rgb, edits, decoy, letters=()) -> EditResult:
        out = await paid(
            self._budget,
            EST_COST_PER_EDIT_USD,
            lambda: self._inner.edit(rgb, edits, decoy, letters),
            lambda r: r.cost_usd,
        )
        return out or EditResult(status=Status.ERROR, detail=DETAIL)

    async def edit_sheet(self, parts, decoy) -> list[EditResult]:
        out = await paid(
            self._budget,
            EST_COST_PER_SHEET_USD,
            lambda: self._inner.edit_sheet(parts, decoy),
            lambda results: sum(r.cost_usd for r in results),
        )
        return out or [EditResult(status=Status.ERROR, detail=DETAIL)] * len(parts)


READ_TRIES = 2


class BudgetedReader:
    """An unread stand-in is never kept: without a reading it is lettered again, and then made plain. That
    costs ten times what reading it a second time does, so a reading that failed is asked for once more."""

    def __init__(self, inner, budget: CallBudget) -> None:
        self.name = inner.name
        self._inner, self._budget = inner, budget

    async def confirm(self, rgb, boxes, expected):
        if not boxes:
            return Status.OK, [], 0.0
        call = lambda: self._inner.confirm(rgb, boxes, expected)  # noqa: E731
        out = await paid(self._budget, EST_COST_PER_READ_USD, call, lambda r: r[2])
        return out or (Status.ERROR, [False] * len(boxes), 0.0)

    async def read(self, rgb, boxes, expected=()):
        if not boxes:
            return Status.OK, [], 0.0
        call = lambda: self._inner.read(rgb, boxes, expected)  # noqa: E731
        cost = 0.0
        for _ in range(READ_TRIES):
            out = await paid(self._budget, EST_COST_PER_READ_USD, call, lambda r: r[2])
            if out is None:
                break
            status, reads, usd = out
            cost += usd
            if status is Status.OK:
                return status, reads, cost
        return Status.ERROR, [None] * len(boxes), cost


class BudgetedSpotter:
    def __init__(self, inner, budget: CallBudget, again_s: float = 0.0) -> None:
        self.name = inner.name
        self._inner, self._budget, self._again_s = inner, budget, again_s

    async def spot(self, rgb) -> Spotted:
        async def once() -> Spotted:
            out = await paid(self._budget, EST_COST_PER_CALL_USD, lambda: self._inner.spot(rgb), lambda r: r.cost_usd)
            return out or Spotted(Status.ERROR, detail=DETAIL)

        return await second_try(once, self._again_s)

    async def spot_together(self, pictures) -> Looks:
        async def once() -> Looks:
            call = lambda: self._inner.spot_together(pictures)  # noqa: E731
            out = await paid(self._budget, EST_COST_TOGETHER_USD, call, lambda r: r.cost_usd)
            failed = Spotted(Status.ERROR, detail=DETAIL)
            return out or Looks(failed.status, [failed] * len(pictures), detail=DETAIL)

        return await second_try(once, self._again_s)
