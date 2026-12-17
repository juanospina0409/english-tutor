"""Prepare tutor text for speech: clean it and split it into sentences so the first one
can be spoken while the rest are still being synthesised."""

import re

_MARKUP = re.compile(r"[*_`#>~]+")
# Emoji and other pictographs (outside the Basic Multilingual Plane, plus common symbols).
_PICTO = re.compile("[\U00010000-\U0010ffff☀-➿️]")
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
_MIN_CHARS = 12


def clean_for_speech(text: str) -> str:
    text = _PICTO.sub("", _MARKUP.sub("", text))
    return re.sub(r"\s+", " ", text).strip()


def split_sentences(text: str) -> list[str]:
    """Sentences of the cleaned text; very short ones ("Great!") are joined to the next."""
    pieces = [p for p in _SENTENCE_END.split(clean_for_speech(text)) if p]
    sentences: list[str] = []
    carry = ""
    for piece in pieces:
        joined = f"{carry} {piece}".strip()
        if len(joined) < _MIN_CHARS:
            carry = joined
            continue
        sentences.append(joined)
        carry = ""
    if carry:
        if sentences:
            sentences[-1] = f"{sentences[-1]} {carry}"
        else:
            sentences.append(carry)
    return sentences
