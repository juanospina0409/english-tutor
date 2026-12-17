"""Concrete providers: any OpenAI-compatible cloud API (Groq, Gemini) and local Ollama."""

from dataclasses import asdict
from typing import Any

import httpx

from app.llm.base import Message, ProviderUnavailable
from app.llm.errors import check, guarded


def _client(timeout: float, transport: httpx.AsyncBaseTransport | None) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=timeout, transport=transport)


def _content(provider: str, data: Any, *path: str | int) -> str:
    try:
        for key in path:
            data = data[key]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderUnavailable(provider, "bad_response", detail="unexpected shape") from exc
    if not isinstance(data, str) or not data.strip():
        raise ProviderUnavailable(provider, "bad_response", detail="empty content")
    return data


def _json(provider: str, response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError as exc:
        raise ProviderUnavailable(provider, "bad_response", detail="invalid JSON") from exc


class OpenAICompatProvider:
    is_local = False

    def __init__(
        self,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.name, self.base_url, self.model = name, base_url.rstrip("/"), model
        self._key, self._timeout, self._transport = api_key, timeout, transport

    async def complete(
        self,
        messages: list[Message],
        *,
        json_mode: bool = False,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> str:
        body: dict[str, Any] = {
            "model": self.model,
            "temperature": 0.6,
            "messages": [asdict(m) for m in messages],
        }
        # json_object, not json_schema: not every Groq/Gemini model accepts a schema, so the
        # prompt describes it and the caller validates the answer.
        if json_mode or schema:
            body["response_format"] = {"type": "json_object"}
        if max_tokens:
            body["max_tokens"] = max_tokens
        headers = {"Authorization": f"Bearer {self._key}"}

        async def call() -> httpx.Response:
            async with _client(self._timeout, self._transport) as client:
                return await client.post(
                    f"{self.base_url}/chat/completions", json=body, headers=headers
                )

        response = await guarded(self.name, call)
        check(self.name, response)
        return _content(self.name, _json(self.name, response), "choices", 0, "message", "content")


# Warm-up and chat must use the same load options: a different num_ctx makes Ollama
# reload the whole model on the first real turn (minutes on CPU).
_OLLAMA_LOAD: dict[str, Any] = {"options": {"num_ctx": 8192}}


class OllamaProvider:
    name = "ollama"
    is_local = True

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float,
        transport: httpx.AsyncBaseTransport | None = None,
        keep_alive: str = "30m",
    ) -> None:
        self.base_url, self.model = base_url.rstrip("/"), model
        self._timeout, self._transport = timeout, transport
        self.keep_alive = keep_alive  # how long Ollama keeps the model in RAM after a call

    async def complete(
        self,
        messages: list[Message],
        *,
        json_mode: bool = False,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> str:
        options = dict(_OLLAMA_LOAD["options"])  # same num_ctx as the warm-up: no reload
        if max_tokens:
            options["num_predict"] = max_tokens
        body: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "think": False,
            **_OLLAMA_LOAD,
            "keep_alive": self.keep_alive,
            "options": options,
            "messages": [asdict(m) for m in messages],
        }
        if schema:  # structured output: generation cannot leave the schema
            body["format"] = schema
        elif json_mode:
            body["format"] = "json"

        async def call() -> httpx.Response:
            async with _client(self._timeout, self._transport) as client:
                return await client.post(f"{self.base_url}/api/chat", json=body)

        response = await guarded(self.name, call)
        check(self.name, response)
        return _content(self.name, _json(self.name, response), "message", "content")

    async def warm_up(self) -> None:
        """Load the model and run one token, so its weights are really read into RAM.

        A load without a prompt only maps the weights: the first real turn then read 3 GB
        from disk and took 32 s instead of 4 s. num_predict is not a load option, so the
        model is not reloaded for chat.
        """
        options = {**_OLLAMA_LOAD["options"], "num_predict": 1}
        body = {"model": self.model, "prompt": "Hi", "stream": False, "keep_alive": self.keep_alive}
        async with _client(self._timeout, self._transport) as client:
            await client.post(f"{self.base_url}/api/generate", json={**body, "options": options})
