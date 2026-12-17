"""Final transcripts with Groq's hosted Whisper, falling back to local Whisper.

Groq's whisper-large-v3-turbo answers in well under a second and understands accents better
than small.en on CPU. The user's audio is sent to Groq (approved). When Groq fails (quota,
auth, network...) it is put on cooldown and the local model answers, so the turn never stops.
"""

import logging
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

import httpx
import numpy as np

from app.llm.base import FailureKind, ProviderUnavailable
from app.llm.errors import check
from app.speech.tts import to_wav

log = logging.getLogger("english_tutor")

SAMPLE_RATE = 16000
# Same rule as the local transcriber: drop segments Whisper "hears" in silence or noise.
_NO_SPEECH = 0.6
_LOW_LOGPROB = -1.0
_DEFAULT_COOLDOWN: dict[FailureKind, float] = {
    "quota": 60.0,
    "auth": 3600.0,  # a bad key will not fix itself
    "server": 30.0,
    "network": 30.0,
    "timeout": 30.0,
    "bad_response": 60.0,
}


class SpeechToText(Protocol):
    def transcribe(self, audio: np.ndarray) -> str: ...


def kept_text(segments: list[dict[str, Any]]) -> str:
    kept = [
        str(s.get("text", "")).strip()
        for s in segments
        if not (
            float(s.get("no_speech_prob", 0.0)) > _NO_SPEECH
            and float(s.get("avg_logprob", 0.0)) < _LOW_LOGPROB
        )
    ]
    return " ".join(t for t in kept if t).strip()


class CloudTranscriber:
    name = "groq-whisper"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout_s: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._model = model
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout_s,
            transport=transport,
        )

    def transcribe(self, audio: np.ndarray) -> str:
        if audio.size < 1600:
            return ""
        wav = to_wav(audio.astype(np.float32), SAMPLE_RATE)
        try:
            response = self._client.post(
                "/audio/transcriptions",
                files={"file": ("turn.wav", wav, "audio/wav")},
                data={
                    "model": self._model,
                    "language": "en",
                    "response_format": "verbose_json",
                    "temperature": "0",
                },
            )
        except httpx.TimeoutException as exc:
            raise ProviderUnavailable(self.name, "timeout") from exc
        except httpx.TransportError as exc:
            raise ProviderUnavailable(self.name, "network", detail=str(exc)[:200]) from exc
        check(self.name, response)
        try:
            body = response.json()
        except ValueError as exc:
            raise ProviderUnavailable(self.name, "bad_response", detail="not JSON") from exc
        segments = body.get("segments")
        if isinstance(segments, list):
            return kept_text(segments)
        return str(body.get("text", "")).strip()

    def close(self) -> None:
        self._client.close()


class FallbackTranscriber:
    """Cloud first while it works, local otherwise."""

    def __init__(
        self,
        cloud: CloudTranscriber,
        local: SpeechToText,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._cloud = cloud
        self._local = local
        self._clock = clock
        self._lock = threading.Lock()
        self._cooldown_until = 0.0
        self.last_engine = ""

    @property
    def local(self) -> SpeechToText:
        return self._local

    def cooldown_s(self) -> float:
        with self._lock:
            return max(0.0, self._cooldown_until - self._clock())

    def transcribe(self, audio: np.ndarray) -> str:
        if self.cooldown_s() == 0:
            try:
                text = self._cloud.transcribe(audio)
                self.last_engine = self._cloud.name
                return text
            except ProviderUnavailable as error:
                wait = error.retry_after or _DEFAULT_COOLDOWN[error.kind]
                with self._lock:
                    self._cooldown_until = self._clock() + wait
                log.warning("Cloud STT unavailable (%s), local Whisper for %.0f s", error, wait)
        self.last_engine = "local"
        return self._local.transcribe(audio)

    def warm(self) -> None:
        warm = getattr(self._local, "warm", None)
        if warm:
            warm()
