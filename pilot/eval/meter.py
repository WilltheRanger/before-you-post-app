"""A stop for what paid runs may cost together.

A budget in the other scripts decides whether to start another photo, going by what the last ones cost. This one stands
right before Google. Every request is counted before it leaves, with twice the most that one of its kind has ever cost
us. If that doesn't fit under the limit, it isn't sent, and whoever asked gets what an empty account would say: HTTP 402.
When the answer is there, its real price takes the place of that guess.

Everything is written down in a small database first. So the limit holds over several runs, side by side or one after
the other, and over a crash: a request that nobody saw the answer to counts in full.

When Google is busy or the connection is gone, a request gets some minutes here before anybody hears of it. The app gives
up sooner, because a person is waiting. An account that can't pay is a reason to stop, like the limit.

    with Meter(Path("out/thursday/google.sqlite"), limit_usd=11).listening():
        check = build_pipeline(settings)
"""

from __future__ import annotations

import asyncio
import json
import math
import sqlite3
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx

from byp.limits import Reservation, paying
from byp.providers.ask import BUSY, TODAY_S, asked_to_wait
from byp.providers.prices import decision_cost, lost_cost, price_of, reply_cost

PAID = (":generateContent", "/decisions")
# The most in 430 answers up to Dec 23: 12 cents with a picture, 1.3 in words, 0.3 for a decision.
MOST_USD = {"picture": 0.25, "words": 0.03, "decision": 0.01}
BUSY_WAITS_S = (10.0, 30.0, 60.0, 120.0)
# None of these is about the photo, and the next one would get the same answer.
ACCOUNT = {401: "Google doesn't take the key", 402: "there are no credits left", 403: "Google doesn't allow this to the key"}


def model_of(request: httpx.Request) -> str:
    name = request.url.path.rsplit("/", 1)[-1]
    return json.loads(request.content)["model"] if name == "decisions" else name.partition(":")[0]


def price(model: str, said: dict, *, unknown: float) -> float:
    """What an answer cost, by its own account."""
    if "usageMetadata" in said:
        return reply_cost(model, said["usageMetadata"], unknown=unknown)
    return decision_cost(model, said, unknown=unknown)


def paints(model: str) -> bool:
    price = price_of(model)
    return bool(price and price.image_out)


def most(model: str) -> float:
    """What to count for a request until its answer is there. Nobody knows what a model without a price costs."""
    price = price_of(model)
    if price is None:
        return float("inf")
    return MOST_USD["picture" if price.image_out else "words" if price.text_out else "decision"]


@contextmanager
def listening(reply: Callable[[httpx.Request, Callable[[], Awaitable[httpx.Response]]], Awaitable[httpx.Response]]) -> Iterator[None]:
    """Every client made inside asks ``reply`` first. It gets the request, and a function that really sends it."""
    real = httpx.AsyncClient

    class Heard(real):
        async def send(self, request: httpx.Request, **kwargs) -> httpx.Response:
            return await reply(request, lambda: super(Heard, self).send(request, **kwargs))

    httpx.AsyncClient = Heard
    try:
        yield
    finally:
        httpx.AsyncClient = real


class Meter:
    def __init__(self, file: Path, limit_usd: float, *, pictures_usd: float = math.inf, rest_usd: float = math.inf) -> None:
        """``pictures_usd`` and ``rest_usd`` are for a run with two keys: a limit for each of them, besides the one for both."""
        file.parent.mkdir(parents=True, exist_ok=True)
        self.limit_usd = limit_usd
        self._each = {True: pictures_usd, False: rest_usd}
        self.stopped: list[Reservation | None] = []  # whose requests went nowhere: over the limit, or an account that can't pay
        self.why = ""
        self._out = 0
        self._back = asyncio.Condition()
        self._db = sqlite3.connect(file, isolation_level=None, timeout=60)
        self._db.execute("CREATE TABLE IF NOT EXISTS asked (id INTEGER PRIMARY KEY, model TEXT, most REAL, cost REAL)")

    @property
    def spent_usd(self) -> float:
        """What all the runs have paid, with the most for every request that has no answer (yet)."""
        return self._db.execute("SELECT total(coalesce(cost, most)) FROM asked").fetchone()[0]

    def _spent_on(self, pictures: bool) -> float:
        rows = self._db.execute("SELECT model, total(coalesce(cost, most)) FROM asked GROUP BY model").fetchall()
        return sum(usd for model, usd in rows if paints(model) is pictures)

    def listening(self):
        return listening(self._reply)

    def _stop(self, why: str) -> None:
        self.stopped.append(paying.get())
        self.why = why

    def _take(self, model: str, usd: float) -> int | None:
        """Write the request down, if it fits. One run at a time gets to look and write."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            mine = paints(model)
            if self.spent_usd + usd > self.limit_usd or self._spent_on(mine) + usd > self._each[mine]:
                return None
            return self._db.execute("INSERT INTO asked (model, most) VALUES (?, ?)", (model, usd)).lastrowid
        finally:
            self._db.execute("COMMIT")

    async def _reply(self, request: httpx.Request, online: Callable[[], Awaitable[httpx.Response]]) -> httpx.Response:
        if not request.url.path.endswith(PAID):
            return await online()  # the map
        model = model_of(request)
        usd = most(model)
        async with self._back:
            while (n := self._take(model, usd)) is None:
                if not self._out:
                    self._stop("the limit is reached")
                    return httpx.Response(402, json={"error": {"message": "this test's limit is reached"}}, request=request)
                await self._back.wait()  # an answer costs less than was set aside for it, so there may be room then
            self._out += 1
        cost = None  # nobody has seen an answer: it stays at the most
        try:
            for wait in (*BUSY_WAITS_S, None):
                asked = 0.0
                try:
                    resp = await online()
                    await resp.aread()
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    if wait is None:
                        raise
                else:
                    asked = asked_to_wait(resp) if resp.status_code in BUSY else 0.0
                    if wait is None or resp.status_code not in BUSY or asked > TODAY_S:
                        break
                cost = 0.0  # Google charges nothing for an error, and there is nothing on its way now
                await asyncio.sleep(max(wait, asked))
                cost = None
            cost = price(model, resp.json(), unknown=usd) if resp.status_code == 200 else 0.0
            if why := ACCOUNT.get(resp.status_code) or (asked > TODAY_S and "today's quota is used up"):
                self._stop(why)
            return resp
        except httpx.TransportError as exc:
            cost = lost_cost(exc, usd)
            raise
        finally:
            self._out -= 1
            if cost is not None:
                self._db.execute("UPDATE asked SET cost = ? WHERE id = ?", (cost, n))
            async with self._back:
                self._back.notify_all()
