"""HTTP-level behaviour of the providers, with a mocked transport (no network)."""

import httpx
import pytest

from app.llm.base import Message, ProviderUnavailable
from app.llm.providers import OllamaProvider, OpenAICompatProvider

MSGS = [Message("user", "Hi!")]
OK_CLOUD = {"choices": [{"message": {"content": "Hello there!"}}]}


def cloud(handler) -> OpenAICompatProvider:
    return OpenAICompatProvider(
        "groq", "https://api.test/v1", "key", "m", 5, transport=httpx.MockTransport(handler)
    )


async def test_cloud_success_returns_text_and_sends_auth():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["url"] = str(request.url)
        return httpx.Response(200, json=OK_CLOUD)

    assert await cloud(handler).complete(MSGS) == "Hello there!"
    assert seen == {"auth": "Bearer key", "url": "https://api.test/v1/chat/completions"}


@pytest.mark.parametrize(
    ("status", "headers", "body", "kind", "retry"),
    [
        (429, {"retry-after": "30"}, "{}", "quota", 30.0),
        (429, {}, '{"error": {"details": [{"retryDelay": "37s"}]}}', "quota", 37.0),
        (401, {}, "{}", "auth", None),
        (403, {}, "{}", "auth", None),
        (503, {}, "{}", "server", None),
        (400, {}, "{}", "bad_response", None),
    ],
)
async def test_cloud_http_errors_are_classified(status, headers, body, kind, retry):
    provider = cloud(lambda r: httpx.Response(status, headers=headers, text=body))
    with pytest.raises(ProviderUnavailable) as err:
        await provider.complete(MSGS)
    assert (err.value.kind, err.value.retry_after) == (kind, retry)


@pytest.mark.parametrize(
    ("exc", "kind"),
    [
        (httpx.ConnectError("down"), "network"),
        (httpx.ReadTimeout("slow"), "timeout"),
    ],
)
async def test_cloud_transport_errors_are_classified(exc, kind):
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc

    with pytest.raises(ProviderUnavailable) as err:
        await cloud(handler).complete(MSGS)
    assert err.value.kind == kind


@pytest.mark.parametrize("payload", [{"choices": []}, {"choices": [{"message": {"content": ""}}]}])
async def test_cloud_unexpected_payload_is_bad_response(payload):
    with pytest.raises(ProviderUnavailable) as err:
        await cloud(lambda r: httpx.Response(200, json=payload)).complete(MSGS)
    assert err.value.kind == "bad_response"


async def test_cloud_invalid_json_is_bad_response():
    with pytest.raises(ProviderUnavailable) as err:
        await cloud(lambda r: httpx.Response(200, text="<html>")).complete(MSGS)
    assert err.value.kind == "bad_response"


async def test_ollama_disables_thinking_and_keeps_model_loaded():
    sent = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(httpx.Response(200, content=request.content).json())
        return httpx.Response(200, json={"message": {"content": "Local hello"}})

    provider = OllamaProvider(
        "http://ollama", "gemma3:4b", 5, transport=httpx.MockTransport(handler)
    )
    assert await provider.complete(MSGS, json_mode=True) == "Local hello"
    assert (sent["think"], sent["keep_alive"], sent["format"], sent["stream"]) == (
        False,
        "30m",
        "json",
        False,
    )


async def test_ollama_warm_up_loads_the_model_with_the_chat_options():
    bodies: dict[str, dict] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        bodies[request.url.path] = httpx.Response(200, content=request.content).json()
        return httpx.Response(200, json={"message": {"content": "ok"}})

    provider = OllamaProvider(
        "http://ollama", "gemma3:4b", 5, transport=httpx.MockTransport(handler)
    )
    await provider.warm_up()
    await provider.complete(MSGS)
    warm, chat = bodies["/api/generate"], bodies["/api/chat"]
    # Same load option (no reload for chat); the warm-up also runs one token.
    assert warm["options"]["num_ctx"] == chat["options"]["num_ctx"] == 8192
    assert warm["keep_alive"] == chat["keep_alive"]
    assert (warm["prompt"], warm["options"]["num_predict"]) == ("Hi", 1)
    assert warm["keep_alive"] == chat["keep_alive"] == "30m"


async def test_ollama_enforces_the_schema_and_caps_length_without_reloading():
    sent = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(httpx.Response(200, content=request.content).json())
        return httpx.Response(200, json={"message": {"content": "{}"}})

    provider = OllamaProvider(
        "http://ollama", "gemma3:4b", 5, transport=httpx.MockTransport(handler)
    )
    schema = {"type": "object", "properties": {"corrected": {"type": "string"}}}
    await provider.complete(MSGS, schema=schema, max_tokens=200)
    assert sent["format"] == schema
    assert sent["options"] == {"num_ctx": 8192, "num_predict": 200}  # same num_ctx: no reload


async def test_cloud_gets_json_object_and_max_tokens_for_a_schema():
    sent = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(httpx.Response(200, content=request.content).json())
        return httpx.Response(200, json=OK_CLOUD)

    await cloud(handler).complete(MSGS, schema={"type": "object"}, max_tokens=300)
    assert sent["response_format"] == {"type": "json_object"}
    assert sent["max_tokens"] == 300
