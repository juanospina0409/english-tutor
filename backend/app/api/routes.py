import asyncio
import logging
import uuid
from collections.abc import Coroutine
from dataclasses import asdict
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    FallbackOut,
    FeedbackItem,
    ProgressOut,
    ProviderStatus,
    SessionCreate,
    SessionOut,
    SessionPoint,
    SpeakIn,
    TranslateIn,
    TranslateOut,
    TurnCreate,
    TurnOut,
)
from app.conversation import service, translate
from app.conversation.profile import Profile
from app.db import repository
from app.db.engine import get_db
from app.feedback.card import FeedbackCard
from app.llm.router import AllProvidersFailed, FallbackRouter
from app.progress import service as progress
from app.progress.report import GlossaryOut, SessionReport, error_out, glossary_out
from app.voice.routes import active

log = logging.getLogger("english_tutor")
api = APIRouter(prefix="/api")
Db = Annotated[AsyncSession, Depends(get_db)]


def get_router(request: Request) -> FallbackRouter:
    return request.app.state.llm_router


Router = Annotated[FallbackRouter, Depends(get_router)]


@api.get("/health")
async def health(db: Db, request: Request) -> dict[str, bool]:
    await db.execute(text("select 1"))
    if not request.app.state.settings.local_llm:
        return {"database": True, "ollama": False}
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            ollama_ok = (
                await client.get(f"{request.app.state.settings.ollama_url}/api/tags")
            ).is_success
    except httpx.HTTPError:
        ollama_ok = False
    return {"database": True, "ollama": ollama_ok}


@api.get("/llm/status", response_model=list[ProviderStatus])
async def llm_status(router: Router) -> list[dict[str, object]]:
    return router.status()


@api.get("/ready")
async def ready(request: Request) -> dict[str, bool]:
    """Whether the voice models finished loading (20-90 s after start on this PC)."""
    engine = getattr(request.app.state, "speech", None)
    return {"speech": bool(getattr(engine, "ready", False))}


@api.get("/profile")
async def get_profile(db: Db) -> Profile | None:
    """The learner's answers to the questions asked before the first session; null until
    they answer them."""
    return await service.get_profile(db)


@api.put("/profile")
async def save_profile(body: Profile, db: Db) -> Profile:
    await service.save_profile(db, body)
    return body


@api.post("/sessions", response_model=SessionOut, status_code=201)
async def create_session(body: SessionCreate, db: Db) -> object:
    return await service.start_session(db, body.scenario, body.custom_topic, body.level, body.focus)


@api.post("/sessions/{session_id}/turns", response_model=TurnOut)
async def send_turn(
    session_id: uuid.UUID, body: TurnCreate, db: Db, router: Router, request: Request
) -> TurnOut:
    budget = request.app.state.settings.local_history_chars
    try:
        outcome = await service.send_turn(db, router, session_id, body.text, budget)
    except service.SessionNotFound as exc:
        raise HTTPException(404, "session not found") from exc
    except AllProvidersFailed as exc:
        raise HTTPException(503, f"no LLM available: {exc}") from exc
    result = outcome.reply
    return TurnOut(
        reply=result.text,
        provider=result.provider,
        is_local=result.is_local,
        fallbacks=[FallbackOut(**asdict(e)) for e in result.fallbacks],
    )


@api.post("/translate", response_model=TranslateOut)
async def translate_phrase(body: TranslateIn, router: Router) -> TranslateOut:
    try:
        result = await translate.to_spanish(router, body.text)
    except AllProvidersFailed as exc:
        raise HTTPException(503, f"no LLM available: {exc}") from exc
    return TranslateOut(translation=result.text, provider=result.provider)


@api.post("/speak", response_class=Response)
async def speak(body: SpeakIn, request: Request) -> Response:
    """A word or phrase in the tutor's voice, for the card's listen buttons."""
    engine = request.app.state.speech
    wav = await asyncio.to_thread(engine.speaker.synth, body.text, body.speed)
    return Response(wav, media_type="audio/wav")


@api.get("/sessions/{session_id}/feedback", response_model=list[FeedbackItem])
async def session_feedback(session_id: uuid.UUID, db: Db) -> list[FeedbackItem]:
    rows = await repository.feedback_for_session(db, session_id)
    return [
        FeedbackItem(turn_id=r.turn_id, provider=r.provider, card=FeedbackCard(**r.card))
        for r in rows
    ]


# How long "Terminar" waits for feedback cards still being built (local model: ~10 s each).
END_WAIT_S = 120.0


@api.delete(
    "/sessions/{session_id}", status_code=204, responses={404: {"description": "Session not found"}}
)
async def discard_session(session_id: uuid.UUID, db: Db, request: Request) -> Response:
    """Throw a session away (tests, false starts): its turns and cards go with it, and it
    never reaches the progress, the recurring errors, the glossary or the memory."""
    voice_session = active(request.app).get(session_id)
    if voice_session is not None:
        await voice_session.close()  # stop the turn and the cards before deleting their rows
    if not await repository.delete_session(db, session_id):
        raise HTTPException(404, "session not found")
    await db.commit()
    return Response(status_code=204)


@api.post("/sessions/{session_id}/end", responses={404: {"description": "Session not found"}})
async def end_session(session_id: uuid.UUID, db: Db, request: Request) -> SessionReport:
    """Finish the session: wait for its pending cards, then score it and remember the learner."""
    state = request.app.state
    voice_session = active(request.app).get(session_id)
    if voice_session is not None:
        try:
            await asyncio.wait_for(voice_session.wait_idle(), END_WAIT_S)
        except TimeoutError:
            log.warning("end: cards still pending after %.0f s, reporting without them", END_WAIT_S)
    try:
        report, first_end = await progress.end_session(db, session_id)
    except progress.SessionNotFound as exc:
        raise HTTPException(404, "session not found") from exc
    if first_end and report.turns:
        _background(
            request, progress.refresh_notes(state.sessionmaker, state.llm_router, session_id)
        )
    return report


def _background(request: Request, work: Coroutine[Any, Any, None]) -> None:
    """Run after the response; keep a reference so the task is not garbage collected."""
    tasks: set[asyncio.Task[None]] = getattr(request.app.state, "background", set())
    request.app.state.background = tasks
    task = asyncio.create_task(work)
    tasks.add(task)
    task.add_done_callback(tasks.discard)


@api.get("/progress")
async def progress_overview(db: Db) -> ProgressOut:
    sessions = await repository.reported_sessions(db)
    return ProgressOut(
        sessions=[
            SessionPoint(
                id=s.id,
                scenario=s.scenario,
                custom_topic=s.custom_topic,
                level=s.level,
                started_at=s.started_at,
                turns=SessionReport.model_validate(s.report).turns,
                scores=SessionReport.model_validate(s.report).scores,
            )
            for s in sessions
        ],
        recurring=[error_out(e) for e in await progress.recurring(db)],
        notes=await repository.get_notes(db),
    )


@api.get("/glossary")
async def glossary(db: Db) -> list[GlossaryOut]:
    return [glossary_out(g) for g in await progress.full_glossary(db)]
