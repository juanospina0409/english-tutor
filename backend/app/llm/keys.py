"""Gemini and Groq keys the owner enters in the app, stored encrypted in the database.

A key saved here overrides the same key in .env; deleting it falls back to .env. The API
never returns a key, only where it comes from and its last 4 characters. Saving or deleting
one rebuilds the provider chain and the cloud transcriber, so it applies without a restart.

Encryption: Fernet with a key derived from KEYS_SECRET, or from POSTGRES_PASSWORD when that
is empty. A database dump or a file in backups/ alone does not reveal the keys. If the
secret changes, the stored keys cannot be read: they are ignored and the app asks again.
"""

import base64
import logging
from collections.abc import Awaitable, Callable
from typing import Literal, TypedDict

import httpx
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi import FastAPI
from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import ApiKey
from app.llm.registry import build_router

log = logging.getLogger("english_tutor")

Provider = Literal["gemini", "groq"]
PROVIDERS: tuple[Provider, ...] = ("gemini", "groq")
Source = Literal["app", "env"]
Validator = Callable[[Provider, str, Settings], Awaitable[None]]


class InvalidKey(Exception):
    """The provider refused the key."""


class Unverified(Exception):
    """The provider could not be reached to check the key."""


class KeyState(TypedDict):
    source: Source | None
    hint: str | None


def _fernet(settings: Settings) -> Fernet:
    secret = settings.keys_secret or settings.postgres_password
    if not secret:
        raise RuntimeError("Set POSTGRES_PASSWORD or KEYS_SECRET to store API keys")
    raw = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=b"english-tutor", info=b"api-keys"
    ).derive(secret.encode())
    return Fernet(base64.urlsafe_b64encode(raw))


def encrypt(settings: Settings, key: str) -> str:
    return _fernet(settings).encrypt(key.encode()).decode()


def decrypt(settings: Settings, token: str) -> str | None:
    try:
        return _fernet(settings).decrypt(token.encode()).decode()
    except InvalidToken:
        return None


def _field(provider: Provider) -> str:
    return f"{provider}_api_key"


def hint(key: str) -> str:
    """The last 4 characters, enough to recognise a key without revealing it."""
    return f"…{key[-4:]}" if len(key) >= 12 else "…"


async def load(db: AsyncSession, settings: Settings) -> dict[Provider, str]:
    keys: dict[Provider, str] = {}
    for row in await db.scalars(select(ApiKey)):
        key = decrypt(settings, row.ciphertext)
        if key is None:
            log.warning("The stored %s key cannot be decrypted (secret changed)", row.provider)
        elif row.provider in PROVIDERS:
            keys[row.provider] = key  # type: ignore[index]
    return keys


async def save(db: AsyncSession, settings: Settings, provider: Provider, key: str) -> None:
    row = await db.get(ApiKey, provider)
    if row is None:
        db.add(ApiKey(provider=provider, ciphertext=encrypt(settings, key)))
    else:
        row.ciphertext = encrypt(settings, key)


async def delete(db: AsyncSession, provider: Provider) -> None:
    await db.execute(sql_delete(ApiKey).where(ApiKey.provider == provider))


def effective(settings: Settings, stored: dict[Provider, str]) -> Settings:
    """The settings the providers are built from: app keys over .env keys."""
    return settings.model_copy(update={_field(p): key for p, key in stored.items()})


def status(settings: Settings, stored: dict[Provider, str]) -> dict[str, object]:
    """required: no local model and no key at all, so the app must ask before anything."""
    providers: dict[Provider, KeyState] = {}
    for p in PROVIDERS:
        env_key: str = getattr(settings, _field(p))
        if p in stored:
            providers[p] = {"source": "app", "hint": hint(stored[p])}
        elif env_key:
            providers[p] = {"source": "env", "hint": hint(env_key)}
        else:
            providers[p] = {"source": None, "hint": None}
    none = all(state["source"] is None for state in providers.values())
    return {"providers": providers, "required": not settings.local_llm and none}


async def validate(
    provider: Provider,
    key: str,
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    """Lists the provider's models with the key: the cheapest call that needs a valid one."""
    base = settings.gemini_base_url if provider == "gemini" else settings.groq_base_url
    try:
        async with httpx.AsyncClient(
            timeout=settings.cloud_timeout_s, transport=transport
        ) as client:
            response = await client.get(
                f"{base.rstrip('/')}/models", headers={"Authorization": f"Bearer {key}"}
            )
    except httpx.HTTPError as exc:
        raise Unverified(type(exc).__name__) from None
    if response.status_code in (400, 401, 403):  # Gemini answers 400 to an unknown key
        raise InvalidKey(provider)
    if not response.is_success and response.status_code != 429:  # 429: valid, rate-limited
        raise Unverified(f"HTTP {response.status_code}")


def apply(app: FastAPI, settings: Settings, stored: dict[Provider, str]) -> None:
    """Rebuild what uses the keys. Requests read app.state.llm_router each time; a voice
    session picks the new chain up when it next connects."""
    current = effective(settings, stored)
    app.state.llm_router, _ = build_router(current)
    speech = getattr(app.state, "speech", None)
    if speech is not None:
        speech.set_cloud_key(current.groq_api_key or None, current)
