import httpx
import numpy as np
import pytest

from app.llm.base import ProviderUnavailable
from app.speech.cloud_stt import CloudTranscriber, FallbackTranscriber, kept_text

AUDIO = np.zeros(16000, dtype=np.float32)


def cloud(handler) -> CloudTranscriber:
    return CloudTranscriber(
        "key",
        "https://groq.test/openai/v1",
        "whisper-large-v3-turbo",
        5.0,
        transport=httpx.MockTransport(handler),
    )


class Local:
    def __init__(self) -> None:
        self.calls = 0

    def transcribe(self, audio: np.ndarray) -> str:
        self.calls += 1
        return "local text"


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_sends_wav_and_keeps_confident_segments() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.content
        return httpx.Response(
            200,
            json={
                "text": "ignored",
                "segments": [
                    {"text": " I went to the store.", "no_speech_prob": 0.01, "avg_logprob": -0.2},
                    {"text": " Thank you.", "no_speech_prob": 0.9, "avg_logprob": -1.5},
                ],
            },
        )

    assert cloud(handler).transcribe(AUDIO) == "I went to the store."
    assert seen["url"] == "https://groq.test/openai/v1/audio/transcriptions"
    assert seen["auth"] == "Bearer key"
    body = seen["body"]
    assert isinstance(body, bytes)
    assert b"RIFF" in body and b"whisper-large-v3-turbo" in body and b"verbose_json" in body


def test_short_audio_is_not_sent() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("should not call")

    assert cloud(handler).transcribe(np.zeros(100, dtype=np.float32)) == ""


def test_quota_error_carries_retry_after() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"retry-after": "42"}, text="rate limited")

    with pytest.raises(ProviderUnavailable) as info:
        cloud(handler).transcribe(AUDIO)
    assert info.value.kind == "quota" and info.value.retry_after == 42.0


def test_falls_back_and_cools_down() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(429, headers={"retry-after": "30"})

    clock, local = Clock(), Local()
    stt = FallbackTranscriber(cloud(handler), local, clock=clock)
    assert stt.transcribe(AUDIO) == "local text"
    assert stt.transcribe(AUDIO) == "local text"
    assert calls["n"] == 1  # on cooldown: Groq not asked again
    assert stt.last_engine == "local"
    clock.now += 31
    stt.transcribe(AUDIO)
    assert calls["n"] == 2


def test_network_error_falls_back() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    local = Local()
    stt = FallbackTranscriber(cloud(handler), local, clock=Clock())
    assert stt.transcribe(AUDIO) == "local text"
    assert stt.cooldown_s() == 30.0


def test_cloud_answer_is_used() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"text": " Hello there. "})

    local = Local()
    stt = FallbackTranscriber(cloud(handler), local, clock=Clock())
    assert stt.transcribe(AUDIO) == "Hello there."
    assert local.calls == 0 and stt.last_engine == "groq-whisper"


def test_kept_text_handles_missing_fields() -> None:
    assert kept_text([{"text": "Hi"}, {}]) == "Hi"
