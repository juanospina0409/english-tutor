"""What the language model is asked about each learner sentence.

The model only rewrites the sentence (minimal correction + natural version); the
corrections themselves are computed in code (app.feedback.diff). Measured on gemma3:4b:
asking it to list mistakes took 22 s per card and invented errors in correct sentences;
the rewrite takes ~6 s. Cloud models also explain each correction and suggest
vocabulary; the local one does not, because its explanations were often wrong.
"""

from typing import Any

from app.llm.base import LLMProvider, Message
from app.llm.router import Prepare

MAX_TOKENS = 500  # the local schema closes the JSON well before this
NEXT = {"A2": "B1", "B1": "B2", "B2": "C1", "C1": "C2"}

# Enforced by Ollama while generating; cloud APIs get json_object and the prompt.
LOCAL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"corrected": {"type": "string"}, "natural": {"type": "string"}},
    "required": ["corrected", "natural"],
}

_CORE = """You help a Spanish-speaking English learner (CEFR {level}).
- "corrected": the learner's sentence with only the grammar mistakes fixed. Change as few
  words as possible and keep every other word exactly the same. If there is no mistake,
  copy the sentence unchanged.{spoken}
- "natural": the same idea in one sentence, the way a native speaker would say it.
  Keep the learner's meaning; never a comment or a question to the learner."""

_SPOKEN = """
  The sentence comes from speech recognition: ignore capitalization and punctuation, and
  if a word makes no sense there, replace it with the similar-sounding word that fits
  ("the weird is nice today" -> "the weather is nice today")."""

_LOCAL_TAIL = '\nAnswer with JSON only: {"corrected": "...", "natural": "..."}'

_CLOUD_TAIL = """
- "explanations": one item per mistake you fixed: the words before and after, and "why"
  in ONE short sentence IN SPANISH. Empty list if there was no mistake.
- "vocabulary": 0 to 2 useful {next_level} words or phrases the learner could have used
  here and did not; "meaning" IN SPANISH, "example" a short English sentence.
Answer with JSON only:
{{"corrected": "...", "natural": "...",
 "explanations": [{{"wrong": "...", "right": "...", "why": "..."}}],
 "vocabulary": [{{"word": "...", "meaning": "...", "example": "..."}}]}}"""


def system_prompt(level: str, spoken: bool, local: bool) -> str:
    core = _CORE.format(level=level, spoken=_SPOKEN if spoken else "")
    if local:
        return core + _LOCAL_TAIL
    return core + _CLOUD_TAIL.format(next_level=NEXT.get(level, "B2"))


def messages(level: str, spoken: bool, sentence: str) -> list[Message]:
    # No tutor context: gemma3 blended the tutor's question into the learner's sentence.
    return [
        Message("system", system_prompt(level, spoken, local=False)),
        Message("user", f'Learner said: "{sentence}"'),
    ]


def for_provider(level: str, spoken: bool) -> Prepare:
    """Router hook: the local model gets the short prompt."""

    def prepare(provider: LLMProvider, msgs: list[Message]) -> list[Message]:
        if not provider.is_local:
            return msgs
        return [Message("system", system_prompt(level, spoken, local=True)), *msgs[1:]]

    return prepare
