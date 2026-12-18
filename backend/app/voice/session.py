"""One spoken conversation over a WebSocket.

Client → server: binary PCM16 frames, and JSON {"type": "mode" | "ptt_start" | "ptt_stop" |
"text" | "interrupt"}. "interrupt" stops the tutor mid-reply (audio_end with interrupted).
Server → client JSON: mode, vad, opening, partial, final, empty, reply, audio_end, error,
feedback. "opening" comes once, when the tutor starts the conversation (open()): its reply
and audio follow as for any turn.
Server → client binary: audio packets = uint32 header length + JSON header + WAV bytes,
one per tutor sentence, so a header can never be separated from its audio.
Each learner turn gets a number ("seq" in final); its feedback card arrives later with
the same seq, built between turns so it never delays the tutor.
"""

import asyncio
import contextlib
import json
import logging
import struct
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from typing import Any, Protocol

import numpy as np

from app.conversation.service import TurnOutcome
from app.feedback.review import ReviewJob
from app.llm.router import AllProvidersFailed, RoutedCompletion
from app.speech.text import split_sentences
from app.speech.vad import SAMPLE_RATE
from app.voice.capture import MODES, Capture
from app.voice.feedback import FeedbackQueue, Review

log = logging.getLogger("english_tutor")

Reply = Callable[[str], Awaitable[TurnOutcome]]
Opening = Callable[[], Awaitable[RoutedCompletion | None]]
Transcribe = Callable[[np.ndarray], str]
MAX_TEXT = 2000
PARTIAL_QUIET_MS = 250  # no new live transcript once the learner pauses this long
SLOW_PARTIAL_S = 1.0


class Outbox(Protocol):
    async def send_json(self, data: Any) -> None: ...
    async def send_bytes(self, data: bytes) -> None: ...


def audio_packet(meta: dict[str, Any], wav: bytes) -> bytes:
    header = json.dumps(meta).encode()
    return struct.pack(">I", len(header)) + header + wav


class VoiceSession:
    def __init__(
        self,
        out: Outbox,
        capture: Capture,
        reply: Reply,
        stt: Transcribe,
        tts: Callable[[str], bytes],
        partial_every_s: float = 1.2,
        *,
        final_stt: Transcribe | None = None,
        review: Review | None = None,
        guess_after_ms: int = 400,
        opening: Opening | None = None,
    ) -> None:
        self._out, self._capture, self._reply = out, capture, reply
        self._stt, self._tts = stt, tts
        self._final_stt = final_stt or stt
        self._feedback = FeedbackQueue(review, out.send_json) if review else None
        self._seq = 0
        self._partial_every = int(partial_every_s * SAMPLE_RATE)
        self._partial_at = 0
        self._stt_lock = asyncio.Lock()
        self._partial: asyncio.Task[None] | None = None
        # Hands-free: the final transcript starts during the pause that may end the turn,
        # keyed by where the voice stopped. If the learner goes on, it is not used.
        self._guess_after_ms = guess_after_ms
        self._guess: tuple[int, asyncio.Task[str]] | None = None
        self._turn: asyncio.Task[None] | None = None
        self._speech: asyncio.Task[None] | None = None
        self._interrupting = False
        self._opening = opening
        self.busy = False

    def open(self) -> None:
        """The tutor starts the conversation; the microphone waits until it has spoken."""
        if self._opening is None or self.busy:
            return
        self.busy = True
        self._turn = asyncio.create_task(self._run_opening(self._opening))

    async def _run_opening(self, opening: Opening) -> None:
        try:
            await self._out.send_json({"type": "opening"})
            result = await opening()
            if result is None:
                await self._out.send_json({"type": "audio_end"})
                return
            await self._out.send_json(_reply_message(result))
            await self._speak_interruptibly(result.text, None)
        except AllProvidersFailed:
            await self._out.send_json(
                {"type": "error", "detail": "El tutor no pudo abrir la conversación: empieza tú."}
            )
        except Exception as exc:  # noqa: BLE001 - the learner can still start talking
            log.exception("voice opening failed")
            await self._out.send_json({"type": "error", "detail": str(exc) or type(exc).__name__})
        finally:
            self._capture.reset()
            self.busy = False

    async def on_control(self, msg: dict[str, Any]) -> None:
        kind = msg.get("type")
        if kind == "mode" and msg.get("mode") in MODES:
            self._capture.set_mode(msg["mode"])
            await self._out.send_json({"type": "mode", "mode": msg["mode"]})
        elif kind == "ptt_start" and not self.busy:
            self._capture.ptt_start()
            await self._out.send_json({"type": "vad", "speaking": True})
        elif kind == "ptt_stop" and self._capture.recording:
            audio = self._capture.ptt_stop()
            await self._out.send_json({"type": "vad", "speaking": False})
            self._start_turn(audio=audio)
        elif kind == "text":
            text = str(msg.get("text", "")).strip()[:MAX_TEXT]
            if text and not self.busy:
                self._start_turn(text=text)
        elif kind == "interrupt":
            await self._interrupt()
        elif kind not in ("mode", "ptt_start", "ptt_stop"):
            await self._out.send_json({"type": "error", "detail": f"unknown message: {kind}"})

    async def on_audio(self, data: bytes) -> None:
        if self.busy:
            return  # the tutor is thinking or speaking: ignore the microphone
        for event in self._capture.feed(data):
            await self._out.send_json({"type": "vad", "speaking": event == "start"})
            if event == "end":
                voiced = self._capture.finished_voiced
                self._start_turn(audio=self._capture.finished(), voiced=voiced)
                return
        self._maybe_guess()
        self._maybe_partial()

    def _maybe_guess(self) -> None:
        if self._capture.pause_ms < self._guess_after_ms:
            return
        voiced = self._capture.voiced_samples
        if self._guess and self._guess[0] == voiced:
            return  # same pause, already being transcribed
        task = asyncio.create_task(self._transcribe_final(self._capture.current_audio()))
        task.add_done_callback(_consume)
        self._guess = (voiced, task)

    def _maybe_partial(self) -> None:
        if not self._capture.speech_active or (self._partial and not self._partial.done()):
            return
        if self._capture.pause_ms >= min(PARTIAL_QUIET_MS, self._guess_after_ms):
            return  # nothing new to show; keep Whisper free for the final transcript
        audio = self._capture.current_audio()
        if len(audio) - self._partial_at >= self._partial_every:
            self._partial_at = len(audio)
            self._partial = asyncio.create_task(self._send_partial(audio))

    async def _send_partial(self, audio: np.ndarray) -> None:
        async with self._stt_lock:
            if self.busy:
                return
            started = time.perf_counter()
            text = await asyncio.to_thread(self._stt, audio)
            took = time.perf_counter() - started
            if took > SLOW_PARTIAL_S:
                log.info(
                    "slow live transcript: %.1f s of audio in %.2f s",
                    audio.size / SAMPLE_RATE,
                    took,
                )
        if text and not self.busy:
            await self._out.send_json({"type": "partial", "text": text})

    def _start_turn(
        self,
        *,
        audio: np.ndarray | None = None,
        text: str | None = None,
        voiced: int | None = None,
    ) -> None:
        self.busy = True
        self._partial_at = 0
        guess, self._guess = self._guess, None
        if self._feedback:
            self._feedback.pause()  # the tutor's reply goes first
        early = guess[1] if guess and voiced is not None and guess[0] == voiced else None
        self._turn = asyncio.create_task(self._run_turn(audio, text, early))

    async def _transcribe_final(self, audio: np.ndarray) -> str:
        waited = time.perf_counter()
        async with self._stt_lock:  # waits for a partial still running
            started = time.perf_counter()
            text = await asyncio.to_thread(self._final_stt, audio)
        log.info(
            "final transcript: %.1f s of audio, waited %.2f s, transcribed in %.2f s",
            audio.size / SAMPLE_RATE,
            started - waited,
            time.perf_counter() - started,
        )
        return text

    async def _final_text(self, audio: np.ndarray, early: asyncio.Task[str] | None) -> str:
        if early is None:
            return await self._transcribe_final(audio)
        ended = time.perf_counter()
        text = await early
        log.info(
            "final transcript started in the pause: ready %.2f s after the end",
            time.perf_counter() - ended,
        )
        return text

    async def _run_turn(
        self, audio: np.ndarray | None, text: str | None, early: asyncio.Task[str] | None = None
    ) -> None:
        try:
            if audio is not None:
                text = await self._final_text(audio, early)
            if not text:
                await self._out.send_json({"type": "empty"})
                return
            self._seq += 1
            seq = self._seq
            await self._out.send_json({"type": "final", "text": text, "seq": seq})
            outcome = await self._reply(text)
            await self._out.send_json(_reply_message(outcome.reply))
            started_early = None
            if self._feedback:
                job = ReviewJob(outcome.user_turn_id, outcome.level, text, audio)
                self._feedback.submit(seq, job)
                if not outcome.reply.is_local:
                    # A cloud tutor leaves the local model free: build the card while the
                    # tutor speaks, from the first sentence on (synthesis keeps the CPU first).
                    started_early = self._feedback.resume
            await self._speak_interruptibly(outcome.reply.text, started_early)
        except AllProvidersFailed:
            await self._out.send_json({"type": "error", "detail": "Ningún modelo respondió."})
        except Exception as exc:  # noqa: BLE001 - report and keep the conversation alive
            log.exception("voice turn failed")
            await self._out.send_json({"type": "error", "detail": str(exc) or type(exc).__name__})
        finally:
            self._capture.reset()
            self.busy = False
            if self._feedback:
                self._feedback.resume()

    async def _speak_interruptibly(
        self, text: str, on_first_audio: Callable[[], None] | None
    ) -> None:
        """Speak the reply; an "interrupt" from the learner stops the remaining sentences."""
        self._speech = asyncio.create_task(self._speak(text, on_first_audio))
        try:
            await self._speech
        except asyncio.CancelledError:
            if not self._interrupting:
                raise  # the session is closing
            await self._out.send_json({"type": "audio_end", "interrupted": True})
        finally:
            self._speech = None

    async def _interrupt(self) -> None:
        """Stop the tutor mid-reply and wait until the turn is over, so the learner's
        ptt_start right after this is not ignored as "busy"."""
        speech = self._speech
        if speech is None or speech.done():
            return
        self._interrupting = True
        try:
            speech.cancel()
            if self._turn:
                await asyncio.wait({self._turn})
        finally:
            self._interrupting = False

    async def _speak(self, text: str, on_first_audio: Callable[[], None] | None = None) -> None:
        for index, sentence in enumerate(split_sentences(text)):
            wav = await asyncio.to_thread(self._tts, sentence)
            await self._out.send_bytes(audio_packet({"index": index, "text": sentence}, wav))
            if index == 0 and on_first_audio:
                on_first_audio()
        await self._out.send_json({"type": "audio_end"})

    async def wait_idle(self) -> None:
        """Wait for the current turn and its feedback card (used by tests)."""
        if self._turn:
            await self._turn
        if self._feedback:
            await self._feedback.idle()

    async def close(self) -> None:
        if self._feedback:
            await self._feedback.close()
        for task in (self._partial, self._guess[1] if self._guess else None, self._turn):
            if task and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task


def _consume(task: asyncio.Task[str]) -> None:
    """An unused guess may fail unseen: read its error so asyncio does not warn."""
    if not task.cancelled():
        task.exception()


def _reply_message(result: RoutedCompletion) -> dict[str, Any]:
    return {
        "type": "reply",
        "text": result.text,
        "provider": result.provider,
        "is_local": result.is_local,
        "fallbacks": [asdict(e) for e in result.fallbacks],
    }
