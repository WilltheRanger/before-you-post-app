"""Claude at half the price: attempts go out together and come back within the hour, or a day at most.

A batch is paid for once it is sent, whether or not this script is still there when it is done. So it is written down
before it is sent (``ledger.Book``), and the next run fetches what is out before it sends anything. Until its receipt
is back, a batch goes by a name of ours that each of its attempts carries. When the receipt got lost, the next run
looks for the batch with that name.

Anthropic keeps a batch for 29 days, the photos and the answers. We have it deleted as soon as it is graded.
https://platform.claude.com/docs/en/build-with-claude/batch-processing
"""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import Awaitable, Callable

import anthropic
from anthropic.types.messages.batch_create_params import Request

from byp.providers.base import AttackResult, Status
from byp.providers.claude import ClaudeAttacker

from .ledger import UPLOAD, Attempt, Book

MOST = 50  # attempts in a batch: 15 MB of photos, or 60 at 2,048 px. Anthropic takes 256
POLL_S = 60.0
UPLOAD_S = 1800.0


class Batches:
    def __init__(
        self,
        attacker: ClaudeAttacker,
        book: Book,
        photo: Callable[[Attempt], Awaitable[bytes]],
        record: Callable[[Attempt, AttackResult], None],
        *,
        one_try: bool = False,
    ) -> None:
        self._attacker, self._book, self._photo, self._record = attacker, book, photo, record
        self._one_try = one_try
        # Not sent again when the connection breaks: the first may have arrived, and both would be paid for.
        self._sending = attacker.client.with_options(max_retries=0, timeout=UPLOAD_S).messages.batches
        self._asking = attacker.client.with_options(max_retries=10).messages.batches

    async def make(self, attempts: list[Attempt]) -> bool:
        """Send these attempts, wait for them and record what came of each. False: no use in sending more."""
        sent = []
        for i in range(0, len(attempts), MOST):
            batch = await self._send(attempts[i : i + MOST])
            if batch is None:
                break
            sent.append(batch)
        answered = [await self.fetch(batch) for batch in sent]
        return len(sent) * MOST >= len(attempts) and all(answered)

    async def _send(self, attempts: list[Attempt]) -> str | None:
        photos = await asyncio.gather(*map(self._photo, attempts))
        upload = UPLOAD + secrets.token_hex(8)
        requests = [
            Request(custom_id=f"{upload}-{i}", params=self._attacker.question(photo, [])) for i, photo in enumerate(photos)
        ]
        if not set(attempts).isdisjoint(a for sent in self._book.batches().values() for a in sent):
            return self._say("another run is sending these attempts")
        self._book.add(upload, attempts)
        try:
            batch = await self._sending.create(requests=requests)
        except (anthropic.APIConnectionError, anthropic.InternalServerError) as exc:
            return self._say(
                f"sending failed ({type(exc).__name__}), but the attempts may have arrived all the same. Run this again: "
                "it looks for them first"
            )
        except anthropic.APIStatusError as exc:
            self._book.drop(upload)
            return self._say(f"Anthropic didn't take the attempts (HTTP {exc.status_code})")
        self._book.add(batch.id, attempts, instead_of=upload)
        self._say(f"{len(attempts)} attempts sent")
        return batch.id

    async def _find(self, upload: str, attempts: list[Attempt]) -> str | None:
        """The batch that an upload became, when its receipt got lost. None: there is no such batch."""
        self._say("the upload was cut off. Looking whether it arrived")
        seen = set(self._book.batches())
        for wait in (0, POLL_S):  # it may still be on its way at the first look
            await asyncio.sleep(wait)
            there = [b async for b in self._attacker.client.messages.batches.list(limit=1000)]
            for batch in sorted(there, key=lambda b: b.processing_status != "ended"):  # those that can tell at once
                n = batch.request_counts
                size = n.processing + n.succeeded + n.errored + n.canceled + n.expired
                if batch.id in seen or batch.archived_at or size != len(attempts):
                    continue
                seen.add(batch.id)
                try:
                    lines = await self._results(batch.id)
                except anthropic.NotFoundError:  # another run's, and graded by now
                    continue
                if any(line.custom_id.startswith(upload) for line in lines):
                    self._book.add(batch.id, attempts, instead_of=upload)
                    return batch.id
        if self._one_try:
            # A lost receipt is not permission to buy a second attempt, even after a restart.
            return self._say(
                f"there is no batch with these {len(attempts)} attempts. If the provider console shows none either, "
                f"take {upload} out of {self._book.file}"
            )
        self._book.drop(upload)
        return self._say(f"these {len(attempts)} attempts never arrived, so they weren't paid for")

    async def _results(self, batch: str) -> list:
        """Wait for a batch. What came of its attempts, in any order."""
        while (await self._asking.retrieve(batch)).processing_status != "ended":
            await asyncio.sleep(POLL_S)
        return [line async for line in await self._asking.results(batch)]

    async def fetch(self, batch: str) -> bool:
        """Wait for a batch and record what came of each attempt in it. False: no answer at all."""
        attempts = self._book.batches()[batch]
        try:
            if batch.startswith(UPLOAD):
                batch = await self._find(batch, attempts)
                if batch is None:
                    return False
            lines = await self._results(batch)
        except anthropic.NotFoundError:
            self._say(
                f"Anthropic doesn't know batch {batch}. Was it sent with another key? To give up the {len(attempts)} "
                f"attempts in it, take it out of {self._book.file}"
            )
            return False
        except Exception as exc:  # whatever it was, the batch is still in the book
            self._say(f"lost touch with Anthropic ({type(exc).__name__}). Run this again to fetch the answers")
            return False
        numbers = [line.custom_id.rpartition("-")[2] for line in lines]
        if len(lines) != len(attempts) or set(numbers) != {str(i) for i in range(len(attempts))}:
            self._say("incomplete or ambiguous batch results. No attempt will be sent again")
            return False
        if self._one_try:
            answers = [self._attacker.batched(line.result, require_three=True) for line in lines]
        else:
            answers = [self._attacker.batched(line.result) for line in lines]
        for number, answer in zip(numbers, answers):
            self._record(attempts[int(number)], answer)
        self._book.drop(batch)
        try:
            await self._asking.delete(batch)
        except anthropic.APIError as exc:
            self._say(f"batch {batch} could not be deleted ({type(exc).__name__}): Anthropic keeps it for 29 days")
        if any(a.status is not Status.ERROR for a in answers):
            return True
        self._say(f"none of the {len(attempts)} attempts got an answer: {', '.join(sorted({a.detail for a in answers}))}")
        return False

    def _say(self, what: str) -> None:
        print(f"{self._attacker.name}: {what}", flush=True)
