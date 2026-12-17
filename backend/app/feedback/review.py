"""Builds the feedback card of one learner turn.

The language model only rewrites the sentence; corrections and misheard words are
computed by comparing the rewrite with what the learner said (app.feedback.diff), and
pronunciation comes from the phonemes in the audio. Nothing the model invents about
words the learner never said can reach the card.
"""

import asyncio
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from app.feedback import prompt
from app.feedback.card import FeedbackCard, GrammarFix, VocabTip
from app.feedback.diff import Change, compare, overlap
from app.feedback.phonetics import words_of
from app.feedback.pronunciation import Misheard, assess
from app.feedback.recognizer import PhonemeRecognizer
from app.llm.router import AllProvidersFailed, FallbackRouter

log = logging.getLogger("english_tutor")

Preview = Callable[[FeedbackCard], Awaitable[None]]

MAX_FIXES = 3
MIN_OVERLAP = 0.4  # the natural version must keep at least this share of the words
_EN = {"the", "is", "you", "should", "because", "use", "verb", "tense", "with", "when", "are"}
_ES = {"el", "la", "es", "con", "en", "de", "que", "se", "por", "un", "una", "va", "del", "los"}


@dataclass(frozen=True)
class ReviewJob:
    turn_id: int
    level: str
    text: str
    audio: np.ndarray | None  # None for a typed turn


@dataclass
class Checked:
    """The language model's answer after every item was verified."""

    grammar: list[GrammarFix] = field(default_factory=list)
    natural: str | None = None
    vocabulary: list[VocabTip] = field(default_factory=list)
    misheard: list[Misheard] = field(default_factory=list)


def _norm(text: str) -> str:
    return " ".join(words_of(text))


def _text(value: Any) -> str:
    return value.strip().strip('"') if isinstance(value, str) else ""


def looks_english(text: str) -> bool:
    words = words_of(text)
    return sum(w in _EN for w in words) > sum(w in _ES for w in words)


def parse(raw: str) -> dict[str, Any] | None:
    """The JSON object in the answer, tolerating code fences or text around it."""
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else None
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _why(change: Change, explanations: Any) -> str:
    """The model's explanation of this change, if it gave one, in Spanish."""
    wrong, right = _norm(change.wrong), _norm(change.right)
    for item in explanations if isinstance(explanations, list) else []:
        if not isinstance(item, dict):
            continue
        e_wrong, e_right = _norm(_text(item.get("wrong"))), _norm(_text(item.get("right")))
        why = _text(item.get("why"))
        related = (e_wrong and (e_wrong in wrong or wrong in e_wrong)) or (
            e_right and (e_right in right or right in e_right)
        )
        if related and why and not looks_english(why):
            return why
    return ""


def _natural(data: dict[str, Any], text: str, corrected: str) -> str | None:
    natural = _text(data.get("natural"))
    if not natural or _norm(natural) in (_norm(text), _norm(corrected)):
        return None
    if natural.endswith("?") and not text.strip().endswith("?"):
        return None  # a question to the learner, not their sentence rephrased
    if overlap(natural, f"{text} {corrected}") < MIN_OVERLAP:
        return None  # drifted away from what the learner meant
    return natural


def _vocabulary(data: dict[str, Any], said: str) -> list[VocabTip]:
    out: list[VocabTip] = []
    for item in data.get("vocabulary") or []:
        if not isinstance(item, dict):
            continue
        word, meaning, example = (_text(item.get(k)) for k in ("word", "meaning", "example"))
        if word and meaning and example and _norm(word) not in said and not looks_english(meaning):
            out.append(VocabTip(word=word, meaning=meaning, example=example))
    return out[:2]


def check(data: dict[str, Any], text: str, spoken: bool) -> Checked:
    corrected = _text(data.get("corrected")) or text
    changes, swaps = compare(text, corrected, spoken)
    fixes = [
        GrammarFix(wrong=c.wrong, right=c.right, why=_why(c, data.get("explanations")))
        for c in changes
    ]
    return Checked(
        grammar=fixes[:MAX_FIXES],
        natural=_natural(data, text, corrected),
        vocabulary=_vocabulary(data, _norm(text)),
        misheard=[Misheard(s.heard, s.meant) for s in swaps[:2]],
    )


class Reviewer:
    def __init__(self, router: FallbackRouter, recognizer: PhonemeRecognizer | None) -> None:
        self._router = router
        self._recognizer = recognizer

    async def review(
        self, job: ReviewJob, preview: Preview | None = None
    ) -> tuple[FeedbackCard, str | None]:
        """The card, and the provider that reviewed it (None if none could).

        preview receives a pronunciation-only card as soon as the phonemes are known, when
        the language model is still busy (the local one takes ~5 s more)."""
        spoken = job.audio is not None
        heard = asyncio.create_task(self._phonemes(job.audio))
        asking = asyncio.create_task(self._ask(job, spoken))
        try:
            if preview is not None and spoken:
                await asyncio.wait({heard, asking}, return_when=asyncio.FIRST_COMPLETED)
                if heard.done() and not asking.done():
                    await self._preview(job.text, heard.result(), preview)
            checked, provider = await asking
        except BaseException:
            asking.cancel()
            raise
        finally:
            phonemes = await heard
        pronunciation = assess(job.text, phonemes, checked.misheard) if phonemes else []
        card = FeedbackCard(
            spoken=spoken,
            reviewed=provider is not None,
            pronunciation_checked=bool(phonemes),
            grammar=checked.grammar,
            natural=checked.natural,
            vocabulary=checked.vocabulary,
            pronunciation=pronunciation,
        )
        return card, provider

    @staticmethod
    async def _preview(text: str, phonemes: list[str], preview: Preview) -> None:
        tips = assess(text, phonemes) if phonemes else []
        if tips:
            await preview(
                FeedbackCard(
                    spoken=True,
                    reviewed=False,
                    grammar=[],
                    natural=None,
                    vocabulary=[],
                    pronunciation=tips,
                )
            )

    async def _phonemes(self, audio: np.ndarray | None) -> list[str]:
        if audio is None or self._recognizer is None or not self._recognizer.available:
            return []
        started = time.perf_counter()
        phonemes = await asyncio.to_thread(self._recognizer.recognize, audio)
        log.info(
            "phonemes: %.1f s of audio in %.2f s",
            audio.size / 16000,
            time.perf_counter() - started,
        )
        return phonemes

    async def _ask(self, job: ReviewJob, spoken: bool) -> tuple[Checked, str | None]:
        try:
            result = await self._router.complete(
                prompt.messages(job.level, spoken, job.text),
                schema=prompt.LOCAL_SCHEMA,
                max_tokens=prompt.MAX_TOKENS,
                prepare=prompt.for_provider(job.level, spoken),
            )
        except AllProvidersFailed:
            return Checked(), None
        data = parse(result.text)
        if data is None:
            log.warning("feedback: unreadable answer from %s", result.provider)
            return Checked(), None
        return check(data, job.text, spoken), result.provider
