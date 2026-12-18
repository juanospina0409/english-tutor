"""Turn the stored history into provider messages.

Cloud models get the full history. The small local model gets the system prompt plus the
most recent turns that fit a character budget, so a fallback mid-conversation continues
from the same point. (Phase 4 adds a summary of the trimmed part.)
"""

from collections.abc import Sequence

from app.conversation.prompts import OPENING
from app.llm.base import LLMProvider, Message, Role
from app.llm.router import Prepare


def build_messages(
    system: str, history: Sequence[tuple[str, str]], user_text: str
) -> list[Message]:
    messages = [Message("system", system)]
    if history and history[0][0] == "assistant":
        # The tutor opened the session: restore the request it answered, as providers
        # expect the conversation to start with the user.
        messages.append(Message("user", OPENING))
    messages += [Message(_role(role), content) for role, content in history]
    messages.append(Message("user", user_text))
    return messages


def _role(role: str) -> Role:
    if role not in ("user", "assistant"):
        raise ValueError(f"unexpected role in history: {role}")
    return role  # type: ignore[return-value]


def trim_for_budget(messages: list[Message], budget_chars: int) -> list[Message]:
    system, rest = messages[0], messages[1:]
    kept: list[Message] = []
    used = 0
    for message in reversed(rest):
        if kept and used + len(message.content) > budget_chars:
            break
        kept.append(message)
        used += len(message.content)
    kept.reverse()
    # Providers expect the conversation to start with the user after the system prompt.
    while len(kept) > 1 and kept[0].role != "user":
        kept.pop(0)
    return [system, *kept]


def for_provider(budget_chars: int) -> Prepare:
    def prepare(provider: LLMProvider, messages: list[Message]) -> list[Message]:
        return trim_for_budget(messages, budget_chars) if provider.is_local else messages

    return prepare
