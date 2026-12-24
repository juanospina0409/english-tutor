import pytest

from app.llm.base import Message
from app.llm.router import AllProvidersFailed, FallbackRouter
from tests.fakes import Clock, FakeProvider

MSGS = [Message("system", "tutor"), Message("user", "Hi!")]


def chain(groq: FakeProvider, gemini: FakeProvider, local: FakeProvider, clock: Clock):
    return FallbackRouter([groq, gemini, local], clock=clock)


async def test_uses_first_cloud_provider_when_healthy():
    groq, gemini, local = (
        FakeProvider("groq"),
        FakeProvider("gemini"),
        FakeProvider("ollama", is_local=True),
    )
    result = await chain(groq, gemini, local, Clock()).complete(MSGS)
    assert (result.provider, result.is_local, result.fallbacks) == ("groq", False, [])
    assert not gemini.calls and not local.calls


async def test_quota_exhausted_falls_back_to_next_cloud():
    groq = FakeProvider("groq", ("quota", 30.0))
    gemini, local = FakeProvider("gemini"), FakeProvider("ollama", is_local=True)
    result = await chain(groq, gemini, local, Clock()).complete(MSGS)
    assert result.provider == "gemini"
    assert [(e.provider, e.kind, e.retry_after) for e in result.fallbacks] == [
        ("groq", "quota", 30.0)
    ]


@pytest.mark.parametrize("kind", ["quota", "auth", "server", "network", "timeout", "bad_response"])
async def test_every_cloud_failure_kind_ends_in_local(kind):
    groq, gemini = FakeProvider("groq", (kind, None)), FakeProvider("gemini", (kind, None))
    local = FakeProvider("ollama", is_local=True)
    result = await chain(groq, gemini, local, Clock()).complete(MSGS)
    assert (result.provider, result.is_local) == ("ollama", True)
    assert [e.provider for e in result.fallbacks] == ["groq", "gemini"]


async def test_local_receives_the_same_conversation():
    groq = FakeProvider("groq", ("quota", None))
    local = FakeProvider("ollama", is_local=True)
    await FallbackRouter([groq, local], clock=Clock()).complete(MSGS)
    assert local.calls == [MSGS]


async def test_provider_in_cooldown_is_skipped_then_retried_after_expiry():
    clock = Clock()
    groq = FakeProvider("groq", ("quota", 60.0), "back")
    local = FakeProvider("ollama", is_local=True)
    router = FallbackRouter([groq, local], clock=clock)
    await router.complete(MSGS)
    clock.now += 30
    second = await router.complete(MSGS)
    assert second.provider == "ollama" and len(groq.calls) == 1
    clock.now += 31
    third = await router.complete(MSGS)
    assert third.text == "groq:back"
    assert router.status()[0]["cooldown_s"] == 0


async def test_default_cooldown_when_api_gives_no_retry_after():
    clock = Clock()
    router = FallbackRouter(
        [FakeProvider("groq", ("server", None)), FakeProvider("ollama", is_local=True)], clock=clock
    )
    await router.complete(MSGS)
    assert router.status()[0]["cooldown_s"] == 30


async def test_local_is_never_put_on_cooldown():
    clock = Clock()
    local = FakeProvider("ollama", ("network", None), "recovered", is_local=True)
    router = FallbackRouter([local], clock=clock)
    with pytest.raises(AllProvidersFailed):
        await router.complete(MSGS)
    assert (await router.complete(MSGS)).text == "ollama:recovered"


async def test_all_failed_reports_every_attempt():
    router = FallbackRouter(
        [
            FakeProvider("groq", ("auth", None)),
            FakeProvider("ollama", ("timeout", None), is_local=True),
        ],
        clock=Clock(),
    )
    with pytest.raises(AllProvidersFailed) as err:
        await router.complete(MSGS)
    assert [(e.provider, e.kind) for e in err.value.events] == [
        ("groq", "auth"),
        ("ollama", "timeout"),
    ]


async def test_prepare_is_applied_per_provider():
    groq = FakeProvider("groq", ("quota", None))
    local = FakeProvider("ollama", is_local=True)
    router = FallbackRouter([groq, local], clock=Clock())
    await router.complete(MSGS, prepare=lambda p, m: m[-1:] if p.is_local else m)
    assert groq.calls == [MSGS] and local.calls == [MSGS[-1:]]


def test_the_local_model_stays_in_ram_only_when_it_is_the_tutor():
    from app.core.config import Settings
    from app.llm.registry import build_router

    base = {"database_url": "postgresql+asyncpg://x", "groq_api_key": "", "gemini_api_key": ""}
    router, local = build_router(Settings(**base))
    assert router.only_local and local.keep_alive == "30m"
    router, local = build_router(Settings(**{**base, "gemini_api_key": "k"}))
    assert not router.only_local and local.keep_alive == "10m"


async def test_without_the_local_model_only_cloud_providers_answer():
    from app.core.config import Settings
    from app.llm.registry import build_router
    from app.llm.router import AllProvidersFailed

    base = {"database_url": "postgresql+asyncpg://x", "groq_api_key": "", "local_llm": False}
    router, local = build_router(Settings(**{**base, "gemini_api_key": "k"}))
    assert local is None and [p["name"] for p in router.status()] == ["gemini"]
    # No key yet (fresh cloud server): no tutor until one is entered in the app.
    router, local = build_router(Settings(**{**base, "gemini_api_key": ""}))
    assert local is None and router.status() == []
    with pytest.raises(AllProvidersFailed):
        await router.complete(MSGS)


def sleeper(clock: Clock, slept: list[float]):
    async def sleep(seconds: float) -> None:
        slept.append(seconds)
        clock.now += seconds

    return sleep


async def test_a_short_rate_limit_is_waited_out_instead_of_going_local():
    clock, slept = Clock(), []
    gemini, local = FakeProvider("gemini", ("quota", 3.0)), FakeProvider("ollama", is_local=True)
    router = FallbackRouter([gemini, local], clock=clock, sleep=sleeper(clock, slept))
    result = await router.complete(MSGS)
    assert (result.provider, slept, len(gemini.calls), local.calls) == ("gemini", [3.0], 2, [])
    assert router.status()[0]["cooldown_s"] == 0.0


async def test_the_short_wait_is_tried_only_once_then_local():
    clock, slept = Clock(), []
    gemini = FakeProvider("gemini", ("quota", 3.0), ("quota", 3.0))
    local = FakeProvider("ollama", is_local=True)
    router = FallbackRouter([gemini, local], clock=clock, sleep=sleeper(clock, slept))
    result = await router.complete(MSGS)
    assert (result.provider, slept, len(gemini.calls)) == ("ollama", [3.0], 2)


async def test_a_long_rate_limit_goes_local_without_waiting():
    clock, slept = Clock(), []
    gemini, local = FakeProvider("gemini", ("quota", 40.0)), FakeProvider("ollama", is_local=True)
    router = FallbackRouter([gemini, local], clock=clock, sleep=sleeper(clock, slept))
    assert (await router.complete(MSGS)).provider == "ollama" and slept == []


async def test_a_cooldown_about_to_end_is_waited_for_by_the_next_call():
    clock, slept = Clock(), []
    gemini = FakeProvider("gemini", ("quota", 3.0), ("quota", 3.0))
    local = FakeProvider("ollama", is_local=True)
    router = FallbackRouter([gemini, local], clock=clock, sleep=sleeper(clock, slept))
    assert (await router.complete(MSGS)).provider == "ollama"  # gemini benched for 3 s
    result = await router.complete(MSGS)
    assert result.provider == "gemini" and slept == [3.0, 3.0]  # no jump to local
