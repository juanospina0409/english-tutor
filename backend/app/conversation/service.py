"""Use cases: start a practice session, let the tutor open it, and send a learner turn."""

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.conversation.history import build_messages, for_provider
from app.conversation.profile import Profile, profile_prompt
from app.conversation.prompts import OPENING, tutor_prompt
from app.db import repository
from app.db.models import PracticeSession
from app.llm.router import FallbackRouter, RoutedCompletion
from app.progress import service as progress


class SessionNotFound(Exception):
    pass


@dataclass(frozen=True)
class TurnOutcome:
    reply: RoutedCompletion
    user_turn_id: int  # the feedback card is attached to this turn
    level: str


async def start_session(
    db: AsyncSession,
    scenario: str,
    custom_topic: str | None,
    level: str,
    focus: str | None = None,
) -> PracticeSession:
    session = await repository.create_session(db, scenario, custom_topic, level, focus)
    session.memory_prompt = await progress.memory_for_new_session(db)
    session.profile_prompt = profile_prompt(await get_profile(db))
    await db.commit()
    return session


async def get_profile(db: AsyncSession) -> Profile | None:
    answers = await repository.get_profile(db)
    return Profile.model_validate(answers) if answers else None


async def save_profile(db: AsyncSession, profile: Profile) -> None:
    """Used by the sessions started from now on; a session already open keeps its own."""
    await repository.save_profile(db, profile.model_dump())
    await db.commit()


def _system(session: PracticeSession) -> str:
    return tutor_prompt(
        session.scenario,
        session.level,
        session.custom_topic,
        session.memory_prompt,
        session.profile_prompt,
        session.focus,
    )


async def open_session(
    db: AsyncSession, router: FallbackRouter, session_id: uuid.UUID, local_history_chars: int
) -> RoutedCompletion | None:
    """The tutor's first words, built from the learner's profile, the memory and the
    scenario. None when the conversation already started (a reconnection)."""
    session = await repository.get_session(db, session_id)
    if session is None:
        raise SessionNotFound(str(session_id))
    if await repository.list_turns(db, session_id):
        return None
    messages = build_messages(_system(session), [], OPENING)
    result = await router.complete(messages, prepare=for_provider(local_history_chars))
    repository.add_turn(db, session_id, "assistant", result.text, result.provider)
    await db.commit()
    return result


async def send_turn(
    db: AsyncSession,
    router: FallbackRouter,
    session_id: uuid.UUID,
    text: str,
    local_history_chars: int,
) -> TurnOutcome:
    session = await repository.get_session(db, session_id)
    if session is None:
        raise SessionNotFound(str(session_id))
    history = [(t.role, t.content) for t in await repository.list_turns(db, session_id)]
    messages = build_messages(_system(session), history, text)
    result = await router.complete(messages, prepare=for_provider(local_history_chars))
    user_turn = repository.add_turn(db, session_id, "user", text)
    repository.add_turn(db, session_id, "assistant", result.text, result.provider)
    await db.flush()
    await db.commit()
    return TurnOutcome(reply=result, user_turn_id=user_turn.id, level=session.level)
