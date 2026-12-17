"""Translate HTTP results and transport errors into ProviderUnavailable."""

import re
from collections.abc import Awaitable, Callable

import httpx

from app.llm.base import FailureKind, ProviderUnavailable

# Gemini reports quota waits in the body: "retryDelay": "37s"
_RETRY_DELAY = re.compile(r'"retryDelay"\s*:\s*"(\d{1,6})s"')


def retry_after(response: httpx.Response) -> float | None:
    header = response.headers.get("retry-after")
    if header:
        try:
            return float(header)
        except ValueError:
            return None
    match = _RETRY_DELAY.search(response.text[:4000])
    return float(match.group(1)) if match else None


def _kind(status: int) -> FailureKind:
    if status == 429:
        return "quota"
    if status in (401, 403):
        return "auth"
    if status >= 500:
        return "server"
    return "bad_response"


def check(provider: str, response: httpx.Response) -> None:
    if response.status_code < 400:
        return
    raise ProviderUnavailable(
        provider, _kind(response.status_code), retry_after(response), response.text[:200]
    )


async def guarded(provider: str, call: Callable[[], Awaitable[httpx.Response]]) -> httpx.Response:
    try:
        return await call()
    except httpx.TimeoutException as exc:
        raise ProviderUnavailable(provider, "timeout") from exc
    except httpx.TransportError as exc:
        raise ProviderUnavailable(provider, "network", detail=str(exc)[:200]) from exc
