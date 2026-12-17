"""Provider contract shared by cloud and local LLMs."""

from dataclasses import dataclass
from typing import Any, Literal, Protocol

Role = Literal["system", "user", "assistant"]
FailureKind = Literal["quota", "auth", "server", "network", "timeout", "bad_response"]


@dataclass(frozen=True)
class Message:
    role: Role
    content: str


class ProviderUnavailable(Exception):
    """The provider cannot answer now; the router should try the next one."""

    def __init__(
        self, provider: str, kind: FailureKind, retry_after: float | None = None, detail: str = ""
    ) -> None:
        super().__init__(f"{provider}: {kind} {detail}".strip())
        self.provider = provider
        self.kind = kind
        self.retry_after = retry_after
        self.detail = detail


class LLMProvider(Protocol):
    name: str
    is_local: bool

    async def complete(
        self,
        messages: list[Message],
        *,
        json_mode: bool = False,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """schema: JSON Schema the answer must follow (enforced where the API supports it).
        max_tokens: cap on the answer length."""
        ...
