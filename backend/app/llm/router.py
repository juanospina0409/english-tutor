"""Ordered fallback across providers: cloud first, local Ollama as the last resort.

A cloud provider that fails is put on cooldown (the time the API asks for, or a default
per failure kind) and skipped until it expires; then it is tried first again. A short
rate-limit wait (up to SHORT_WAIT_S) is waited out instead, once. Local providers are never
put on cooldown: they are always the final attempt.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.llm.base import FailureKind, LLMProvider, Message, ProviderUnavailable

log = logging.getLogger("english_tutor")

DEFAULT_COOLDOWN_S: dict[FailureKind, float] = {
    "quota": 60,
    "auth": 3600,
    "server": 30,
    "network": 15,
    "timeout": 30,
    "bad_response": 60,
}
# Gemini's free tier answers a burst with "retry in ~3 s". Waiting that long beats the local
# model, which may need 20-40 s to load: a cloud provider asking for at most this is waited for.
SHORT_WAIT_S = 5.0
Prepare = Callable[[LLMProvider, list[Message]], list[Message]]


@dataclass(frozen=True)
class FallbackEvent:
    provider: str
    kind: FailureKind
    retry_after: float | None


@dataclass(frozen=True)
class RoutedCompletion:
    text: str
    provider: str
    is_local: bool
    fallbacks: list[FallbackEvent] = field(default_factory=list)


class AllProvidersFailed(Exception):
    def __init__(self, events: list[FallbackEvent]) -> None:
        super().__init__("; ".join(f"{e.provider}: {e.kind}" for e in events))
        self.events = events


class FallbackRouter:
    def __init__(
        self,
        providers: Sequence[LLMProvider],
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._providers = list(providers)
        self._clock, self._sleep = clock, sleep
        self._cooldown_until: dict[str, float] = {}

    @property
    def only_local(self) -> bool:
        return all(p.is_local for p in self._providers)

    def status(self) -> list[dict[str, object]]:
        now = self._clock()
        return [
            {
                "name": p.name,
                "is_local": p.is_local,
                "cooldown_s": max(0.0, round(self._cooldown_until.get(p.name, 0) - now, 1)),
            }
            for p in self._providers
        ]

    def _ready(self) -> list[LLMProvider]:
        now = self._clock()
        return [
            p for p in self._providers if p.is_local or self._cooldown_until.get(p.name, 0) <= now
        ]

    def _cool_down(self, error: ProviderUnavailable, provider: LLMProvider) -> None:
        if provider.is_local:
            return
        wait = error.retry_after if error.retry_after else DEFAULT_COOLDOWN_S[error.kind]
        self._cooldown_until[provider.name] = self._clock() + wait

    def _wait_before(self, provider: LLMProvider) -> float | None:
        """Seconds to wait before trying a provider, or None to skip it (long cooldown)."""
        if provider.is_local:
            return 0.0
        left = self._cooldown_until.get(provider.name, 0) - self._clock()
        if left <= 0:
            return 0.0
        return left if left <= SHORT_WAIT_S else None

    async def complete(
        self,
        messages: list[Message],
        *,
        json_mode: bool = False,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
        prepare: Prepare | None = None,
    ) -> RoutedCompletion:
        events: list[FallbackEvent] = []
        for provider in self._providers:
            wait = self._wait_before(provider)
            payload = prepare(provider, messages) if prepare else messages
            retried = False
            while wait is not None:
                if wait:
                    await self._sleep(wait)
                try:
                    text = await provider.complete(
                        payload, json_mode=json_mode, schema=schema, max_tokens=max_tokens
                    )
                except ProviderUnavailable as error:
                    self._cool_down(error, provider)
                    events.append(FallbackEvent(provider.name, error.kind, error.retry_after))
                    short = error.kind == "quota" and (error.retry_after or 99) <= SHORT_WAIT_S
                    wait = error.retry_after if short and not retried else None
                    retried = True
                    log.warning(
                        "%s unavailable (%s, retry after %s s), %s: %s",
                        provider.name,
                        error.kind,
                        error.retry_after,
                        "waiting for it" if wait else "next provider",
                        error.detail[:160] or "-",
                    )
                    continue
                self._cooldown_until.pop(provider.name, None)
                return RoutedCompletion(text, provider.name, provider.is_local, events)
        raise AllProvidersFailed(events)
