"""The local speech stack the voice sessions share: Whisper, Kokoro, Silero VAD and the
phoneme recognizer used for pronunciation feedback."""

import logging
import time
from pathlib import Path

from app.core.config import Settings
from app.feedback.phonetics import phones_of
from app.feedback.recognizer import PhonemeRecognizer
from app.speech.cloud_stt import CloudTranscriber, FallbackTranscriber
from app.speech.stt import Transcriber
from app.speech.tts import Speaker
from app.speech.vad import EndpointConfig, SileroStream

log = logging.getLogger("english_tutor")


class SpeechEngine:
    def __init__(self, settings: Settings) -> None:
        self.transcriber = Transcriber(settings.stt_model, settings.stt_threads)
        local_final = (
            self.transcriber
            if settings.stt_final_model == settings.stt_model
            else Transcriber(settings.stt_final_model, settings.stt_threads)
        )
        self.final_transcriber: Transcriber | FallbackTranscriber = local_final
        if settings.groq_api_key and settings.stt_cloud_enabled:
            cloud = CloudTranscriber(
                settings.groq_api_key,
                settings.groq_base_url,
                settings.stt_cloud_model,
                settings.stt_cloud_timeout_s,
            )
            self.final_transcriber = FallbackTranscriber(cloud, local_final)
            log.info("Final transcripts: Groq %s, local fallback", settings.stt_cloud_model)
        self.speaker = Speaker(settings.models_dir, settings.tts_voice)
        self.phonemes = PhonemeRecognizer(
            Path(settings.models_dir) / "phonemes",
            settings.stt_threads,
            idle_unload_s=settings.phoneme_idle_unload_s,
        )
        self.endpoint = EndpointConfig(
            threshold=settings.vad_threshold,
            silence_ms=settings.vad_silence_ms,
            max_s=settings.max_utterance_s,
        )
        self.partial_every_s = settings.partial_every_s
        self.guess_after_ms = settings.stt_guess_after_ms
        self.ready = False  # set once warm() has run: the app shows "loading" until then

    def new_vad(self) -> SileroStream:
        return SileroStream()

    def warm(self) -> None:
        """Load the conversation models up front so the first turn does not pay for them
        (blocking). The phoneme model too: loading it later, while the learner speaks,
        took the CPU from Whisper for seconds."""
        start = time.perf_counter()
        self.transcriber.warm()
        self.final_transcriber.warm()
        self.speaker.load()
        self.speaker.synth("Ready.")
        SileroStream()
        phones_of("ready")
        if not self.phonemes.available:
            log.warning("No phoneme model: cards will have no pronunciation section")
        self.phonemes.prefetch()
        log.info("Speech models ready in %.1f s", time.perf_counter() - start)
        self.ready = True
