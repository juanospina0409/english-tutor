"""Feedback cards built in the background, one at a time, between turns.

The local model answers one request at a time, so a card must never delay the tutor's
reply: when a new turn starts, the card being built is cancelled (Ollama stops when the
request is dropped) and put back at the head of the queue; it resumes after the turn.
"""

import asyncio
import contextlib
import logging
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any

from app.feedback.review import ReviewJob

log = logging.getLogger("english_tutor")

Send = Callable[[dict[str, Any]], Awaitable[None]]
# review(job, preview): preview(card) may be called once with a partial card (pronunciation
# only) before the full card is returned.
Review = Callable[[ReviewJob, Send], Awaitable[dict[str, Any]]]


class FeedbackQueue:
    def __init__(self, review: Review, send: Send) -> None:
        self._review, self._send = review, send
        self._jobs: deque[tuple[int, ReviewJob]] = deque()
        self._task: asyncio.Task[None] | None = None
        self._paused = False

    @property
    def pending(self) -> int:
        return len(self._jobs)

    def submit(self, seq: int, job: ReviewJob) -> None:
        self._jobs.append((seq, job))
        self._kick()

    def pause(self) -> None:
        self._paused = True
        if self._task and not self._task.done():
            self._task.cancel()  # the job stays at the head of the queue

    def resume(self) -> None:
        self._paused = False
        self._kick()

    def _kick(self) -> None:
        if self._paused or not self._jobs or (self._task and not self._task.done()):
            return
        self._task = asyncio.create_task(self._run())
        self._task.add_done_callback(self._finished)

    def _finished(self, task: asyncio.Task[None]) -> None:
        # A cancelled card only stops once its phoneme thread returns, which can be after
        # the turn already resumed the queue (and found this task still running): start
        # again here, or the remaining cards would wait forever.
        if task is self._task:
            self._kick()

    async def _run(self) -> None:
        while self._jobs and not self._paused:
            seq, job = self._jobs[0]

            async def preview(partial: dict[str, Any], seq: int = seq) -> None:
                await self._send({"type": "feedback", "seq": seq, "card": partial, "partial": True})

            try:
                card: dict[str, Any] | None = await self._review(job, preview)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - one failed card must not stop the others
                log.exception("feedback card failed")
                card = None
            self._jobs.popleft()
            await self._send({"type": "feedback", "seq": seq, "card": card})

    async def idle(self) -> None:
        """Wait until every queued card was sent ("Terminar", tests). A task cancelled by a
        turn is waited for without raising; the one that replaces it is waited for too."""
        while self._task and not self._task.done():
            await asyncio.wait({self._task})

    async def close(self) -> None:
        self._jobs.clear()
        if self._task and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
