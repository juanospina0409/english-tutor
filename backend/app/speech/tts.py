"""Text to speech with Kokoro (local ONNX). Returns 16-bit mono WAV bytes."""

import io
import threading
import wave
from pathlib import Path
from typing import Any

import numpy as np


def to_wav(samples: np.ndarray, sample_rate: int) -> bytes:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm.tobytes())
    return buffer.getvalue()


class Speaker:
    def __init__(self, models_dir: str, voice: str) -> None:
        self._dir = Path(models_dir) / "kokoro"
        self._voice = voice
        self._model: Any = None
        self._lock = threading.Lock()

    def load(self) -> Any:
        with self._lock:
            if self._model is None:
                from kokoro_onnx import Kokoro

                self._model = Kokoro(
                    str(self._dir / "kokoro-v1.0.onnx"), str(self._dir / "voices-v1.0.bin")
                )
            return self._model

    def synth(self, text: str, speed: float = 1.0) -> bytes:
        samples, sample_rate = self.load().create(
            text, voice=self._voice, speed=speed, lang="en-us"
        )
        return to_wav(np.asarray(samples), sample_rate)
