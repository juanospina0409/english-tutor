"""Test doubles: scripted providers and a manual clock."""

from collections import deque
from typing import Any

from app.llm.base import FailureKind, Message, ProviderUnavailable


class FakeProvider:
    def __init__(
        self, name: str, *script: str | tuple[FailureKind, float | None], is_local: bool = False
    ) -> None:
        self.name, self.is_local = name, is_local
        self._script = deque(script)
        self.calls: list[list[Message]] = []
        self.options: list[dict[str, Any]] = []

    async def complete(
        self,
        messages: list[Message],
        *,
        json_mode: bool = False,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> str:
        self.calls.append(messages)
        self.options.append({"json_mode": json_mode, "schema": schema, "max_tokens": max_tokens})
        step = self._script.popleft() if self._script else "ok"
        if isinstance(step, tuple):
            raise ProviderUnavailable(self.name, step[0], step[1])
        return f"{self.name}:{step}"


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now
