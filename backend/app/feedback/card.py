"""The feedback card shown under each learner turn, as sent to the browser and stored."""

from pydantic import BaseModel, Field


class Sound(BaseModel):
    expected: str
    heard: str | None
    tip: str


class PronunciationTip(BaseModel):
    word: str
    ipa: str
    guide: str  # respelling for a Spanish reader, stressed syllable in capitals
    heard_as: str | None = None  # the word speech recognition understood instead
    sounds: list[Sound] = Field(default_factory=list)


class GrammarFix(BaseModel):
    wrong: str
    right: str
    why: str


class VocabTip(BaseModel):
    word: str
    meaning: str
    example: str


class FeedbackCard(BaseModel):
    spoken: bool  # typed turns have no pronunciation section
    reviewed: bool  # False when no language model could review grammar this time
    # False when the phonemes could not be analysed (no phoneme model): an empty
    # pronunciation list then means "not checked", not "perfect". Old cards default to True.
    pronunciation_checked: bool = True
    grammar: list[GrammarFix] = Field(default_factory=list)
    natural: str | None = None
    vocabulary: list[VocabTip] = Field(default_factory=list)
    pronunciation: list[PronunciationTip] = Field(default_factory=list)
