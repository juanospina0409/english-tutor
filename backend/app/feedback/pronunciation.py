"""Pronunciation from the phonemes heard, scored against what the learner meant to say.

Free speech has no script, so the reference is the transcript, with words the speech
recogniser probably misheard replaced by the intended ones (weird -> weather).
Function words are not scored: their reduced forms are correct English.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.feedback.align import Match, align
from app.feedback.card import PronunciationTip, Sound
from app.feedback.phonetics import ipa, normalize, normalize_all, phones_of, respell, words_of
from app.feedback.tips import tip_for

THRESHOLD = 0.3  # mean cost per word: one wrong sound in three is enough (thought -> tot)
MAX_WORDS = 2
MAX_SOUNDS = 2
STOP = {
    "i", "i'm", "i'd", "i'll", "a", "an", "the", "to", "of", "at", "it", "it's", "in", "on",
    "and", "or", "for", "is", "are", "was", "were", "be", "so", "but", "he", "she", "we",
    "you", "they", "my", "your", "his", "her", "our", "would", "can", "can't", "about",
    "that", "this", "with", "as", "do", "does", "did", "have", "has", "had", "not", "um", "uh",
}  # fmt: skip
# Spelled the same, said two ways (live /lɪv/ or /laɪv/): espeak picks one, so they are
# only reported when the language model says which word was meant.
HOMOGRAPHS = {
    "live", "lives", "read", "lead", "close", "use", "used", "wind", "tear", "record",
    "present", "object", "content", "minute", "wound", "bow", "row", "desert", "house",
}  # fmt: skip


@dataclass(frozen=True)
class Misheard:
    heard: str
    meant: str


@dataclass(frozen=True)
class _Scored:
    word: str
    matches: list[Match]

    @property
    def cost(self) -> float:
        return sum(m.cost for m in self.matches) / max(len(self.matches), 1)


def intended_words(text: str, misheard: Sequence[Misheard]) -> tuple[list[str], list[Misheard]]:
    """The words the learner meant, and the misheard pairs that really applied."""
    words = words_of(text)
    applied = []
    for pair in misheard:
        if pair.heard in words:
            words[words.index(pair.heard)] = pair.meant
            applied.append(pair)
    return words, applied


def _score(words: list[str], heard: list[str]) -> list[_Scored]:
    refs = [normalize_all(phones_of(w)) for w in words]
    matches = align([p for ref in refs for p in ref], normalize_all(heard))
    out, start = [], 0
    for word, ref in zip(words, refs, strict=True):
        out.append(_Scored(word, matches[start : start + len(ref)]))
        start += len(ref)
    return out


def _scorable(s: _Scored) -> bool:
    return (
        s.word not in STOP and s.word not in HOMOGRAPHS and s.word.isalpha() and s.cost >= THRESHOLD
    )


def _sounds(matches: list[Match]) -> list[Sound]:
    sounds: list[Sound] = []
    for m in matches:
        if m.cost >= 1 and all(s.expected != m.expected for s in sounds):
            sounds.append(
                Sound(expected=m.expected, heard=m.heard, tip=tip_for(m.expected, m.heard))
            )
    return sounds[:MAX_SOUNDS]


def _tip(word: str, sounds: list[Sound], heard_as: str | None = None) -> PronunciationTip:
    phones = phones_of(word)
    return PronunciationTip(
        word=word, ipa=ipa(phones), guide=respell(phones), heard_as=heard_as, sounds=sounds
    )


def _misheard_tip(pair: Misheard, scored: _Scored | None) -> PronunciationTip:
    sounds = _sounds(scored.matches) if scored else []
    if not sounds:  # compare the two words' dictionary sounds instead
        ref = [p for ph in phones_of(pair.meant) for p in normalize(ph)]
        sounds = _sounds(align(ref, normalize_all(phones_of(pair.heard))))
    return _tip(pair.meant, sounds, heard_as=pair.heard)


def assess(
    text: str, heard: list[str], misheard: Sequence[Misheard] = ()
) -> list[PronunciationTip]:
    words, applied = intended_words(text, misheard)
    if not words or not heard:
        return []
    scored = _score(words, heard)
    by_word = {s.word: s for s in scored}
    tips = [_misheard_tip(pair, by_word.get(pair.meant)) for pair in applied]
    taken = {t.word for t in tips}
    candidates = sorted((s for s in scored if _scorable(s)), key=lambda s: s.cost, reverse=True)
    for s in candidates:
        sounds = _sounds(s.matches)
        if s.word in taken or not sounds or len(tips) >= MAX_WORDS + len(applied):
            continue
        tips.append(_tip(s.word, sounds))
        taken.add(s.word)
    return tips


def sounds_alike(a: str, b: str) -> bool:
    """Guard for the language model's "misheard" guesses: same first sound and at most
    80 % of the sounds different (weird/weather, suit/south, live/leave)."""
    pa, pb = normalize_all(phones_of(a)), normalize_all(phones_of(b))
    if not pa or not pb or pa[0] != pb[0] or a == b:
        return False
    cost = sum(m.cost for m in align(pa, pb)) / max(len(pa), len(pb))
    return cost <= 0.8
