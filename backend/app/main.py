"""FastAPI entry point: wires settings, database, the LLM fallback router and speech."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.keys import keys_api
from app.api.routes import api
from app.core.auth import TokenAuth, auth
from app.core.config import Settings, get_settings
from app.db.engine import make_engine, make_sessionmaker
from app.llm import keys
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


async def _stored_keys(
    sessionmaker: async_sessionmaker[AsyncSession], settings: Settings
) -> dict[keys.Provider, str]:
    """The keys entered in the app; none if the database cannot be read (the .env keys
    still work, and the app shows the error on its first request)."""
    try:
        async with sessionmaker() as db:
            return await keys.load(db, settings)
    except Exception as exc:  # noqa: BLE001 - starting without them beats not starting
        log.warning("Could not load the API keys saved in the app: %s", exc)
        return {}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(settings.database_url)
        app.state.settings = settings
        app.state.sessionmaker = make_sessionmaker(engine)
        current = keys.effective(settings, await _stored_keys(app.state.sessionmaker, settings))
        app.state.llm_router, local = build_router(current)
        app.state.speech = SpeechEngine(current)
        warm = [asyncio.create_task(_warm_speech(app.state.speech))]
        if local is not None and app.state.llm_router.only_local:
            # With a cloud tutor gemma (3 GB) loads on the first fallback, not up front.
            warm.append(asyncio.create_task(_warm_local(local)))
        try:
            yield
        finally:
            for task in warm:
                task.cancel()
            await engine.dispose()

    app = FastAPI(title="English Tutor", lifespan=lifespan)
    if settings.app_token:
        app.add_middleware(TokenAuth, token=settings.app_token)
    app.include_router(auth)
    app.include_router(api)
    app.include_router(keys_api)
    app.include_router(voice)
    return app


app = create_app()
