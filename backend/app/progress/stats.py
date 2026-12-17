"""Scores, recurring errors and glossary, computed from the saved feedback cards.

The scores are estimates to follow progress from one session to the next, not a CEFR
exam: each one is a simple, explainable rule over what the cards found.
"""

import difflib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from app.feedback.card import FeedbackCard
from app.feedback.phonetics import words_of
from app.feedback.pronunciation import STOP

ErrorKind = Literal["grammar", "sound", "word"]

# A mistake every 20 words costs 25 points; one every 5 words reaches 0.
GRAMMAR_PENALTY = 5.0
# The share of content words pronounced without a flagged problem.
PRONUNCIATION_PENALTY = 1.0
TARGET_WPM = 110.0  # a comfortable conversational pace for a B2 speaker, pauses included
TARGET_WORDS_PER_TURN = 12.0
MATTR_WINDOW = 25
MIN_VOCAB_WORDS = 10


@dataclass(frozen=True)
class TurnRecord:
    """One learner turn with its card (None while it was never built)."""

    text: str
    card: FeedbackCard | None
    audio_s: float | None = None
    session_id: str = ""
    at: datetime | None = None


@dataclass
class Scores:
    fluency: int | None = None
    pronunciation: int | None = None
    grammar: int | None = None
    vocabulary: int | None = None


@dataclass
class ErrorStat:
    kind: ErrorKind
    key: str
    label: str  # what the learner sees: "go → went", "/θ/ → /t/", "thought"
    example: str  # an instance: the sentence fix, or the tip for the sound
    count: int = 0
    sessions: set[str] = field(default_factory=set)
    last_seen: datetime | None = None


@dataclass(frozen=True)
class GlossaryEntry:
    kind: Literal["vocab", "correction", "phrase", "pronunciation"]
    term: str
    detail: str  # meaning, what was said instead, or how to say it
    example: str = ""


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _percent(value: float) -> int:
    return round(100 * _clamp(value))


def content_words(text: str) -> list[str]:
    return [w for w in words_of(text) if w not in STOP and not w.isdigit()]


# --- scores -----------------------------------------------------------------------------


def grammar_score(turns: Sequence[TurnRecord]) -> int | None:
    reviewed = [t for t in turns if t.card and t.card.reviewed]
    words = sum(len(words_of(t.text)) for t in reviewed)
    if not words:
        return None
    fixes = sum(len(t.card.grammar) for t in reviewed if t.card)
    return _percent(1 - GRAMMAR_PENALTY * fixes / words)


def pronunciation_score(turns: Sequence[TurnRecord]) -> int | None:
    checked = [t for t in turns if t.card and t.card.spoken and t.card.pronunciation_checked]
    scorable = sum(len(content_words(t.text)) for t in checked)
    if not scorable:
        return None
    flagged = sum(len(t.card.pronunciation) for t in checked if t.card)
    return _percent(1 - PRONUNCIATION_PENALTY * flagged / scorable)


def fluency_score(turns: Sequence[TurnRecord]) -> int | None:
    """Speaking rate (60%) and how much is said per turn (40%). Spoken turns only."""
    spoken = [t for t in turns if t.audio_s and t.audio_s > 0]
    if not spoken:
        return None
    words = sum(len(words_of(t.text)) for t in spoken)
    seconds = sum(t.audio_s or 0.0 for t in spoken)
    rate = _clamp(words / seconds * 60 / TARGET_WPM)
    length = _clamp(words / len(spoken) / TARGET_WORDS_PER_TURN)
    return _percent(0.6 * rate + 0.4 * length)


def mattr(words: Sequence[str], window: int = MATTR_WINDOW) -> float:
    """Moving-average type-token ratio: word variety that does not drop as the text grows."""
    if len(words) <= window:
        return len(set(words)) / len(words)
    ratios = [len(set(words[i : i + window])) / window for i in range(len(words) - window + 1)]
    return sum(ratios) / len(ratios)


def vocabulary_score(turns: Sequence[TurnRecord]) -> int | None:
    """Variety of content words (70%) and share of longer words (30%)."""
    words = [w for t in turns for w in content_words(t.text)]
    if len(words) < MIN_VOCAB_WORDS:
        return None
    variety = _clamp((mattr(words) - 0.6) / 0.35)  # 0.6 repeats a lot, 0.95 rarely repeats
    long_share = _clamp(sum(len(w) >= 7 for w in words) / len(words) / 0.3)
    return _percent(0.7 * variety + 0.3 * long_share)


def scores(turns: Sequence[TurnRecord]) -> Scores:
    return Scores(
        fluency=fluency_score(turns),
        pronunciation=pronunciation_score(turns),
        grammar=grammar_score(turns),
        vocabulary=vocabulary_score(turns),
    )


# --- errors -----------------------------------------------------------------------------


def grammar_key(wrong: str, right: str) -> tuple[str, str]:
    """The words that changed, without the context the card shows around them."""
    said, fixed = words_of(wrong), words_of(right)
    removed: list[str] = []
    added: list[str] = []
    matcher = difflib.SequenceMatcher(a=said, b=fixed, autojunk=False)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op != "equal":
            removed += said[i1:i2]
            added += fixed[j1:j2]
    old, new = " ".join(removed), " ".join(added)
    if old and new:
        return f"{old}>{new}", f"{old} → {new}"
    if new:
        return f">{new}", f"falta «{new}»"
    if old:
        return f"{old}>", f"sobra «{old}»"
    return f"{wrong.lower()}>{right.lower()}", f"{wrong} → {right}"


def _errors_of(turn: TurnRecord) -> Iterable[tuple[ErrorKind, str, str, str]]:
    card = turn.card
    if card is None:
        return
    for fix in card.grammar:
        key, label = grammar_key(fix.wrong, fix.right)
        yield "grammar", key, label, f"{fix.wrong} → {fix.right}"
    for tip in card.pronunciation:
        yield "word", tip.word.lower(), tip.word, tip.guide
        for sound in tip.sounds:
            heard = sound.heard or ""
            label = (
                f"/{sound.expected}/ → /{heard}/" if heard else f"/{sound.expected}/ (se perdió)"
            )
            yield "sound", f"{sound.expected}>{heard}", label, sound.tip


def collect_errors(turns: Iterable[TurnRecord]) -> list[ErrorStat]:
    found: dict[tuple[ErrorKind, str], ErrorStat] = {}
    for turn in turns:
        for kind, key, label, example in _errors_of(turn):
            stat = found.setdefault((kind, key), ErrorStat(kind, key, label, example))
            stat.count += 1
            stat.sessions.add(turn.session_id)
            if turn.at and (stat.last_seen is None or turn.at >= stat.last_seen):
                stat.last_seen, stat.example = turn.at, example
    return list(found.values())


_KIND_ORDER: dict[ErrorKind, int] = {"grammar": 0, "sound": 1, "word": 2}


def top_errors(turns: Sequence[TurnRecord], limit: int = 3) -> list[ErrorStat]:
    """The session's most frequent grammar and sound errors (words are repeated by sounds)."""
    stats = [s for s in collect_errors(turns) if s.kind != "word"]
    stats.sort(key=lambda s: (-s.count, _KIND_ORDER[s.kind]))
    return stats[:limit]


def recurring_errors(turns: Sequence[TurnRecord], limit: int = 10) -> list[ErrorStat]:
    """Errors seen at least twice, most frequent first: what to keep practising."""
    stats = [s for s in collect_errors(turns) if s.count >= 2]
    stats.sort(key=lambda s: (-s.count, -(s.last_seen.timestamp() if s.last_seen else 0.0)))
    return stats[:limit]


# --- glossary ---------------------------------------------------------------------------


def glossary(turns: Iterable[TurnRecord]) -> list[GlossaryEntry]:
    """New vocabulary, corrected forms, natural phrasings and words to pronounce, once each."""
    entries: dict[tuple[str, str], GlossaryEntry] = {}

    def add(entry: GlossaryEntry) -> None:
        entries.setdefault((entry.kind, entry.term.lower()), entry)

    for turn in turns:
        card = turn.card
        if card is None:
            continue
        for tip in card.vocabulary:
            add(GlossaryEntry("vocab", tip.word, tip.meaning, tip.example))
        for fix in card.grammar:
            add(GlossaryEntry("correction", fix.right, f"en vez de «{fix.wrong}»", fix.why))
        if card.natural:
            add(GlossaryEntry("phrase", card.natural, f"dijiste: «{turn.text}»"))
        for word in card.pronunciation:
            add(GlossaryEntry("pronunciation", word.word, f"{word.guide} · /{word.ipa}/"))
    return list(entries.values())
