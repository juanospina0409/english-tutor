"""The end-of-session report, as sent to the browser and stored on the session."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.progress.stats import ErrorStat, GlossaryEntry, Scores


class ScoresOut(BaseModel):
    """0-100 estimates; None when the session had nothing to measure them on."""

    fluency: int | None
    pronunciation: int | None
    grammar: int | None
    vocabulary: int | None


class ErrorOut(BaseModel):
    kind: Literal["grammar", "sound", "word"]
    label: str
    example: str
    count: int
    sessions: int
    last_seen: datetime | None


class GlossaryOut(BaseModel):
    kind: Literal["vocab", "correction", "phrase", "pronunciation"]
    term: str
    detail: str
    example: str


class SessionReport(BaseModel):
    turns: int  # learner turns
    spoken_turns: int
    words: int
    scores: ScoresOut
    top_errors: list[ErrorOut]
    glossary: list[GlossaryOut]
    missing_cards: int  # turns whose card was never built (left out of the scores)


def scores_out(scores: Scores) -> ScoresOut:
    return ScoresOut(
        fluency=scores.fluency,
        pronunciation=scores.pronunciation,
        grammar=scores.grammar,
        vocabulary=scores.vocabulary,
    )


def error_out(stat: ErrorStat) -> ErrorOut:
    return ErrorOut(
        kind=stat.kind,
        label=stat.label,
        example=stat.example,
        count=stat.count,
        sessions=len(stat.sessions),
        last_seen=stat.last_seen,
    )


def glossary_out(entry: GlossaryEntry) -> GlossaryOut:
    return GlossaryOut(kind=entry.kind, term=entry.term, detail=entry.detail, example=entry.example)
