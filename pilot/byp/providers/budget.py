"""Checks the daily call budget right before every paid model call.

The endpoints also check it up front so people get a clear message. This is
the backstop: a check that runs out halfway comes back as an error, which the
rules treat as "unknown", never as a pass.
"""

from __future__ import annotations

from ..limits import CallBudget
from .base import AttackResult, Attacker, Scorer, ScoreResult, Status

DETAIL = "daily_call_limit"


class BudgetedAttacker:
    def __init__(self, inner: Attacker, budget: CallBudget, calls: int = 1) -> None:
        self.name = inner.name
        self._inner, self._budget = inner, budget
        self.calls = calls  # the most model calls one attack can make

    async def attack(self, image_jpeg: bytes, *, ocr_texts: list[str]) -> AttackResult:
        if not self._budget.take(self.calls):
            return AttackResult(status=Status.ERROR, detail=DETAIL)
        return await self._inner.attack(image_jpeg, ocr_texts=ocr_texts)


class BudgetedScorer:
    def __init__(self, inner: Scorer, budget: CallBudget) -> None:
        self.name = inner.name
        self._inner, self._budget = inner, budget

    async def score(self, image_jpeg: bytes, **kwargs) -> ScoreResult:
        if not self._budget.take():
            return ScoreResult(status=Status.ERROR, detail=DETAIL)
        return await self._inner.score(image_jpeg, **kwargs)


class BudgetedPlanner:
    def __init__(self, inner, budget: CallBudget) -> None:
        self.name = inner.name
        self._inner, self._budget = inner, budget

    async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
        from .planner import Plan

        if not self._budget.take():
            return Plan(status=Status.ERROR, detail=DETAIL)
        return await self._inner.plan(rgb, candidates, decoys, grid_cutoff=grid_cutoff)


class BudgetedEditor:
    def __init__(self, inner, budget: CallBudget) -> None:
        self.name = inner.name
        self._inner, self._budget = inner, budget

    async def edit(self, rgb, edits, decoy, letters=()):
        from .editor import EditResult

        if not self._budget.take():
            return EditResult(status=Status.ERROR, detail=DETAIL)
        return await self._inner.edit(rgb, edits, decoy, letters)


class BudgetedReader:
    def __init__(self, inner, budget: CallBudget) -> None:
        self.name = inner.name
        self._inner, self._budget = inner, budget

    async def confirm(self, rgb, boxes, expected):
        if not boxes:
            return Status.OK, [], 0.0
        if not self._budget.take():
            return Status.ERROR, [False] * len(boxes), 0.0  # unread stand-ins are blanked, never kept
        return await self._inner.confirm(rgb, boxes, expected)

    async def read(self, rgb, boxes, expected=()):
        if not boxes:
            return Status.OK, [], 0.0
        if not self._budget.take():
            return Status.ERROR, [None] * len(boxes), 0.0  # unread stand-ins are made plain, never kept
        return await self._inner.read(rgb, boxes, expected)


class BudgetedSpotter:
    def __init__(self, inner, budget: CallBudget) -> None:
        self.name = inner.name
        self._inner, self._budget = inner, budget

    async def spot(self, rgb):
        from .spotter import Spotted

        if not self._budget.take():
            return Spotted(Status.ERROR, detail=DETAIL)
        return await self._inner.spot(rgb)
