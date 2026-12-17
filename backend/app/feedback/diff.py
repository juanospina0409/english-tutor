"""Corrections computed in code: the learner's sentence against the minimally corrected
one, word by word. A correction can only point at words the learner really said."""

import difflib
import re
from dataclasses import dataclass

from app.feedback.pronunciation import sounds_alike

_TOKEN = re.compile(r"[A-Za-z0-9'’]+")


@dataclass(frozen=True)
class Change:
    wrong: str
    right: str


@dataclass(frozen=True)
class Swap:
    """One word replaced by a similar-sounding one: a recognition (pronunciation) issue."""

    heard: str
    meant: str


def _tokens(text: str) -> tuple[list[str], list[str]]:
    shown = _TOKEN.findall(text.replace("’", "'"))
    return shown, [t.lower() for t in shown]


def _inflection(a: str, b: str) -> bool:
    """finish/finished, prefer/prefers: grammar, even when they sound alike."""
    return len(a) >= 3 and len(b) >= 3 and a[:3] == b[:3]


def _spans(a: list[str], b: list[str]) -> list[tuple[int, int, int, int]]:
    """Changed regions, merging two changes separated by a single unchanged word."""
    ops = difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()
    spans: list[tuple[int, int, int, int]] = []
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            continue
        if spans and i1 - spans[-1][1] <= 1 and j1 - spans[-1][3] <= 1:
            spans[-1] = (spans[-1][0], i2, spans[-1][2], j2)
        else:
            spans.append((i1, i2, j1, j2))
    return spans


_CONTRACTIONS = (
    ("n't", " not"),
    ("'m", " am"),
    ("'re", " are"),
    ("'ve", " have"),
    ("'ll", " will"),
)
_IRREGULAR = {"can not": "cannot", "wo not": "will not", "ca not": "can not"}
_NUMBER_WORDS = {
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "twenty", "thirty", "forty", "fifty", "hundred", "thousand", "million",
}  # fmt: skip


def _expanded(text: str) -> str:
    out = text.lower().replace("’", "'")
    for short, full in _CONTRACTIONS:
        out = out.replace(short, full)
    for variant, canonical in _IRREGULAR.items():
        out = out.replace(variant, canonical)
    return " ".join(out.split())


def _cosmetic(change: Change) -> bool:
    """I'm -> I am, or 30 -> thirty: the same words, not a mistake."""
    if _expanded(change.wrong) == _expanded(change.right):
        return True
    has_digits = any(ch.isdigit() for ch in change.wrong)
    return has_digits and any(w in _NUMBER_WORDS for w in _tokens(change.right)[1])


def _with_context(
    i1: int, i2: int, j1: int, j2: int, a: list[str], b: list[str]
) -> tuple[int, int, int, int]:
    """An insertion or deletion alone is unreadable ("" -> "to"): add the words around it
    ("explain me" -> "explain to me")."""
    if i1 != i2 and j1 != j2:
        return i1, i2, j1, j2
    before = 1 if i1 > 0 and j1 > 0 else 0
    after = 1 if i2 < len(a) and j2 < len(b) else 0
    return i1 - before, i2 + after, j1 - before, j2 + after


def compare(said: str, corrected: str, spoken: bool) -> tuple[list[Change], list[Swap]]:
    shown_a, a = _tokens(said)
    shown_b, b = _tokens(corrected)
    changes: list[Change] = []
    swaps: list[Swap] = []
    for i1, i2, j1, j2 in _spans(a, b):
        if spoken and i2 - i1 == 1 and j2 - j1 == 1:
            heard, meant = a[i1], b[j1]
            if not _inflection(heard, meant) and sounds_alike(heard, meant):
                swaps.append(Swap(heard, meant))
                continue
        i1, i2, j1, j2 = _with_context(i1, i2, j1, j2, a, b)
        change = Change(" ".join(shown_a[i1:i2]), " ".join(shown_b[j1:j2]))
        if not _cosmetic(change):
            changes.append(change)
    return changes, swaps


def overlap(candidate: str, reference: str) -> float:
    """Share of the candidate's words that the reference also has."""
    cand = set(_tokens(candidate)[1])
    ref = set(_tokens(reference)[1])
    return len(cand & ref) / len(cand) if cand else 0.0
