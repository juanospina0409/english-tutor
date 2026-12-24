"""/api/keys: the Gemini and Groq keys entered in the app (app.llm.keys). Behind the login
like every other route; a key goes in, but never comes back out."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.engine import get_db
from app.llm import keys
from app.llm.keys import Provider

keys_api = APIRouter(prefix="/api/keys")
Db = Annotated[AsyncSession, Depends(get_db)]


class KeyIn(BaseModel):
    key: str = Field(min_length=8, max_length=300)

    @field_validator("key", mode="before")
    @classmethod
    def strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class KeyStateOut(BaseModel):
    source: Literal["app", "env"] | None
    hint: str | None


class KeysOut(BaseModel):
    providers: dict[Provider, KeyStateOut]
    required: bool


def _settings(request: Request) -> Settings:
    return request.app.state.settings


@keys_api.get("", response_model=KeysOut)
async def get_keys(request: Request, db: Db) -> dict[str, object]:
    settings = _settings(request)
    return keys.status(settings, await keys.load(db, settings))


@keys_api.put("/{provider}", response_model=KeysOut)
async def save_key(provider: Provider, body: KeyIn, request: Request, db: Db) -> dict[str, object]:
    settings = _settings(request)
    validate: keys.Validator = getattr(request.app.state, "key_validator", keys.validate)
    try:
        await validate(provider, body.key, settings)
    except keys.InvalidKey:
        raise HTTPException(status_code=400, detail="Invalid key") from None
    except keys.Unverified as exc:
        raise HTTPException(status_code=502, detail=f"Could not check the key: {exc}") from None
    await keys.save(db, settings, provider, body.key)
    await db.commit()
    return await _apply(request, db, settings)


@keys_api.delete("/{provider}", response_model=KeysOut)
async def delete_key(provider: Provider, request: Request, db: Db) -> dict[str, object]:
    settings = _settings(request)
    await keys.delete(db, provider)
    await db.commit()
    return await _apply(request, db, settings)


async def _apply(request: Request, db: AsyncSession, settings: Settings) -> dict[str, object]:
    stored = await keys.load(db, settings)
    keys.apply(request.app, settings, stored)
    return keys.status(settings, stored)
