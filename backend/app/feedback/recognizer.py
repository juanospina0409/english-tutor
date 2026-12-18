"""Phonemes actually heard in the learner's audio: wav2vec2 (espeak phoneme CTC) in ONNX.

The model is exported once by scripts/export_phoneme_model.py. Without it the card simply
has no pronunciation section; the rest of the app keeps working.

It takes ~1.3 GB of RAM and only the feedback cards use it, so it is loaded on the first
card and released after a few idle minutes. With it resident while the learner was away,
Linux swapped out part of the tutor model and the next reply took 30 s instead of 5 s.
"""

import contextlib
import ctypes
import gc
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger("english_tutor")
_SPECIAL = {"<pad>", "<s>", "</s>", "<unk>", "|"}


def _return_memory_to_os() -> None:
    """glibc keeps freed memory for reuse; without this the process only shrank from
    3.4 to 2.4 GB after releasing the model."""
    with contextlib.suppress(OSError, AttributeError):
        ctypes.CDLL("libc.so.6").malloc_trim(0)


class PhonemeRecognizer:
    def __init__(self, model_dir: Path, threads: int, idle_unload_s: float = 120.0) -> None:
        self._dir = model_dir
        self._threads = threads
        self._idle_unload_s = idle_unload_s
        self._lock = threading.Lock()
        # One analysis at a time: each run reserves its own buffers (they grow with the audio),
        # so two voice sessions at once would multiply them.
        self._running = threading.Lock()
        self._session: Any = None
        self._vocab: dict[int, str] = {}
        self._last_used = 0.0
        self._timer: threading.Timer | None = None

    @property
    def available(self) -> bool:
        return (self._dir / "model.onnx").is_file() and (self._dir / "vocab.json").is_file()

    @property
    def loaded(self) -> bool:
        return self._session is not None

    def _acquire(self) -> Any:
        """The session, loading it if needed; also marks it as just used."""
        with self._lock:
            self._last_used = time.monotonic()
            if self._session is None:
                import onnxruntime as ort

                options = ort.SessionOptions()
                # Cards are built while the learner may already be speaking: leave Whisper
                # half the cores, and do not busy-wait on the rest.
                options.intra_op_num_threads = max(1, self._threads // 2)
                options.add_session_config_entry("session.intra_op.allow_spinning", "0")
                # The arena never gives memory back: after one 30 s sentence the process kept
                # 0.8 GB more. Without it 5 s of audio take the same, and 30 s ~2.5 s longer.
                options.enable_cpu_mem_arena = False
                # Measured: BASIC loads in 3 s and runs as fast as ALL, which takes 11 s to
                # load. It matters because the model is reloaded after every idle period.
                options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
                path = str(self._dir / "model.onnx")
                self._session = ort.InferenceSession(
                    path, options, providers=["CPUExecutionProvider"]
                )
                vocab = json.loads((self._dir / "vocab.json").read_text(encoding="utf-8"))
                self._vocab = {index: token for token, index in vocab.items()}
                log.info("Phoneme recognizer loaded")
            return self._session

    def prefetch(self) -> None:
        """Load ahead of the first card (blocking). Loading takes the CPU for seconds: done
        while the learner speaks, it slowed their live and final transcripts down."""
        if self.available:
            self._acquire()
            self._schedule_unload()

    def unload_if_idle(self) -> bool:
        with self._lock:
            idle = time.monotonic() - self._last_used >= self._idle_unload_s
            if self._session is None or not idle:
                return False
            self._session = None
        gc.collect()
        _return_memory_to_os()
        log.info("Phoneme recognizer released after %.0f s idle", self._idle_unload_s)
        return True

    def _schedule_unload(self) -> None:
        if self._idle_unload_s <= 0:
            return
        if self._timer:
            self._timer.cancel()
        self._timer = threading.Timer(self._idle_unload_s, self.unload_if_idle)
        self._timer.daemon = True
        self._timer.start()

    def recognize(self, audio: np.ndarray) -> list[str]:
        if audio.size < 1600:
            return []
        session = self._acquire()  # a local reference: an unload cannot pull it away mid-run
        x = audio.astype(np.float32)
        x = (x - x.mean()) / np.sqrt(x.var() + 1e-7)
        with self._running:
            logits = session.run(None, {"input_values": x[None, :]})[0][0]
        self._last_used = time.monotonic()
        self._schedule_unload()
        return self._decode(logits.argmax(-1).tolist())

    def _decode(self, ids: list[int]) -> list[str]:
        out: list[str] = []
        previous = None
        for index in ids:
            token = self._vocab.get(index, "<unk>")
            if index != previous and token not in _SPECIAL:
                out.append(token)
            previous = index
        return out
