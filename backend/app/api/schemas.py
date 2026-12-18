import uuid
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.conversation.prompts import Level, Scenario
from app.feedback.card import FeedbackCard
from app.progress.report import ErrorOut, ScoresOut


class SessionCreate(BaseModel):
    scenario: Scenario = "free"
    custom_topic: str | None = Field(default=None, max_length=300)
    level: Level = "B1"
    # "¿Qué quieres practicar hoy?": optional, in Spanish or English.
    focus: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def topic_required_for_custom(self) -> "SessionCreate":
        if self.scenario == "custom" and not (self.custom_topic or "").strip():
            raise ValueError("custom_topic is required when scenario is 'custom'")
        self.focus = (self.focus or "").strip() or None
        return self


class SessionOut(BaseModel):
    id: uuid.UUID
    scenario: str
    custom_topic: str | None
    level: str
    focus: str | None
    started_at: datetime


class TurnCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class FallbackOut(BaseModel):
    provider: str
    kind: str
    retry_after: float | None


class TurnOut(BaseModel):
    reply: str
    provider: str
    is_local: bool
    fallbacks: list[FallbackOut]


class ProviderStatus(BaseModel):
    name: str
    is_local: bool
    cooldown_s: float


class TranslateIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class TranslateOut(BaseModel):
    translation: str
    provider: str


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    speed: float = Field(default=1.0, ge=0.5, le=1.3)


class FeedbackItem(BaseModel):
    turn_id: int
    provider: str | None
    card: FeedbackCard


class SessionPoint(BaseModel):
    """One finished session in the progress chart."""

    id: uuid.UUID
    scenario: str
    custom_topic: str | None
    level: str
    started_at: datetime
    turns: int
    scores: ScoresOut


class ProgressOut(BaseModel):
    sessions: list[SessionPoint]
    recurring: list[ErrorOut]
    notes: list[str]  # what the tutor remembers about the learner
