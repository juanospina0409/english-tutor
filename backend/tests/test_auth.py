"""The optional APP_TOKEN login: open without it, closed (HTTP and WebSocket) with it."""

import httpx
import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.auth import COOKIE, cookie_value
from app.core.config import Settings
from app.llm.router import FallbackRouter
from app.main import create_app
from tests.fakes import Clock, FakeProvider

TOKEN = "s3cret-token"


def make_app(token: str):
    settings = Settings(database_url="postgresql+asyncpg://x", app_token=token)
    app = create_app(settings)
    app.state.settings = settings  # lifespan not run: no database needed for these routes
    app.state.llm_router = FallbackRouter([FakeProvider("gemini")], clock=Clock())
    return app


def client_for(app, **kwargs) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", **kwargs)


async def test_without_a_token_the_app_stays_open():
    async with client_for(make_app("")) as client:
        assert (await client.get("/api/auth")).json() == {"required": False, "ok": True}
        assert (await client.get("/api/llm/status")).status_code == 200


async def test_with_a_token_the_api_needs_the_login():
    async with client_for(make_app(TOKEN)) as client:
        assert (await client.get("/api/auth")).json() == {"required": True, "ok": False}
        assert (await client.get("/api/llm/status")).status_code == 401
        assert (await client.get("/docs")).status_code == 401


async def test_a_wrong_token_is_refused(monkeypatch):
    monkeypatch.setattr("app.core.auth.FAILED_LOGIN_DELAY_S", 0)
    async with client_for(make_app(TOKEN)) as client:
        response = await client.post("/api/login", json={"token": "guess"})
        assert response.status_code == 401 and COOKIE not in response.cookies


async def test_logging_in_sets_a_cookie_that_opens_the_api():
    async with client_for(make_app(TOKEN)) as client:
        response = await client.post("/api/login", json={"token": f" {TOKEN}\n"})
        assert response.status_code == 200
        assert response.cookies[COOKIE] == cookie_value(TOKEN) != TOKEN
        assert (await client.get("/api/auth")).json() == {"required": True, "ok": True}
        assert (await client.get("/api/llm/status")).status_code == 200

        await client.post("/api/logout")
        assert (await client.get("/api/llm/status")).status_code == 401


async def test_the_cookie_is_secure_behind_an_https_proxy():
    async with client_for(make_app(TOKEN)) as client:
        response = await client.post(
            "/api/login", json={"token": TOKEN}, headers={"X-Forwarded-Proto": "https"}
        )
        assert "secure" in response.headers["set-cookie"].lower()


async def test_a_bearer_header_also_opens_the_api():
    headers = {"Authorization": f"Bearer {TOKEN}"}
    async with client_for(make_app(TOKEN), headers=headers) as client:
        assert (await client.get("/api/llm/status")).status_code == 200


def test_the_voice_websocket_is_closed_without_the_login():
    client = TestClient(make_app(TOKEN))  # no "with": that would run the real lifespan
    url = "/api/voice/00000000-0000-0000-0000-000000000000"
    with pytest.raises(WebSocketDisconnect) as closed, client.websocket_connect(url):
        pass
    assert closed.value.code == 1008
