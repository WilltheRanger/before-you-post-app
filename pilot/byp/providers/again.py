"""A second try for a model that is slow to answer, or answers something we can't use.

One check looks at a photo five times at once and needs every answer. So one stuck request used to hold
the whole check up for a minute and then turn it into "couldn't check", and the photo only gets two
checks a week. Now a question that hasn't been answered after a few seconds is asked again beside the
first, the first usable answer counts, and the other request is dropped.

Two tries at most, each paid for on its own. A refusal or a safety block is an answer and stands. So does
an error the service itself reports: ``ask`` has already tried those again. Image edits get no second try
here, because they are slow by nature and cost twenty times as much.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any, TypeVar

from .base import Status

DAILY_LIMIT = "daily_limit"  # what a call says when today's limits didn't allow it
T = TypeVar("T", bound=Any)  # a dataclass with a status, a detail and a cost_usd


def _worth_another(answer: T) -> bool:
    return answer.detail != DAILY_LIMIT and not answer.detail.startswith("http_")


async def second_try(ask: Callable[[], Awaitable[T]], after_s: float) -> T:
    """The answer to ``ask``, asked twice if need be. ``after_s`` 0 or less: only ever asked once."""
    if after_s <= 0:
        return await ask()
    answers: list[T] = []
    waiting = {asyncio.create_task(ask())}
    only_one = True
    try:
        while waiting:
            done, waiting = await asyncio.wait(
                waiting, timeout=after_s if only_one else None, return_when=asyncio.FIRST_COMPLETED
            )
            answers += [task.result() for task in done]
            if any(a.status is not Status.ERROR for a in answers):
                break
            if only_one and (not done or _worth_another(answers[-1])):
                waiting.add(asyncio.create_task(ask()))
                only_one = False
    finally:
        for task in waiting:
            task.cancel()
    best = next((a for a in answers if a.status is not Status.ERROR), None)
    if best is None:  # two failures: the one that could still make out some of the clues
        best = max(answers, key=lambda a: len(getattr(a, "clues", ())))
    return best if len(answers) == 1 else replace(best, cost_usd=sum(a.cost_usd for a in answers))
