"""Tables. Recurring errors, glossary and scores are computed from the feedback cards,
which stay the single source of truth; the session report keeps a snapshot."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class PracticeSession(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    scenario: Mapped[str] = mapped_column(String(40))
    custom_topic: Mapped[str | None] = mapped_column(Text)
    level: Mapped[str] = mapped_column(String(4), default="B1")
    # What the learner wants to practise in this session, in their words (optional).
    focus: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    summary: Mapped[str | None] = mapped_column(Text)
    # What the tutor remembers from earlier sessions, fixed when the session starts.
    memory_prompt: Mapped[str | None] = mapped_column(Text)
    # Who the learner is (their profile answers), fixed when the session starts.
    profile_prompt: Mapped[str | None] = mapped_column(Text)
    # End-of-session report (app.progress.report.SessionReport as JSON), set by "Terminar".
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    turns: Mapped[list["Turn"]] = relationship(
        back_populates="session", order_by="Turn.id", cascade="all, delete-orphan"
    )


class Turn(Base):
    __tablename__ = "turns"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text)
    # Which LLM produced an assistant turn (groq / gemini / ollama); null for the user.
    provider: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    session: Mapped[PracticeSession] = relationship(back_populates="turns")


class Feedback(Base):
    """The card shown under a learner turn (app.feedback.card.FeedbackCard as JSON)."""

    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    turn_id: Mapped[int] = mapped_column(
        ForeignKey("turns.id", ondelete="CASCADE"), unique=True, index=True
    )
    card: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Which LLM reviewed it; null when none could (the card then has pronunciation only).
    provider: Mapped[str | None] = mapped_column(String(40))
    # Length of the recording (spoken turns), for the speaking rate in the fluency score.
    audio_s: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LearnerNotes(Base):
    """Facts the learner shared (job, hobbies, plans), kept across sessions. One row."""

    __tablename__ = "learner_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    notes: Mapped[list[str]] = mapped_column(JSONB, default=list)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class LearnerProfile(Base):
    """The learner's answers to the questions asked before the first session
    (app.conversation.profile.Profile as JSON). One row."""

    __tablename__ = "learner_profile"

    id: Mapped[int] = mapped_column(primary_key=True)
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ApiKey(Base):
    """A Gemini or Groq key the owner entered in the app (app.llm.keys). Encrypted: a
    database dump or backup alone does not reveal it. Overrides the same key in .env."""

    __tablename__ = "api_keys"

    provider: Mapped[str] = mapped_column(String(20), primary_key=True)
    ciphertext: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
