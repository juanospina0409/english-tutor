"""Build the provider chain from settings. Cloud providers without a key are skipped; the
local Ollama model closes the chain unless LOCAL_LLM=0."""

from app.core.config import Settings
from app.llm.base import LLMProvider
from app.llm.providers import OllamaProvider, OpenAICompatProvider
from app.llm.router import FallbackRouter


def build_providers(settings: Settings) -> tuple[list[LLMProvider], OllamaProvider | None]:
    chain: list[LLMProvider] = []
    if settings.groq_api_key:
        chain.append(
            OpenAICompatProvider(
                "groq",
                settings.groq_base_url,
                settings.groq_api_key,
                settings.groq_model,
                settings.cloud_timeout_s,
            )
        )
    if settings.gemini_api_key:
        chain.append(
            OpenAICompatProvider(
                "gemini",
                settings.gemini_base_url,
                settings.gemini_api_key,
                settings.gemini_model,
                settings.cloud_timeout_s,
            )
        )
    if not settings.local_llm:
        # No key yet (a fresh cloud server): the chain stays empty and every call fails
        # until the owner enters one in the app, which asks for it first (app.llm.keys).
        return chain, None
    # With a cloud tutor the local model is only a fallback: let it leave RAM soon after.
    keep_alive = settings.ollama_keep_alive_fallback if chain else "30m"
    local = OllamaProvider(
        settings.ollama_url, settings.ollama_model, settings.local_timeout_s, keep_alive=keep_alive
    )
    chain.append(local)
    return chain, local


def build_router(settings: Settings) -> tuple[FallbackRouter, OllamaProvider | None]:
    providers, local = build_providers(settings)
    return FallbackRouter(providers), local
