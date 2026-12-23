"""The money for a run of the tests: what may still start, and what is paid for but not back yet."""

from __future__ import annotations

import asyncio
import json
import math
import os
from collections import Counter, defaultdict, deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Any

from byp.providers.ask import stopped

Attempt = tuple[str, str, str, int]  # photo, version, attacker, run
UPLOAD = "upload-"  # how a batch is called in the book until its receipt is back

ENOUGH = 5  # attempts that have to be back before their price says anything about the next
RECENT = 50
MARGIN = 1.2  # the next may cost this much more
GUESS_USD = 0.10  # until enough are back. Half a cent to nine cents is usual
FIRST = 20  # of those that go together: sent ahead of the others, to learn what one costs
FEW = 10  # with money for fewer than this it isn't worth another hour's wait
HOPELESS = 8  # attempts in a row without an answer: no use in making more


class Purse:
    """What a run may spend. An attempt's price is only known when it is back, so the usual one is set aside for
    each that is out, and what is left decides whether another can start. A limit of 0 is none."""

    def __init__(self, limit_usd: float = 0.0, *, first_estimate: float | None = None) -> None:
        self.limit = limit_usd or math.inf
        self.first_estimate = first_estimate
        self.spent = 0.0
        self.out: Counter[str] = Counter()  # attempts, by attacker
        self._costs: dict[str, list[float]] = defaultdict(list)

    def learn(self, attacker: str, usd: float) -> None:
        """What an attempt cost, in this run or an earlier one."""
        if usd > 0:  # an error is free and says nothing about the price
            self._costs[attacker].append(usd)

    def pay(self, attacker: str, usd: float) -> None:
        self.spent += usd
        self.learn(attacker, usd)

    def usual(self, attacker: str) -> float | None:
        """What an attempt costs, or None while too few are back to say."""
        costs = self._costs[attacker][-RECENT:]
        return mean(costs) if len(costs) >= ENOUGH else None

    def _set_aside(self, attacker: str) -> float:
        usual = self.usual(attacker)
        return (self.first_estimate or GUESS_USD) if usual is None else MARGIN * usual

    def enough_for(self, attacker: str, wanted: int) -> int:
        """How many of the wanted attempts can start. With nothing out, the last of the money goes to one more."""
        left = self.limit - self.spent - sum(n * self._set_aside(a) for a, n in self.out.items())
        if left <= 0 or math.isinf(left):
            return wanted if left > 0 else 0
        last_try = int(self.first_estimate is None and not self.out.total())
        return min(wanted, max(int(left / self._set_aside(attacker)), last_try))


@dataclass
class Lane:
    """One attacker's attempts, in the order they are made."""

    name: str
    waiting: deque[Any]
    make: Callable[[list[Any]], Awaitable[bool]]  # and record what comes back. False: no use in making more
    at_once: int = 1
    together: bool = False  # all that there is money for in one go, instead of one by one

    def next(self, purse: Purse, going: int) -> list[Any]:
        """What to make now, while so many are going already."""
        if going >= self.at_once:
            return []
        n = purse.enough_for(self.name, len(self.waiting) if self.together else min(1, len(self.waiting)))
        if self.together and purse.limit < math.inf:
            if purse.usual(self.name) is None:
                n = min(n, FIRST)
            elif n < min(FEW, len(self.waiting)):
                n = 0
        return [self.waiting.popleft() for _ in range(n)]


async def run_lanes(lanes: list[Lane], purse: Purse) -> None:
    """Make the attempts, for as long as there is money."""
    out: dict[asyncio.Task[None], Lane] = {}
    stop = asyncio.Event()
    stopped.set(stop)  # every attempt gets to see it

    async def go(lane: Lane, attempts: list[Any]) -> None:
        try:
            if not await lane.make(attempts):
                lane.waiting.clear()
        finally:
            purse.out[lane.name] -= len(attempts)

    try:
        while True:
            for lane in lanes:
                while attempts := lane.next(purse, sum(other is lane for other in out.values())):
                    purse.out[lane.name] += len(attempts)
                    out[asyncio.create_task(go(lane, attempts))] = lane
            if not out:
                return
            for task in (await asyncio.wait(out, return_when=asyncio.FIRST_COMPLETED))[0]:
                del out[task]
                task.result()
    finally:  # something is still out only after a crash or Ctrl-C
        stop.set()  # what was turned away isn't tried again
        single = {task for task, lane in out.items() if not lane.together}
        for task in out.keys() - single:
            task.cancel()  # what went together is in the book
        if single:
            _, paid = await asyncio.wait(single, timeout=1)
            if paid:
                print(f"waiting for {len(paid)} answers that are already paid for (Ctrl-C again to lose them)")
        await asyncio.gather(*out, return_exceptions=True)


def sum_up(purse: Purse, left: Counter[str], things: str) -> None:
    """Say how a run ended. ``left``: how many have no answer yet, by attacker."""
    print(f"done; estimated spend ${purse.spent:.2f}")
    if left.total():
        usual = [purse.usual(name) for name in left]
        more = "" if None in usual else f", about ${sum(n * usd for n, usd in zip(left.values(), usual)):.2f} more"
        print(f"{left.total()} {things} left{more}; run again to go on")


class Book:
    """Which attempts are in which batch, in a file. They are paid for, whatever happens to the script that sent them."""

    def __init__(self, file: Path) -> None:
        self.file = file

    @classmethod
    def beside(cls, results: Path) -> Book:
        return cls(results.with_suffix(".batches.json"))

    def batches(self) -> dict[str, list[Attempt]]:
        """All that is out, whichever run sent it."""
        if not self.file.exists():
            return {}
        return {batch: [tuple(a) for a in sent] for batch, sent in json.loads(self.file.read_text()).items()}

    def add(self, batch: str, sent: list[Attempt], instead_of: str | None = None) -> None:
        self._write({b: s for b, s in self.batches().items() if b != instead_of} | {batch: sent})

    def drop(self, batch: str) -> None:
        self._write({b: sent for b, sent in self.batches().items() if b != batch})

    def _write(self, batches: dict[str, list[Attempt]]) -> None:
        half = self.file.with_suffix(".half")
        half.write_text(json.dumps(batches))
        os.replace(half, self.file)  # a script that is stopped halfway leaves the old list, not half of the new one
