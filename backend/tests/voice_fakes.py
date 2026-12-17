"""Test doubles for voice sessions: a loudness 'VAD', an outbox and scripted STT/TTS/LLM."""

import json
import struct
from typing import Any

import numpy as np

from app.conversation.service import TurnOutcome
from app.feedback.review import ReviewJob
from app.llm.router import AllProvidersFailed, RoutedCompletion
from app.speech.vad import FRAME, FRAME_MS, EndpointConfig
from app.voice.capture import Capture

REPLY = "Nice! Where are you going? Tell me about it."
ENDPOINT = EndpointConfig(silence_ms=FRAME_MS * 3, start_frames=2, preroll_frames=2)


class LoudnessVad:
    """Speech probability 1.0 for loud frames, 0.0 for quiet ones."""

    resets = 0

    def prob(self, frame: np.ndarray) -> float:
        return 1.0 if float(np.abs(frame).mean()) > 0.1 else 0.0

    def reset(self) -> None:
        self.resets += 1


def pcm(value: float, frames: int = 1) -> bytes:
    samples = np.full(FRAME * frames, value * 32767, dtype="<i2")
    return samples.tobytes()


def capture() -> Capture:
    return Capture(LoudnessVad, ENDPOINT)


class Outbox:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self.audio: list[tuple[dict[str, Any], bytes]] = []

    async def send_json(self, data: Any) -> None:
        self.events.append(data)

    async def send_bytes(self, data: bytes) -> None:
        (size,) = struct.unpack(">I", data[:4])
        self.audio.append((json.loads(data[4 : 4 + size]), data[4 + size :]))

    def types(self) -> list[str]:
        return [e["type"] for e in self.events]


class Script:
    """Scripted STT, TTS and tutor reply that record what they were given."""

    def __init__(self, heard: str = "I like travel", reply: str = REPLY) -> None:
        self.heard, self.reply_text = heard, reply
        self.stt_calls: list[int] = []
        self.tts_calls: list[str] = []
        self.replies: list[str] = []
        self.reviews: list[ReviewJob] = []
        self.fail = False

    def stt(self, audio: np.ndarray) -> str:
        self.stt_calls.append(audio.size)
        return self.heard

    def tts(self, text: str) -> bytes:
        self.tts_calls.append(text)
        return f"wav:{text}".encode()

    async def reply(self, text: str) -> TurnOutcome:
        self.replies.append(text)
        if self.fail:
            raise AllProvidersFailed([])
        completion = RoutedCompletion(text=self.reply_text, provider="ollama", is_local=True)
        return TurnOutcome(reply=completion, user_turn_id=100 + len(self.replies), level="B1")

    async def review(self, job: ReviewJob, preview: Any = None) -> dict[str, Any]:
        self.reviews.append(job)
        return {"turn": job.turn_id, "text": job.text}
