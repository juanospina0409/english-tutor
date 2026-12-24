"""Optional login for a server reachable from outside this machine (APP_TOKEN in .env).

Without APP_TOKEN nothing changes: the app is local and open. With it, every request needs
either the session cookie that POST /api/login sets (the browser and the PWA) or an
"Authorization: Bearer <APP_TOKEN>" header (scripts, a native app). The middleware is plain
ASGI so it also covers the voice WebSocket, which browsers open without custom headers.
"""

import asyncio
import hashlib
import hmac
from collections.abc import Mapping
from http.cookies import CookieError, SimpleCookie

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from starlette.types import ASGIApp, Receive, Scope, Send

COOKIE = "tutor_auth"
COOKIE_MAX_AGE_S = 365 * 24 * 3600
# Reachable without logging in: what the login screen itself needs.
OPEN_PATHS = frozenset({"/api/auth", "/api/login", "/api/logout"})
FAILED_LOGIN_DELAY_S = 1.0


def cookie_value(token: str) -> str:
    """What the cookie holds: derived from the token, so the token itself never travels back."""
    return hmac.new(token.encode(), b"english-tutor-session", hashlib.sha256).hexdigest()


def _same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def is_authorized(token: str, headers: Mapping[str, str]) -> bool:
    """headers with lowercase names, as ASGI and Starlette give them."""
    bearer = headers.get("authorization", "")
    if bearer[:7].lower() == "bearer " and _same(bearer[7:].strip(), token):
        return True
    cookies = SimpleCookie()
    try:
        cookies.load(headers.get("cookie", ""))
    except CookieError:
        return False
    sent = cookies.get(COOKIE)
    return sent is not None and _same(sent.value, cookie_value(token))


class TokenAuth:
    """Rejects every request but OPEN_PATHS that does not carry the token."""

    def __init__(self, app: ASGIApp, token: str) -> None:
        self.app, self.token = app, token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket") or scope["path"] in OPEN_PATHS:
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]}
        if is_authorized(self.token, headers):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await receive()  # websocket.connect; closing before accept answers 403
            await send({"type": "websocket.close", "code": 1008})
            return
        body = b'{"detail":"Not authenticated"}'
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


auth = APIRouter(prefix="/api")


class LoginIn(BaseModel):
    token: str


def _token(request: Request) -> str:
    return request.app.state.settings.app_token


@auth.get("/auth")
async def auth_status(request: Request) -> dict[str, bool]:
    """required: the server has a login. ok: this request may use the API."""
    token = _token(request)
    return {"required": bool(token), "ok": not token or is_authorized(token, request.headers)}


@auth.post("/login")
async def login(body: LoginIn, request: Request, response: Response) -> dict[str, bool]:
    token = _token(request)
    if not token:
        return {"ok": True}
    if not _same(body.token.strip(), token):
        await asyncio.sleep(FAILED_LOGIN_DELAY_S)  # slows guessing down
        raise HTTPException(status_code=401, detail="Wrong token")
    https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(
        COOKIE,
        cookie_value(token),
        max_age=COOKIE_MAX_AGE_S,
        httponly=True,
        secure=https,
        samesite="lax",
    )
    return {"ok": True}


@auth.post("/logout")
async def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(COOKIE)
    return {"ok": True}
