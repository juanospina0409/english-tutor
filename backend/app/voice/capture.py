"""Turns the browser's raw audio (16 kHz mono PCM16) into utterances.

Push-to-talk: everything between ptt_start and ptt_stop is one utterance.
Hands-free: Silero VAD + Endpointer decide where an utterance starts and ends.
"""

from collections.abc import Callable
from typing import Literal, Protocol

import numpy as np

from app.speech.vad import FRAME, EndpointConfig, Endpointer, Event

Mode = Literal["ptt", "handsfree"]
MODES: tuple[Mode, ...] = ("ptt", "handsfree")


class Vad(Protocol):
    def prob(self, frame: np.ndarray) -> float: ...
    def reset(self) -> None: ...


def pcm16_to_float(data: bytes) -> np.ndarray:
    usable = len(data) - len(data) % 2
    return np.frombuffer(data[:usable], dtype="<i2").astype(np.float32) / 32768.0


class Capture:
    def __init__(self, vad_factory: Callable[[], Vad], endpoint: EndpointConfig) -> None:
        self.mode: Mode = "ptt"
        self.recording = False
        self._vad_factory = vad_factory
        self._vad: Vad | None = None
        self._endpointer = Endpointer(endpoint)
        self._pending = np.zeros(0, dtype=np.float32)
        self._ptt: list[np.ndarray] = []
        self._finished: np.ndarray | None = None
        # Samples of the finished utterance up to its last voiced frame (hands-free only).
        self.finished_voiced: int | None = None

    def set_mode(self, mode: Mode) -> None:
        self.mode = mode
        self.reset()

    def ptt_start(self) -> None:
        self._ptt = []
        self.recording = True

    def ptt_stop(self) -> np.ndarray:
        audio = self.current_audio()
        self.recording = False
        self._ptt = []
        return audio

    def feed(self, data: bytes) -> list[Event]:
        samples = pcm16_to_float(data)
        if self.mode == "ptt":
            if self.recording:
                self._ptt.append(samples)
            return []
        return self._feed_vad(samples)

    def _feed_vad(self, samples: np.ndarray) -> list[Event]:
        if self._vad is None:
            self._vad = self._vad_factory()
        audio = np.concatenate([self._pending, samples])
        usable = len(audio) - len(audio) % FRAME
        self._pending = audio[usable:]
        events: list[Event] = []
        for start in range(0, usable, FRAME):
            frame = audio[start : start + FRAME]
            event = self._endpointer.feed(frame, self._vad.prob(frame))
            if event:
                events.append(event)
            if event == "end":
                self.finished_voiced = self._endpointer.voiced_frames * FRAME
                self._finished = self._endpointer.take()
                break  # the session is busy from here on; later audio is dropped
        return events

    @property
    def speech_active(self) -> bool:
        return self.recording if self.mode == "ptt" else self._endpointer.in_speech

    def current_audio(self) -> np.ndarray:
        if self.mode == "ptt":
            return np.concatenate(self._ptt) if self._ptt else np.zeros(0, dtype=np.float32)
        return self._endpointer.audio()

    @property
    def pause_ms(self) -> int:
        """How long the learner has been quiet inside the current hands-free utterance."""
        return 0 if self.mode == "ptt" else self._endpointer.silent_ms

    @property
    def voiced_samples(self) -> int:
        """Samples of the current hands-free utterance up to its last voiced frame."""
        return self._endpointer.voiced_frames * FRAME

    def finished(self) -> np.ndarray:
        audio, self._finished = self._finished, None
        return audio if audio is not None else np.zeros(0, dtype=np.float32)

    def reset(self) -> None:
        self.recording = False
        self._ptt = []
        self._pending = np.zeros(0, dtype=np.float32)
        self._finished = None
        self.finished_voiced = None
        self._endpointer.reset()
        if self._vad is not None:
            self._vad.reset()
