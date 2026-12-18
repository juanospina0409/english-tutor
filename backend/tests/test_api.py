"""End-to-end through the API against the throwaway english_tutor_test database."""

import uuid

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.conversation import service
from app.conversation.prompts import OPENING
from app.core.config import get_settings
from app.db import repository
from app.db.engine import make_sessionmaker
from app.db.models import Base
from app.llm.router import FallbackRouter
from app.main import create_app
from tests.fakes import Clock, FakeProvider

TEST_DB_NAME = "english_tutor_test"
TEST_DB = get_settings().database_url.rsplit("/", 1)[0] + "/" + TEST_DB_NAME


async def ensure_test_db() -> None:
    """Create the throwaway database on a fresh install (same server, same user)."""
    main = create_async_engine(
        get_settings().database_url, poolclass=NullPool, isolation_level="AUTOCOMMIT"
    )
    async with main.connect() as conn:
        found = await conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": TEST_DB_NAME}
        )
        if not found:
            await conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    await main.dispose()


@pytest.fixture
async def ctx():
    await ensure_test_db()
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    app = create_app(get_settings())
    groq = FakeProvider("groq", "first", ("quota", 60.0))
    local = FakeProvider("ollama", is_local=True)
    app.state.settings = get_settings()
    app.state.sessionmaker = make_sessionmaker(engine)
    app.state.llm_router = FallbackRouter([groq, local], clock=Clock())
    transport = httpx.ASGITransport(app=app)  # lifespan not run: state injected above
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        yield client, groq, local
    await engine.dispose()


async def test_conversation_continues_locally_with_full_history(ctx):
    client, groq, local = ctx
    session = (await client.post("/api/sessions", json={"scenario": "travel"})).json()
    first = (await client.post(f"/api/sessions/{session['id']}/turns", json={"text": "Hi"})).json()
    assert (first["provider"], first["is_local"]) == ("groq", False)

    second = (
        await client.post(
            f"/api/sessions/{session['id']}/turns", json={"text": "Where is the hotel?"}
        )
    ).json()
    assert (second["provider"], second["is_local"]) == ("ollama", True)
    assert second["fallbacks"] == [{"provider": "groq", "kind": "quota", "retry_after": 60.0}]
    sent = [(m.role, m.content) for m in local.calls[0][1:]]
    assert sent == [("user", "Hi"), ("assistant", "groq:first"), ("user", "Where is the hotel?")]


async def test_custom_scenario_requires_topic(ctx):
    client, _, _ = ctx
    response = await client.post("/api/sessions", json={"scenario": "custom"})
    assert response.status_code == 422


async def test_unknown_session_is_404(ctx):
    client, _, _ = ctx
    url = "/api/sessions/00000000-0000-0000-0000-000000000000/turns"
    assert (await client.post(url, json={"text": "Hi"})).status_code == 404


async def test_status_reports_cooldown_after_fallback(ctx):
    client, _, _ = ctx
    session = (await client.post("/api/sessions", json={})).json()
    for said in ("one", "two"):
        await client.post(f"/api/sessions/{session['id']}/turns", json={"text": said})
    status = (await client.get("/api/llm/status")).json()
    assert status[0] == {"name": "groq", "is_local": False, "cooldown_s": 60.0}


async def test_translate_on_demand_uses_the_router(ctx):
    client, groq, _ = ctx
    response = await client.post("/api/translate", json={"text": "Where is the station?"})
    assert response.json() == {"translation": "groq:first", "provider": "groq"}
    system, user = groq.calls[0]
    assert "Spanish" in system.content and user.content == "Where is the station?"


async def test_translate_rejects_empty_text(ctx):
    client, _, _ = ctx
    assert (await client.post("/api/translate", json={"text": ""})).status_code == 422


class _Speaker:
    def __init__(self) -> None:
        self.calls: list[tuple[str, float]] = []

    def synth(self, text: str, speed: float = 1.0) -> bytes:
        self.calls.append((text, speed))
        return b"RIFF-fake-wav"


async def test_speak_returns_the_word_as_wav(ctx):
    client, _, _ = ctx
    speaker = _Speaker()
    client._transport.app.state.speech = type("Engine", (), {"speaker": speaker})()  # noqa: SLF001
    response = await client.post("/api/speak", json={"text": "thought", "speed": 0.7})
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.content == b"RIFF-fake-wav" and speaker.calls == [("thought", 0.7)]
    too_slow = await client.post("/api/speak", json={"text": "thought", "speed": 0.1})
    assert too_slow.status_code == 422


async def test_saved_cards_are_listed_per_session(ctx):
    client, _, _ = ctx
    session = (await client.post("/api/sessions", json={})).json()
    await client.post(f"/api/sessions/{session['id']}/turns", json={"text": "I go home"})
    card = {
        "spoken": False, "reviewed": True, "grammar": [{"wrong": "go", "right": "went", "why": ""}],
        "natural": None, "vocabulary": [], "pronunciation": [],
    }  # fmt: skip
    app = client._transport.app  # noqa: SLF001
    async with app.state.sessionmaker() as db:
        turns = await repository.list_turns(db, uuid.UUID(session["id"]))
        repository.add_feedback(db, turns[0].id, card, "groq")
        await db.commit()
    listed = (await client.get(f"/api/sessions/{session['id']}/feedback")).json()
    # cards saved before pronunciation_checked existed read as checked
    expected = {**card, "pronunciation_checked": True}
    assert listed == [{"turn_id": turns[0].id, "provider": "groq", "card": expected}]


async def _say(client, session_id: str, text: str, card: dict, audio_s: float | None) -> None:
    await client.post(f"/api/sessions/{session_id}/turns", json={"text": text})
    app = client._transport.app  # noqa: SLF001
    async with app.state.sessionmaker() as db:
        turn = (await repository.list_turns(db, uuid.UUID(session_id)))[-2]
        assert turn.role == "user" and turn.content == text
        repository.add_feedback(db, turn.id, card, "ollama", audio_s)
        await db.commit()


GO_CARD = {
    "spoken": True, "reviewed": True, "natural": "I went home yesterday.",
    "grammar": [{"wrong": "Yesterday I go", "right": "Yesterday I went", "why": "Pasado."}],
    "vocabulary": [], "pronunciation": [],
}  # fmt: skip


async def test_ending_a_session_reports_scores_errors_and_glossary(ctx):
    client, _, local = ctx
    # groq answers the first turn, the local model the second one and then the memory
    local._script.extend(["reply", '{"notes": ["Goes to the gym with friends"]}'])  # noqa: SLF001
    session = (await client.post("/api/sessions", json={})).json()
    sid = session["id"]
    await _say(client, sid, "Yesterday I go home after work", GO_CARD, 3.0)
    await _say(client, sid, "Yesterday I go to the gym with my friends", GO_CARD, 4.0)

    response = await client.post(f"/api/sessions/{sid}/end")
    assert response.status_code == 200
    report = response.json()
    assert (report["turns"], report["spoken_turns"], report["missing_cards"]) == (2, 2, 0)
    assert report["scores"]["grammar"] == 33  # 2 mistakes in 15 words: 1 - 5 * 2/15
    assert report["scores"]["fluency"] is not None
    assert [(e["label"], e["count"]) for e in report["top_errors"]] == [("go → went", 2)]
    assert [g["term"] for g in report["glossary"]] == ["Yesterday I went", "I went home yesterday."]
    assert (await client.post(f"/api/sessions/{sid}/end")).json() == report  # idempotent

    app = client._transport.app  # noqa: SLF001
    for task in list(getattr(app.state, "background", [])):
        await task  # the memory update runs after the response
    progress = (await client.get("/api/progress")).json()
    assert [p["id"] for p in progress["sessions"]] == [sid]
    assert progress["recurring"][0]["label"] == "go → went"
    assert progress["notes"] == ["Goes to the gym with friends"]
    glossary = (await client.get("/api/glossary")).json()
    assert {g["term"] for g in glossary} == {"Yesterday I went", "I went home yesterday."}

    # the next session's tutor remembers both
    await client.post("/api/sessions", json={})
    nxt = (await client.post("/api/sessions", json={})).json()
    await client.post(f"/api/sessions/{nxt['id']}/turns", json={"text": "Hi"})
    system = local.calls[-1][0].content
    assert "Goes to the gym with friends" in system
    assert "Yesterday I go → Yesterday I went" in system


async def test_an_empty_session_stays_out_of_the_progress(ctx):
    client, _, _ = ctx
    session = (await client.post("/api/sessions", json={})).json()
    report = (await client.post(f"/api/sessions/{session['id']}/end")).json()
    assert report["turns"] == 0 and report["scores"]["grammar"] is None
    assert (await client.get("/api/progress")).json()["sessions"] == []
    missing = "/api/sessions/00000000-0000-0000-0000-000000000000/end"
    assert (await client.post(missing)).status_code == 404


async def test_a_discarded_session_leaves_no_trace(ctx):
    client, _, _ = ctx
    sid = (await client.post("/api/sessions", json={})).json()["id"]
    await _say(client, sid, "Yesterday I go home after work", GO_CARD, 3.0)
    assert (await client.get("/api/glossary")).json() != []

    assert (await client.delete(f"/api/sessions/{sid}")).status_code == 204
    assert (await client.get(f"/api/sessions/{sid}/feedback")).json() == []
    assert (await client.get("/api/glossary")).json() == []
    assert (await client.get("/api/progress")).json()["recurring"] == []
    assert (await client.delete(f"/api/sessions/{sid}")).status_code == 404
    assert (await client.post(f"/api/sessions/{sid}/end")).status_code == 404


async def test_ready_says_when_the_voice_models_are_loaded(ctx):
    client, _, _ = ctx
    state = client._transport.app.state  # noqa: SLF001
    state.speech = type("Engine", (), {"ready": False})()
    assert (await client.get("/api/ready")).json() == {"speech": False}
    state.speech.ready = True
    assert (await client.get("/api/ready")).json() == {"speech": True}


PROFILE = {
    "name": " Ana ",
    "occupation": "Backend developer at a bank",
    "goal": "Pass job interviews for remote jobs in the US",
    "interests": "Climbing and sci-fi books",
}


async def test_profile_is_empty_until_answered_then_saved(ctx):
    client, _, _ = ctx
    assert (await client.get("/api/profile")).json() is None
    saved = (await client.put("/api/profile", json=PROFILE)).json()
    assert saved["name"] == "Ana" and saved["situations"] == ""
    assert (await client.get("/api/profile")).json() == saved
    changed = {**PROFILE, "goal": "Talk with clients"}
    await client.put("/api/profile", json=changed)
    assert (await client.get("/api/profile")).json()["goal"] == "Talk with clients"


async def test_profile_requires_name_occupation_and_goal(ctx):
    client, _, _ = ctx
    response = await client.put("/api/profile", json={**PROFILE, "goal": "   "})
    assert response.status_code == 422


async def test_the_tutor_opens_with_the_profile_and_the_history_keeps_it(ctx):
    client, groq, local = ctx
    await client.put("/api/profile", json=PROFILE)
    session = (await client.post("/api/sessions", json={"scenario": "casual"})).json()
    sid = uuid.UUID(session["id"])
    state = client._transport.app.state  # noqa: SLF001 - the voice socket calls this
    async with state.sessionmaker() as db:
        opened = await service.open_session(db, state.llm_router, sid, 4000)
        assert opened is not None and opened.text == "groq:first"
        again = await service.open_session(db, state.llm_router, sid, 4000)
        assert again is None  # a reconnection does not greet twice
    system, request = groq.calls[0]
    assert "- Name: Ana" in system.content and "Climbing" in system.content
    assert request.content == OPENING

    await client.post(f"/api/sessions/{session['id']}/turns", json={"text": "Good, thanks"})
    sent = [(m.role, m.content) for m in local.calls[0][1:]]
    assert sent == [("user", OPENING), ("assistant", "groq:first"), ("user", "Good, thanks")]


async def test_the_focus_of_the_day_reaches_the_tutor(ctx):
    client, groq, _ = ctx
    body = {"scenario": "casual", "focus": "  hablar de mi último proyecto  "}
    session = (await client.post("/api/sessions", json=body)).json()
    assert session["focus"] == "hablar de mi último proyecto"
    state = client._transport.app.state  # noqa: SLF001
    async with state.sessionmaker() as db:
        await service.open_session(db, state.llm_router, uuid.UUID(session["id"]), 4000)
    assert "hablar de mi último proyecto" in groq.calls[0][0].content

    blank = (await client.post("/api/sessions", json={"focus": "   "})).json()
    assert blank["focus"] is None
