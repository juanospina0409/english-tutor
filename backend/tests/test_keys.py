"""API keys entered in the app: validated, encrypted, never returned, applied at once."""

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.engine import make_sessionmaker
from app.db.models import ApiKey, Base
from app.llm import keys
from app.llm.registry import build_router
from app.main import _stored_keys, create_app
from app.speech.cloud_stt import FallbackTranscriber
from app.speech.engine import SpeechEngine
from tests.test_api import TEST_DB, ensure_test_db

GEMINI = "AIza-test-gemini-key-5678"
GROQ = "gsk_test_groq_key_abcd"
# Deterministic, whatever the developer's .env holds. No real provider is ever called.
BASE = {
    "app_token": "",
    "gemini_api_key": "",
    "groq_api_key": "",
    "local_llm": True,
    "keys_secret": "",
    "postgres_password": "test-password",
}


async def fake_validator(provider: keys.Provider, key: str, settings) -> None:
    if key.startswith("bad"):
        raise keys.InvalidKey(provider)
    if key.startswith("down"):
        raise keys.Unverified("ConnectError")


@pytest.fixture
async def make_ctx():
    await ensure_test_db()
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    clients: list[httpx.AsyncClient] = []

    async def make(**overrides):
        settings = get_settings().model_copy(update={**BASE, **overrides})
        app = create_app(settings)
        app.state.settings = settings  # lifespan not run: state injected
        app.state.sessionmaker = make_sessionmaker(engine)
        app.state.llm_router, _ = build_router(settings)
        app.state.speech = SpeechEngine(settings)  # models load lazily: nothing loads here
        app.state.key_validator = fake_validator
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
        clients.append(client)
        return client, app

    yield make
    for client in clients:
        await client.aclose()
    await engine.dispose()


async def stored_rows(app) -> list[ApiKey]:
    async with app.state.sessionmaker() as db:
        return list(await db.scalars(select(ApiKey)))


async def provider_names(client) -> list[str]:
    return [p["name"] for p in (await client.get("/api/llm/status")).json()]


async def test_a_saved_key_is_encrypted_never_returned_and_used_at_once(make_ctx):
    client, app = await make_ctx()
    assert await provider_names(client) == ["ollama"]

    response = await client.put("/api/keys/gemini", json={"key": f"  {GEMINI}\n"})
    assert response.status_code == 200
    assert response.json()["providers"]["gemini"] == {"source": "app", "hint": "…5678"}
    assert GEMINI not in response.text
    assert GEMINI not in (await client.get("/api/keys")).text

    [row] = await stored_rows(app)
    assert row.ciphertext != GEMINI and GEMINI not in row.ciphertext
    assert keys.decrypt(app.state.settings, row.ciphertext) == GEMINI
    assert await provider_names(client) == ["gemini", "ollama"]


async def test_a_refused_key_is_not_stored(make_ctx):
    client, app = await make_ctx()
    assert (await client.put("/api/keys/groq", json={"key": "bad-key-123"})).status_code == 400
    response = await client.put("/api/keys/groq", json={"key": "down-key-123"})
    assert response.status_code == 502 and "ConnectError" in response.json()["detail"]
    assert await stored_rows(app) == []
    assert (await client.put("/api/keys/openai", json={"key": GROQ})).status_code == 422


async def test_an_app_key_overrides_env_and_deleting_it_falls_back(make_ctx):
    client, app = await make_ctx(gemini_api_key="env-gemini-key-0000")
    state = (await client.get("/api/keys")).json()["providers"]
    assert state["gemini"] == {"source": "env", "hint": "…0000"}
    assert state["groq"] == {"source": None, "hint": None}

    await client.put("/api/keys/gemini", json={"key": GEMINI})
    async with app.state.sessionmaker() as db:
        stored = await keys.load(db, app.state.settings)
    assert keys.effective(app.state.settings, stored).gemini_api_key == GEMINI

    response = await client.delete("/api/keys/gemini")
    assert response.json()["providers"]["gemini"]["source"] == "env"
    assert await stored_rows(app) == []


async def test_a_groq_key_also_turns_on_cloud_transcription(make_ctx):
    client, app = await make_ctx()
    assert not isinstance(app.state.speech.final_transcriber, FallbackTranscriber)
    await client.put("/api/keys/groq", json={"key": GROQ})
    assert isinstance(app.state.speech.final_transcriber, FallbackTranscriber)
    await client.delete("/api/keys/groq")
    assert not isinstance(app.state.speech.final_transcriber, FallbackTranscriber)


async def test_a_cloud_server_without_keys_requires_one(make_ctx):
    client, _ = await make_ctx(local_llm=False)
    assert (await client.get("/api/keys")).json()["required"] is True
    assert await provider_names(client) == []

    response = await client.put("/api/keys/groq", json={"key": GROQ})
    assert response.json()["required"] is False
    assert await provider_names(client) == ["groq"]


async def test_keys_saved_in_the_app_are_loaded_at_startup(make_ctx):
    client, app = await make_ctx()
    await client.put("/api/keys/groq", json={"key": GROQ})
    assert await _stored_keys(app.state.sessionmaker, app.state.settings) == {"groq": GROQ}


async def test_a_changed_secret_makes_the_stored_keys_unreadable(make_ctx):
    client, app = await make_ctx()
    await client.put("/api/keys/groq", json={"key": GROQ})
    other = app.state.settings.model_copy(update={"postgres_password": "another-password"})
    assert await _stored_keys(app.state.sessionmaker, other) == {}
    with_secret = app.state.settings.model_copy(update={"keys_secret": "explicit-secret"})
    assert await _stored_keys(app.state.sessionmaker, with_secret) == {}


def test_short_keys_get_no_hint():
    assert keys.hint("12345678") == "…"
    assert keys.hint("abcdefghijkl") == "…ijkl"


@pytest.mark.parametrize(
    ("answer", "outcome"),
    [
        (200, None),
        (429, None),  # rate-limited, but the key is known
        (400, keys.InvalidKey),  # Gemini's answer to an unknown key
        (401, keys.InvalidKey),
        (403, keys.InvalidKey),
        (503, keys.Unverified),
        ("network", keys.Unverified),
    ],
)
async def test_validation_reads_the_provider_answer(answer, outcome):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if answer == "network":
            raise httpx.ConnectError("down", request=request)
        return httpx.Response(answer, json={})

    settings = get_settings().model_copy(update=BASE)
    check = keys.validate("groq", GROQ, settings, transport=httpx.MockTransport(handler))
    if outcome is None:
        await check
    else:
        with pytest.raises(outcome):
            await check
    assert seen[0].url.path.endswith("/models")
    assert seen[0].headers["authorization"] == f"Bearer {GROQ}"
