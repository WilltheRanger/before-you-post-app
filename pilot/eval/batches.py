"""Claude at half the price: attempts go out together and come back within the hour, or a day at most.

A batch is paid for once it is sent, whether or not this script is still there when it is done. So what is out is
written down first thing (``ledger.Book``), and the next run fetches it before it sends anything.

Anthropic keeps a batch for 29 days, the photos and the answers. We have it deleted as soon as it is graded.
https://platform.claude.com/docs/en/build-with-claude/batch-processing
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

import anthropic
from anthropic.types.messages.batch_create_params import Request

from byp.providers.base import AttackResult, Status
from byp.providers.claude import ClaudeAttacker

from .ledger import Attempt, Book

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
        requests = [
            Request(custom_id=str(i), params=self._attacker.question(photo, [])) for i, photo in enumerate(photos)
        ]
        marker = self._book.file.with_suffix(".sending")
        if self._one_try:
            # A lost receipt is not permission to buy a second attempt, even after a restart.
            marker.touch(exist_ok=False)
        try:
            batch = await self._sending.create(requests=requests)
        except (anthropic.APIConnectionError, anthropic.InternalServerError) as exc:
            return self._say(
                f"sending failed ({type(exc).__name__}), but the attempts may have arrived all the same. Look for a new "
                "batch in the Anthropic Console before you run this again, or you may pay for them twice"
            )
        except anthropic.APIStatusError as exc:
            if self._one_try:
                marker.unlink()
            return self._say(f"Anthropic didn't take the attempts (HTTP {exc.status_code})")
        self._book.add(batch.id, attempts)
        if self._one_try:
            marker.unlink()
        self._say(f"{len(attempts)} attempts sent")
        return batch.id

    async def fetch(self, batch: str) -> bool:
        """Wait for a batch and record what came of each attempt in it. False: no answer at all."""
        attempts = self._book.batches()[batch]
        try:
            while (await self._asking.retrieve(batch)).processing_status != "ended":
                await asyncio.sleep(POLL_S)
            lines = [line async for line in await self._asking.results(batch)]
        except anthropic.NotFoundError:
            self._say(
                f"Anthropic doesn't know batch {batch}. Was it sent with another key? To give up the {len(attempts)} "
                f"attempts in it, take it out of {self._book.file}"
            )
            return False
        except Exception as exc:  # whatever it was, the batch is still in the book
            self._say(f"lost touch with Anthropic ({type(exc).__name__}). Run this again to fetch the answers")
            return False
        if len(lines) != len(attempts) or {line.custom_id for line in lines} != {str(i) for i in range(len(attempts))}:
            self._say("incomplete or ambiguous batch results. No attempt will be sent again")
            return False
        if self._one_try:
            answers = [self._attacker.batched(line.result, require_three=True) for line in lines]
        else:
            answers = [self._attacker.batched(line.result) for line in lines]
        for line, answer in zip(lines, answers):
            self._record(attempts[int(line.custom_id)], answer)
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
