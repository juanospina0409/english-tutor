"""Voice activity detection for hands-free mode.

SileroStream runs the Silero VAD ONNX model that ships with faster-whisper frame by frame
(no torch needed). Endpointer turns per-frame speech probabilities into utterances.
"""

from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np

SAMPLE_RATE = 16000
FRAME = 512  # 32 ms at 16 kHz: the frame size Silero expects
FRAME_MS = FRAME * 1000 // SAMPLE_RATE
_CONTEXT = 64


@lru_cache
def _session():  # type: ignore[no-untyped-def]
    import faster_whisper
    import onnxruntime

    path = Path(faster_whisper.__file__).parent / "assets" / "silero_vad_v6.onnx"
    opts = onnxruntime.SessionOptions()
    opts.inter_op_num_threads = 1
    opts.intra_op_num_threads = 1
    opts.log_severity_level = 4
    return onnxruntime.InferenceSession(
        str(path), providers=["CPUExecutionProvider"], sess_options=opts
    )


class SileroStream:
    """Speech probability per 512-sample frame, keeping the model state between calls."""

    def __init__(self) -> None:
        self._session = _session()
        self.reset()

    def reset(self) -> None:
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._context = np.zeros(_CONTEXT, dtype=np.float32)

    def prob(self, frame: np.ndarray) -> float:
        batch = np.concatenate([self._context, frame])[None, :].astype(np.float32)
        out, self._h, self._c = self._session.run(
            None, {"input": batch, "h": self._h, "c": self._c}
        )
        self._context = frame[-_CONTEXT:]
        return float(np.asarray(out).reshape(-1)[0])


Event = Literal["start", "end"]


@dataclass(frozen=True)
class EndpointConfig:
    threshold: float = 0.5
    silence_ms: int = 700
    max_s: float = 30.0
    start_frames: int = 3  # ~100 ms of speech before we call it an utterance
    preroll_frames: int = 10  # keep ~320 ms before the start so the first word is not cut


class Endpointer:
    """Finds where an utterance starts and ends from per-frame speech probabilities."""

    def __init__(self, config: EndpointConfig) -> None:
        self._cfg = config
        self._preroll: deque[np.ndarray] = deque(maxlen=config.preroll_frames)
        self._frames: list[np.ndarray] = []
        self._voiced = 0
        self._silent = 0
        self.in_speech = False
        self.voiced_frames = 0  # frames of the utterance up to its last voiced one

    @property
    def silent_ms(self) -> int:
        """Length of the pause at the end of the utterance so far."""
        return self._silent * FRAME_MS if self.in_speech else 0

    def feed(self, frame: np.ndarray, prob: float) -> Event | None:
        if not self.in_speech:
            return self._idle(frame, prob)
        self._frames.append(frame)
        # Hysteresis: once speaking, only clearly quiet frames count as silence.
        self._silent = self._silent + 1 if prob < self._cfg.threshold - 0.15 else 0
        if self._silent == 0:
            self.voiced_frames = len(self._frames)
        too_long = len(self._frames) * FRAME_MS >= round(self._cfg.max_s * 1000)
        if self._silent * FRAME_MS >= self._cfg.silence_ms or too_long:
            self.in_speech = False
            return "end"
        return None

    def _idle(self, frame: np.ndarray, prob: float) -> Event | None:
        self._preroll.append(frame)
        self._voiced = self._voiced + 1 if prob >= self._cfg.threshold else 0
        if self._voiced < self._cfg.start_frames:
            return None
        self.in_speech = True
        self._frames = list(self._preroll)
        self._preroll.clear()
        self._voiced = self._silent = 0
        self.voiced_frames = len(self._frames)
        return "start"

    def audio(self) -> np.ndarray:
        """Audio of the current (or just finished) utterance."""
        if not self._frames:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(self._frames)

    def take(self) -> np.ndarray:
        audio = self.audio()
        self.reset()
        return audio

    def reset(self) -> None:
        self._preroll.clear()
        self._frames = []
        self._voiced = self._silent = self.voiced_frames = 0
        self.in_speech = False
