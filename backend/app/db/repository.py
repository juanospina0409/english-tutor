import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Feedback, LearnerNotes, LearnerProfile, PracticeSession, Turn

NOTES_ID = 1  # a single learner: one row of notes, one of profile


async def create_session(
    db: AsyncSession, scenario: str, custom_topic: str | None, level: str, focus: str | None = None
) -> PracticeSession:
    session = PracticeSession(
        scenario=scenario, custom_topic=custom_topic, level=level, focus=focus
    )
    db.add(session)
    await db.flush()
    return session


async def get_session(db: AsyncSession, session_id: uuid.UUID) -> PracticeSession | None:
    return await db.get(PracticeSession, session_id)


async def delete_session(db: AsyncSession, session_id: uuid.UUID) -> bool:
    """Delete a session with its turns and cards (cascade). False if it did not exist."""
    result = await db.execute(delete(PracticeSession).where(PracticeSession.id == session_id))
    return bool(getattr(result, "rowcount", 0))


async def list_turns(db: AsyncSession, session_id: uuid.UUID) -> list[Turn]:
    rows = await db.scalars(select(Turn).where(Turn.session_id == session_id).order_by(Turn.id))
    return list(rows)


def add_turn(
    db: AsyncSession, session_id: uuid.UUID, role: str, content: str, provider: str | None = None
) -> Turn:
    turn = Turn(session_id=session_id, role=role, content=content, provider=provider)
    db.add(turn)
    return turn


def add_feedback(
    db: AsyncSession,
    turn_id: int,
    card: dict[str, Any],
    provider: str | None,
    audio_s: float | None = None,
) -> Feedback:
    feedback = Feedback(turn_id=turn_id, card=card, provider=provider, audio_s=audio_s)
    db.add(feedback)
    return feedback


async def feedback_for_session(db: AsyncSession, session_id: uuid.UUID) -> list[Feedback]:
    rows = await db.scalars(
        select(Feedback)
        .join(Turn, Feedback.turn_id == Turn.id)
        .where(Turn.session_id == session_id)
        .order_by(Feedback.turn_id)
    )
    return list(rows)


async def learner_turns(
    db: AsyncSession, session_id: uuid.UUID | None = None
) -> list[tuple[Turn, Feedback | None]]:
    """The learner's turns with their card (if one was built), oldest first.
    Without session_id: every session's."""
    query = (
        select(Turn, Feedback)
        .outerjoin(Feedback, Feedback.turn_id == Turn.id)
        .where(Turn.role == "user")
        .order_by(Turn.id)
    )
    if session_id is not None:
        query = query.where(Turn.session_id == session_id)
    rows = await db.execute(query)
    return [(turn, feedback) for turn, feedback in rows]


async def get_notes(db: AsyncSession) -> list[str]:
    row = await db.get(LearnerNotes, NOTES_ID)
    return list(row.notes) if row else []


async def save_notes(db: AsyncSession, notes: list[str]) -> None:
    row = await db.get(LearnerNotes, NOTES_ID)
    if row is None:
        db.add(LearnerNotes(id=NOTES_ID, notes=notes))
    else:
        row.notes = notes


async def get_profile(db: AsyncSession) -> dict[str, Any] | None:
    row = await db.get(LearnerProfile, NOTES_ID)
    return dict(row.answers) if row else None


async def save_profile(db: AsyncSession, answers: dict[str, Any]) -> None:
    row = await db.get(LearnerProfile, NOTES_ID)
    if row is None:
        db.add(LearnerProfile(id=NOTES_ID, answers=answers))
    else:
        row.answers = answers


async def reported_sessions(db: AsyncSession) -> list[PracticeSession]:
    """Finished sessions that have a report, oldest first (the progress chart)."""
    rows = await db.scalars(
        select(PracticeSession)
        .where(PracticeSession.report.is_not(None))
        .order_by(PracticeSession.started_at)
    )
    return list(rows)
