import asyncio
from typing import Any

import numpy as np

from app.feedback.review import ReviewJob
from app.voice.feedback import FeedbackQueue


def job(turn: int) -> ReviewJob:
    return ReviewJob(turn_id=turn, level="B1", text=f"t{turn}", audio=np.zeros(1))


class Slow:
    """A review that waits until released, counting how often it started."""

    def __init__(self) -> None:
        self.started: list[int] = []
        self.release = asyncio.Event()
        self.sent: list[dict[str, Any]] = []
        self.fail_on: set[int] = set()

    async def review(self, j: ReviewJob, preview: Any = None) -> dict[str, Any]:
        self.started.append(j.turn_id)
        await self.release.wait()
        if j.turn_id in self.fail_on:
            raise RuntimeError("model crashed")
        return {"turn": j.turn_id}

    async def send(self, data: dict[str, Any]) -> None:
        self.sent.append(data)


async def test_cards_are_sent_in_order():
    s = Slow()
    s.release.set()
    queue = FeedbackQueue(s.review, s.send)
    queue.submit(1, job(10))
    queue.submit(2, job(20))
    await queue.idle()
    assert s.sent == [
        {"type": "feedback", "seq": 1, "card": {"turn": 10}},
        {"type": "feedback", "seq": 2, "card": {"turn": 20}},
    ]


async def test_a_new_turn_cancels_the_card_in_progress_and_it_restarts_afterwards():
    s = Slow()
    queue = FeedbackQueue(s.review, s.send)
    queue.submit(1, job(10))
    await asyncio.sleep(0)
    assert s.started == [10]
    queue.pause()  # the learner started speaking
    await asyncio.sleep(0)
    assert queue.pending == 1 and s.sent == []
    s.release.set()
    queue.resume()
    await queue.idle()
    assert s.started == [10, 10]
    assert s.sent == [{"type": "feedback", "seq": 1, "card": {"turn": 10}}]


async def test_jobs_submitted_while_paused_wait_for_resume():
    s = Slow()
    s.release.set()
    queue = FeedbackQueue(s.review, s.send)
    queue.pause()
    queue.submit(1, job(10))
    await asyncio.sleep(0.01)
    assert s.started == []
    queue.resume()
    await queue.idle()
    assert len(s.sent) == 1


async def test_a_failed_card_is_reported_empty_and_the_next_one_still_runs():
    s = Slow()
    s.release.set()
    s.fail_on = {10}
    queue = FeedbackQueue(s.review, s.send)
    queue.submit(1, job(10))
    queue.submit(2, job(20))
    await queue.idle()
    assert [m["card"] for m in s.sent] == [None, {"turn": 20}]


async def test_close_drops_pending_cards():
    s = Slow()
    queue = FeedbackQueue(s.review, s.send)
    queue.submit(1, job(10))
    queue.submit(2, job(20))
    await asyncio.sleep(0)
    await queue.close()
    assert queue.pending == 0 and s.sent == []


async def test_a_partial_card_is_sent_before_the_full_one():
    sent: list[dict[str, Any]] = []

    async def review(j: ReviewJob, preview: Any) -> dict[str, Any]:
        await preview({"pronunciation": ["x"]})
        return {"turn": j.turn_id}

    async def send(data: dict[str, Any]) -> None:
        sent.append(data)

    queue = FeedbackQueue(review, send)
    queue.submit(3, job(30))
    await queue.idle()
    assert sent == [
        {"type": "feedback", "seq": 3, "card": {"pronunciation": ["x"]}, "partial": True},
        {"type": "feedback", "seq": 3, "card": {"turn": 30}},
    ]


async def test_a_card_that_stops_late_does_not_stall_the_queue():
    """The phoneme thread cannot be interrupted: a cancelled card ends only when it returns,
    after the turn already resumed the queue. The queue must restart by itself."""
    sent: list[dict[str, Any]] = []
    thread_done = asyncio.Event()
    calls: list[int] = []

    async def review(j: ReviewJob, preview: Any) -> dict[str, Any]:
        calls.append(j.turn_id)
        if len(calls) == 1:
            try:
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                await thread_done.wait()  # like awaiting the phoneme thread in finally
                raise
        return {"turn": j.turn_id}

    async def send(data: dict[str, Any]) -> None:
        sent.append(data)

    queue = FeedbackQueue(review, send)
    queue.submit(1, job(10))
    await asyncio.sleep(0)
    queue.pause()  # a turn starts
    queue.submit(2, job(20))
    queue.resume()  # the turn ends while the cancelled card is still stopping
    await asyncio.sleep(0.01)
    thread_done.set()
    await asyncio.wait_for(queue.idle(), 1)  # must not raise CancelledError or hang
    assert [m["seq"] for m in sent] == [1, 2]
    assert calls == [10, 10, 20]
