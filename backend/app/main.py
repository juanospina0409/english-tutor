"""FastAPI entry point: wires settings, database, the LLM fallback router and speech."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from fastapi import FastAPI

from app.api.routes import api
from app.core.config import Settings, get_settings
from app.db.engine import make_engine, make_sessionmaker
from app.llm.providers import OllamaProvider
from app.llm.registry import build_router
from app.speech.engine import SpeechEngine
from app.voice.routes import voice

log = logging.getLogger("english_tutor")
if not log.handlers:  # uvicorn only configures its own loggers
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s:     [tutor] %(message)s"))
    log.addHandler(_handler)
    log.setLevel(logging.INFO)


async def _warm_local(local: OllamaProvider) -> None:
    try:
        await local.warm_up()
    except Exception as exc:  # noqa: BLE001 - warm-up is best effort
        log.warning("Ollama warm-up failed: %s", exc)


async def _warm_speech(engine: SpeechEngine) -> None:
    try:
        await asyncio.to_thread(engine.warm)
    except Exception as exc:  # noqa: BLE001 - models load lazily on first use instead
        log.warning("Speech warm-up failed: %s", exc)
        engine.ready = True


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(settings.database_url)
        app.state.settings = settings
        app.state.sessionmaker = make_sessionmaker(engine)
        app.state.llm_router, local = build_router(settings)
        app.state.speech = SpeechEngine(settings)
        warm = [asyncio.create_task(_warm_speech(app.state.speech))]
        if app.state.llm_router.only_local:
            # With a cloud tutor gemma (3 GB) loads on the first fallback, not up front.
            warm.append(asyncio.create_task(_warm_local(local)))
        try:
            yield
        finally:
            for task in warm:
                task.cancel()
            await engine.dispose()

    app = FastAPI(title="English Tutor", lifespan=lifespan)
    app.include_router(api)
    app.include_router(voice)
    return app


app = create_app()
