"""What the tutor remembers across sessions.

Two parts, both put in the tutor's instructions when a session starts:
- notes: facts the learner said about themselves (job, hobbies, plans), updated by the
  language model after each session from the learner's own words only;
- practice: their most frequent grammar mistakes, from the feedback cards (no model).
"""

import json
import logging
import re
from collections.abc import Sequence
from typing import Any

from app.feedback.phonetics import words_of
from app.llm.base import Message
from app.llm.router import AllProvidersFailed, FallbackRouter
from app.progress.stats import ErrorStat, content_words

log = logging.getLogger("english_tutor")

MAX_NOTES = 10
MAX_NOTE_CHARS = 120
MAX_SAID_CHARS = 4000  # the learner's words sent to the model, most recent kept
MAX_TOKENS = 400
NOTES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"notes": {"type": "array", "items": {"type": "string"}}},
    "required": ["notes"],
}

SYSTEM = (
    "You keep short notes about an English learner for their conversation tutor. "
    "Update the notes with facts the learner stated about themselves today: job, studies, "
    "family, hobbies, likes, plans, places, recent events. Rules: only facts the learner "
    "clearly said about themselves, using their own words; never invent or guess; if they "
    "shared nothing personal today, return the earlier notes unchanged; keep earlier "
    f"notes unless the learner changed them; at most {MAX_NOTES} notes, each under 15 "
    "words, in English, without 'the learner'; never note their English mistakes. "
    'Answer only with JSON: {"notes": [...]}'
)

# Words that say nothing about the fact itself: a note must also contain something the
# learner really said, or it is dropped (gemma3:4b invented a job and a sister from
# sentences like "I would like a glass of water").
_FRAME = {
    "works", "work", "worked", "likes", "like", "loves", "love", "enjoys", "plans", "plan",
    "planning", "wants", "want", "has", "have", "lives", "live", "studies", "study", "named",
    "called", "going", "goes", "visit", "visiting", "next", "year", "recently", "often",
    "learner", "currently", "really", "very", "also", "their", "them", "there",
}  # fmt: skip


def _stems(text: str) -> set[str]:
    return {w[:5] for w in content_words(text) if w not in _FRAME}


def grounded(note: str, sources: Sequence[str]) -> bool:
    """True when the note repeats at least one meaningful word of what was said or known."""
    known: set[str] = set()
    for source in sources:
        known |= _stems(source)
    return bool(_stems(note) & known)


_PRONOUNS = {"i", "i'm", "he", "she", "they", "it", "we", "you", "my", "his", "her"}
COPY_OVERLAP = 0.6  # share of words in common with a sentence the learner said


def _copied(note: str, said: Sequence[str]) -> bool:
    words = set(words_of(note))
    for line in said:
        theirs = set(words_of(line))
        if words and theirs and len(words & theirs) / len(words | theirs) >= COPY_OVERLAP:
            return True
    return False


def looks_like_a_fact(note: str, said: Sequence[str]) -> bool:
    """A note reads 'Works as a nurse': not a sentence copied from the conversation (gemma
    copied 'He hasn't finished the schedule for the event.'), nor a quote, nor about
    someone else."""
    first = words_of(note)[:1]
    if not first or first[0] in _PRONOUNS:
        return False
    if any(q in note for q in ('"', "'", "«", "“")) and "'s " not in note:
        return False
    return not _copied(note, said)


def _said(lines: Sequence[str]) -> str:
    text = "\n".join(f"- {line}" for line in lines)
    return text[-MAX_SAID_CHARS:]


def messages(notes: Sequence[str], said: Sequence[str]) -> list[Message]:
    earlier = "\n".join(f"- {n}" for n in notes) or "(none yet)"
    return [
        Message("system", SYSTEM),
        Message(
            "user", f"Earlier notes:\n{earlier}\n\nWhat the learner said today:\n{_said(said)}"
        ),
    ]


def parse_notes(answer: str) -> list[str] | None:
    match = re.search(r"\{.*\}", answer, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    raw = data.get("notes") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        return None
    notes: list[str] = []
    for item in raw:
        if isinstance(item, str) and item.strip() and len(item) <= MAX_NOTE_CHARS:
            note = item.strip()
            if note.lower() not in (n.lower() for n in notes):
                notes.append(note)
    return notes[:MAX_NOTES]


async def update_notes(
    router: FallbackRouter, notes: Sequence[str], said: Sequence[str]
) -> list[str] | None:
    """The new notes, or None to keep the old ones (no model, or an unusable answer)."""
    if not said:
        return None
    try:
        result = await router.complete(
            messages(notes, said), schema=NOTES_SCHEMA, max_tokens=MAX_TOKENS
        )
    except AllProvidersFailed:
        log.warning("memory: no model available, notes kept")
        return None
    updated = parse_notes(result.text)
    if updated is None:
        log.warning("memory: unreadable answer from %s, notes kept", result.provider)
        return None
    sources = [*said, *notes]
    kept_before = set(notes)  # earlier notes already passed these checks
    rejected = [
        n
        for n in updated
        if n not in kept_before and not (grounded(n, sources) and looks_like_a_fact(n, said))
    ]
    if rejected:
        log.warning("memory: dropped %d notes that are not facts the learner said", len(rejected))
    updated = [n for n in updated if n not in rejected]
    if updated == list(notes):
        return None  # nothing new
    if notes and not updated:
        return None  # an empty answer must not erase what was known
    return updated


def memory_prompt(notes: Sequence[str], practice: Sequence[ErrorStat]) -> str | None:
    """The block added to the tutor's instructions, or None when there is nothing yet."""
    parts: list[str] = []
    if notes:
        listed = "\n".join(f"- {n}" for n in notes)
        parts.append(
            "What you remember about the learner from earlier sessions (bring it up "
            f"naturally when it fits; never list it):\n{listed}"
        )
    grammar = [e for e in practice if e.kind == "grammar"][:3]
    if grammar:
        listed = "\n".join(f"- {e.example}" for e in grammar)
        parts.append(
            "Mistakes the learner often makes (said → correct). Sometimes ask questions "
            "that invite these forms, without correcting or mentioning them:\n" + listed
        )
    return "\n\n".join(parts) or None
