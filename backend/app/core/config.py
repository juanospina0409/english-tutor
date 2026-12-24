"""Settings read from the project-level .env (never commit it)."""

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    database_url: str

    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "llama-3.3-70b-versatile"

    gemini_api_key: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    gemini_model: str = "gemini-3.5-flash-lite"  # 2.5-flash is closed to new users

    # LOCAL_LLM=0 drops Ollama from the chain (cloud servers without RAM for it): then at
    # least one of GROQ_API_KEY / GEMINI_API_KEY is required.
    local_llm: bool = True
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "gemma3:4b"

    # APP_TOKEN turns on the login: every /api call then needs it (cookie or Bearer header).
    # Required whenever the app is reachable from outside this machine. Empty = no login.
    app_token: str = ""
    # Encrypts the API keys entered in the app (app.llm.keys). Empty: derived from
    # POSTGRES_PASSWORD. Changing either makes the app ask for the keys again.
    keys_secret: str = ""
    postgres_password: str = ""

    cloud_timeout_s: float = 10.0
    local_timeout_s: float = 180.0
    # With a cloud tutor, how long gemma stays in RAM after a fallback reply.
    ollama_keep_alive_fallback: str = "10m"
    # Character budget for the history sent to the small local model.
    local_history_chars: int = 6000

    # Speech (phase 2). Models live outside the image: ~/english-tutor-models mounted at /models.
    models_dir: str = "/models"
    stt_model: str = "base.en"  # live partial transcripts: fast
    # The final transcript the tutor answers and the card reviews. small.en understood the
    # user's accent in 10/13 phase 0 recordings vs 7/13 for base.en, for ~1 s more per turn.
    stt_final_model: str = "small.en"
    # With GROQ_API_KEY set, the final transcript comes from Groq (the audio is sent there);
    # the local stt_final_model answers whenever Groq fails. Partials always stay local.
    stt_cloud_enabled: bool = True
    stt_cloud_model: str = "whisper-large-v3-turbo"
    stt_cloud_timeout_s: float = 6.0
    stt_threads: int = min(8, os.cpu_count() or 4)  # CPU threads for Whisper and phonemes
    # The phoneme model (pronunciation feedback, ~1.3 GB) is released after this idle time;
    # 0 keeps it loaded: it takes 9-22 s to load (and the CPU with it), 0.8 s to run.
    phoneme_idle_unload_s: float = 0.0
    tts_voice: str = "af_heart"
    vad_threshold: float = 0.5
    vad_silence_ms: int = 1200
    # Hands-free: the final transcript starts after this much pause, before the turn ends.
    stt_guess_after_ms: int = 400
    max_utterance_s: float = 30.0
    partial_every_s: float = 1.2


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
