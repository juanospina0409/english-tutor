"""WebSocket endpoint for spoken conversation: /api/voice/{session_id}."""

import asyncio
import json
import logging
import uuid
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.conversation import service
from app.db import repository
from app.feedback.card import FeedbackCard
from app.feedback.review import Reviewer, ReviewJob
from app.llm.router import RoutedCompletion
from app.speech.engine import SpeechEngine
from app.speech.vad import SAMPLE_RATE
from app.voice.capture import Capture
from app.voice.feedback import Send
from app.voice.session import VoiceSession

log = logging.getLogger("english_tutor")
voice = APIRouter(prefix="/api")

SESSION_NOT_FOUND = 4404
_loading: set[asyncio.Task[None]] = set()  # keeps background loads referenced


def _make_session(ws: WebSocket, session_id: uuid.UUID) -> VoiceSession:
    state = ws.app.state
    engine: SpeechEngine = state.speech
    reviewer = Reviewer(state.llm_router, engine.phonemes)

    async def reply(text: str) -> service.TurnOutcome:
        async with state.sessionmaker() as db:
            budget = state.settings.local_history_chars
            return await service.send_turn(db, state.llm_router, session_id, text, budget)

    async def opening() -> RoutedCompletion | None:
        async with state.sessionmaker() as db:
            budget = state.settings.local_history_chars
            return await service.open_session(db, state.llm_router, session_id, budget)

    async def review(job: ReviewJob, preview: Send) -> dict[str, Any]:
        async def send_partial(partial: FeedbackCard) -> None:
            await preview(partial.model_dump())

        card, provider = await reviewer.review(job, send_partial)
        data = card.model_dump()
        async with state.sessionmaker() as db:
            audio_s = None if job.audio is None else job.audio.size / SAMPLE_RATE
            repository.add_feedback(db, job.turn_id, data, provider, audio_s)
            await db.commit()
        return data

    return VoiceSession(
        ws,
        Capture(engine.new_vad, engine.endpoint),
        reply,
        stt=engine.transcriber.transcribe,
        tts=engine.speaker.synth,
        partial_every_s=engine.partial_every_s,
        final_stt=engine.final_transcriber.transcribe,
        review=review,
        guess_after_ms=engine.guess_after_ms,
        opening=opening,
    )


def _prefetch_phonemes(engine: SpeechEngine) -> None:
    """Load the pronunciation model while the tutor greets, not while the learner speaks."""
    if engine.phonemes.loaded:
        return
    task = asyncio.create_task(asyncio.to_thread(engine.phonemes.prefetch))
    _loading.add(task)
    task.add_done_callback(_loaded)


def _loaded(task: asyncio.Task[None]) -> None:
    _loading.discard(task)
    if not task.cancelled() and task.exception():
        log.warning(
            "Phoneme model preload failed (it loads with the first card): %s", task.exception()
        )


@voice.websocket("/voice/{session_id}")
async def voice_ws(ws: WebSocket, session_id: uuid.UUID) -> None:
    async with ws.app.state.sessionmaker() as db:
        exists = await repository.get_session(db, session_id) is not None
        fresh = exists and not await repository.list_turns(db, session_id)
    await ws.accept()
    if not exists:
        await ws.close(SESSION_NOT_FOUND, "session not found")
        return
    session = _make_session(ws, session_id)
    _prefetch_phonemes(ws.app.state.speech)
    open_sessions = active(ws.app)
    open_sessions[session_id] = session  # "Terminar" waits for its pending cards
    if fresh:
        session.open()  # the tutor speaks first; a reconnection goes on where it was
    try:
        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect":
                break
            if message.get("bytes") is not None:
                await session.on_audio(message["bytes"])
            elif message.get("text"):
                await session.on_control(json.loads(message["text"]))
    except WebSocketDisconnect:
        pass
    finally:
        if open_sessions.get(session_id) is session:
            del open_sessions[session_id]
        await session.close()


def active(app: Any) -> dict[uuid.UUID, VoiceSession]:
    """The voice sessions open right now, by practice session id."""
    if not hasattr(app.state, "voice_sessions"):
        app.state.voice_sessions = {}
    sessions: dict[uuid.UUID, VoiceSession] = app.state.voice_sessions
    return sessions
