"""On-demand translation of a tutor phrase into Spanish (never automatic)."""

from app.llm.base import Message
from app.llm.router import FallbackRouter, RoutedCompletion

SYSTEM = (
    "You translate English into natural Latin American Spanish for a language learner. "
    "Reply with the Spanish translation only: no quotes, notes or explanations."
)


async def to_spanish(router: FallbackRouter, text: str) -> RoutedCompletion:
    messages = [Message("system", SYSTEM), Message("user", text)]
    result = await router.complete(messages)
    return RoutedCompletion(
        text=result.text.strip().strip('"«»').strip(),
        provider=result.provider,
        is_local=result.is_local,
        fallbacks=result.fallbacks,
    )
