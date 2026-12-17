"""Speech to text with faster-whisper (local, CPU, int8)."""

import logging
import threading
from typing import Any

import numpy as np

log = logging.getLogger("english_tutor")

# Whisper tends to "hear" these on silence or noise; drop them when confidence is low.
_NO_SPEECH = 0.6


class Transcriber:
    def __init__(self, model_name: str, cpu_threads: int) -> None:
        self._name = model_name
        self._threads = cpu_threads
        self._model: Any = None
        self._lock = threading.Lock()

    def load(self) -> Any:
        with self._lock:
            if self._model is None:
                self._model = self._open()
            return self._model

    def warm(self) -> None:
        """Load and run once: the first inference of small.en took 6.4 s instead of 2.5 s."""
        segments, _ = self.load().transcribe(
            np.zeros(16000, dtype=np.float32), language="en", beam_size=1, without_timestamps=True
        )
        list(segments)  # transcription is lazy until consumed

    def _open(self) -> Any:
        from faster_whisper import WhisperModel

        kwargs = {"device": "cpu", "compute_type": "int8", "cpu_threads": self._threads}
        try:  # works offline when the model is already cached
            return WhisperModel(self._name, local_files_only=True, **kwargs)
        except Exception:  # noqa: BLE001 - not cached yet: download it once
            log.info("Downloading Whisper model %s", self._name)
            return WhisperModel(self._name, **kwargs)

    def transcribe(self, audio: np.ndarray) -> str:
        if audio.size < 1600:  # under 0.1 s: nothing to recognise
            return ""
        segments, _ = self.load().transcribe(
            audio.astype(np.float32),
            language="en",
            beam_size=1,
            vad_filter=False,
            condition_on_previous_text=False,
            without_timestamps=True,
        )
        kept = [
            s.text.strip()
            for s in segments
            if not (s.no_speech_prob > _NO_SPEECH and s.avg_logprob < -1.0)
        ]
        return " ".join(t for t in kept if t).strip()
