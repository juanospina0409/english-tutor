"""Use cases: finish a session with its report, remember the learner, show progress."""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import repository
from app.db.models import Feedback, Turn
from app.feedback.card import FeedbackCard
from app.feedback.phonetics import words_of
from app.llm.router import FallbackRouter
from app.progress import memory, stats
from app.progress.report import SessionReport, error_out, glossary_out, scores_out

log = logging.getLogger("english_tutor")


class SessionNotFound(Exception):
    pass


def _record(turn: Turn, feedback: Feedback | None) -> stats.TurnRecord:
    return stats.TurnRecord(
        text=turn.content,
        card=FeedbackCard(**feedback.card) if feedback else None,
        audio_s=feedback.audio_s if feedback else None,
        session_id=str(turn.session_id),
        at=turn.created_at,
    )


async def _records(db: AsyncSession, session_id: uuid.UUID | None = None) -> list[stats.TurnRecord]:
    return [_record(t, f) for t, f in await repository.learner_turns(db, session_id)]


def build_report(records: list[stats.TurnRecord]) -> SessionReport:
    with_card = [r for r in records if r.card is not None]
    return SessionReport(
        turns=len(records),
        spoken_turns=sum(1 for r in with_card if r.card and r.card.spoken),
        words=sum(len(words_of(r.text)) for r in records),
        scores=scores_out(stats.scores(with_card)),
        top_errors=[error_out(e) for e in stats.top_errors(with_card)],
        glossary=[glossary_out(g) for g in stats.glossary(with_card)],
        missing_cards=len(records) - len(with_card),
    )


async def end_session(db: AsyncSession, session_id: uuid.UUID) -> tuple[SessionReport, bool]:
    """Close the session and store its report. Ending it again returns the same report.
    The flag says whether this call closed it (so the memory is updated only once)."""
    session = await repository.get_session(db, session_id)
    if session is None:
        raise SessionNotFound(str(session_id))
    if session.report is not None:
        return SessionReport.model_validate(session.report), False
    report = build_report(await _records(db, session_id))
    first_end = session.ended_at is None
    session.ended_at = session.ended_at or datetime.now(UTC)
    if report.turns:  # an empty session stays out of the progress chart
        session.report = report.model_dump(mode="json")
    await db.commit()
    return report, first_end


async def memory_for_new_session(db: AsyncSession) -> str | None:
    notes = await repository.get_notes(db)
    practice = stats.recurring_errors(await _records(db))
    return memory.memory_prompt(notes, practice)


async def refresh_notes(
    sessionmaker: async_sessionmaker[AsyncSession], router: FallbackRouter, session_id: uuid.UUID
) -> None:
    """After a session: update what the tutor remembers (runs in the background)."""
    try:
        async with sessionmaker() as db:
            said = [t.content for t, _ in await repository.learner_turns(db, session_id)]
            notes = await repository.get_notes(db)
        updated = await memory.update_notes(router, notes, said)
        if updated is None:
            return
        async with sessionmaker() as db:
            await repository.save_notes(db, updated)
            await db.commit()
        log.info("memory: %d notes about the learner", len(updated))
    except Exception:  # noqa: BLE001 - memory is a bonus: never break anything else
        log.exception("memory update failed")


async def recurring(db: AsyncSession, limit: int = 10) -> list[stats.ErrorStat]:
    return stats.recurring_errors(await _records(db), limit)


async def full_glossary(db: AsyncSession) -> list[stats.GlossaryEntry]:
    """Every session's glossary, newest first."""
    records = [r for r in await _records(db) if r.card is not None]
    return stats.glossary(reversed(records))
