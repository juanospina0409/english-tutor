import asyncio

from app.conversation.service import TurnOutcome
from app.llm.router import RoutedCompletion
from app.speech.vad import FRAME, FRAME_MS
from app.voice.capture import pcm16_to_float
from app.voice.session import VoiceSession
from tests.voice_fakes import Outbox, Script, capture, pcm


def make(script: Script, partial_every_s: float = 60.0) -> tuple[VoiceSession, Outbox]:
    out = Outbox()
    session = VoiceSession(out, capture(), script.reply, script.stt, script.tts, partial_every_s)
    return session, out


def test_pcm16_conversion_ignores_a_dangling_byte():
    assert pcm16_to_float(b"\x00\x40\x00\xc0\x01").tolist() == [0.5, -0.5]


async def test_push_to_talk_turn():
    script = Script()
    session, out = make(script)
    await session.on_control({"type": "ptt_start"})
    await session.on_audio(pcm(0.3, 3))
    await session.on_control({"type": "ptt_stop"})
    await session.wait_idle()

    assert out.types() == ["vad", "vad", "final", "reply", "audio_end"]
    assert out.events[2] == {"type": "final", "text": "I like travel", "seq": 1}
    assert out.events[3]["provider"] == "ollama" and out.events[3]["is_local"] is True
    assert script.stt_calls == [3 * FRAME]
    assert [meta for meta, _ in out.audio] == [
        {"index": 0, "text": "Nice! Where are you going?"},
        {"index": 1, "text": "Tell me about it."},
    ]
    assert out.audio[0][1] == b"wav:Nice! Where are you going?"
    assert not session.busy


async def test_ptt_audio_is_ignored_when_not_recording():
    script = Script()
    session, out = make(script)
    await session.on_audio(pcm(0.3, 3))
    await session.on_control({"type": "ptt_stop"})
    assert out.events == [] and script.stt_calls == []


async def test_hands_free_detects_start_and_end():
    script = Script()
    session, out = make(script)
    await session.on_control({"type": "mode", "mode": "handsfree"})
    for value in [0.0, 0.3, 0.3, 0.3, 0.0, 0.0, 0.0]:
        await session.on_audio(pcm(value))
    await session.wait_idle()

    assert out.types() == ["mode", "vad", "vad", "final", "reply", "audio_end"]
    assert [e.get("speaking") for e in out.events[1:3]] == [True, False]
    assert script.stt_calls == [6 * FRAME]  # 2 pre-roll + 1 voiced + 3 silent frames


async def test_microphone_is_ignored_while_the_tutor_answers():
    script = Script()
    session, _ = make(script)
    await session.on_control({"type": "mode", "mode": "handsfree"})
    for value in [0.3, 0.3, 0.0, 0.0, 0.0]:
        await session.on_audio(pcm(value))
    assert session.busy
    await session.on_audio(pcm(0.3, 5))  # tutor's own voice leaking into the mic
    await session.wait_idle()
    assert len(script.replies) == 1


async def test_nothing_recognised_sends_empty_and_no_reply():
    script = Script(heard="")
    session, out = make(script)
    await session.on_control({"type": "ptt_start"})
    await session.on_control({"type": "ptt_stop"})
    await session.wait_idle()
    assert out.types()[-1] == "empty" and script.replies == []


async def test_typed_text_gets_a_spoken_reply():
    script = Script()
    session, out = make(script)
    await session.on_control({"type": "text", "text": "  Hello there  "})
    await session.wait_idle()
    assert out.types() == ["final", "reply", "audio_end"]
    assert script.replies == ["Hello there"] and script.stt_calls == []


async def test_no_llm_available_is_reported_and_session_recovers():
    script = Script()
    script.fail = True
    session, out = make(script)
    await session.on_control({"type": "text", "text": "Hi"})
    await session.wait_idle()
    assert out.events[-1] == {"type": "error", "detail": "Ningún modelo respondió."}
    assert not session.busy


async def test_partial_transcripts_while_speaking():
    script = Script(heard="I like")
    session, out = make(script, partial_every_s=FRAME * 2 / 16000)
    await session.on_control({"type": "ptt_start"})
    await session.on_audio(pcm(0.3, 2))
    await asyncio.sleep(0.05)
    assert {"type": "partial", "text": "I like"} in out.events
    await session.close()


async def test_unknown_message_and_invalid_mode():
    session, out = make(Script())
    await session.on_control({"type": "dance"})
    await session.on_control({"type": "mode", "mode": "telepathy"})
    assert out.events == [{"type": "error", "detail": "unknown message: dance"}]


def make_reviewed(script: Script, **kwargs) -> tuple[VoiceSession, Outbox]:
    out = Outbox()
    session = VoiceSession(
        out, capture(), script.reply, script.stt, script.tts, 60.0, review=script.review, **kwargs
    )
    return session, out


async def test_feedback_card_arrives_after_the_spoken_reply_with_the_turn_number():
    script = Script()
    session, out = make_reviewed(script)
    await session.on_control({"type": "ptt_start"})
    await session.on_audio(pcm(0.3, 3))
    await session.on_control({"type": "ptt_stop"})
    await session.wait_idle()

    assert out.types() == ["vad", "vad", "final", "reply", "audio_end", "feedback"]
    assert out.events[-1] == {
        "type": "feedback",
        "seq": 1,
        "card": {"turn": 101, "text": "I like travel"},
    }
    job = script.reviews[0]
    assert (job.turn_id, job.level, job.text) == (101, "B1", "I like travel")
    assert job.audio is not None and job.audio.size == 3 * FRAME


async def test_typed_turns_are_reviewed_without_audio_and_numbered_in_order():
    script = Script()
    session, out = make_reviewed(script)
    for text in ("First", "Second"):
        await session.on_control({"type": "text", "text": text})
        await session.wait_idle()
    finals = [e["seq"] for e in out.events if e["type"] == "final"]
    cards = [e["seq"] for e in out.events if e["type"] == "feedback"]
    assert finals == cards == [1, 2]
    assert [j.audio for j in script.reviews] == [None, None]


async def test_the_final_transcript_uses_the_final_model():
    script = Script()
    session, out = make_reviewed(script, final_stt=lambda audio: "I would like a glass")
    await session.on_control({"type": "ptt_start"})
    await session.on_audio(pcm(0.3, 2))
    await session.on_control({"type": "ptt_stop"})
    await session.wait_idle()
    assert out.events[2]["text"] == "I would like a glass"
    assert script.stt_calls == []  # the partial model was not used for the final


async def test_no_card_when_the_tutor_could_not_answer():
    script = Script()
    script.fail = True
    session, out = make_reviewed(script)
    await session.on_control({"type": "text", "text": "Hi"})
    await session.wait_idle()
    assert "feedback" not in out.types() and script.reviews == []


async def test_with_a_cloud_tutor_the_card_starts_while_the_tutor_speaks():
    script = Script(
        reply="This is the first sentence. This is the second one. And here is the third."
    )
    order: list[str] = []
    tts = script.tts

    def traced_tts(text: str) -> bytes:
        order.append(f"tts:{text}")
        return tts(text)

    async def review(job, preview=None):
        order.append("review")
        return {"turn": job.turn_id}

    async def cloud_reply(text: str):
        outcome = await script.reply(text)
        reply = RoutedCompletion(text=outcome.reply.text, provider="groq", is_local=False)
        return TurnOutcome(reply=reply, user_turn_id=outcome.user_turn_id, level="B1")

    out = Outbox()
    session = VoiceSession(out, capture(), cloud_reply, script.stt, traced_tts, 60.0, review=review)
    await session.on_control({"type": "text", "text": "Hi"})
    await session.wait_idle()
    assert order.index("review") < order.index("tts:And here is the third.")
    assert order[0] == "tts:This is the first sentence."


async def test_with_a_local_tutor_the_card_waits_for_the_speech():
    script = Script(reply="This is the first sentence. This is the second one.")
    order: list[str] = []

    def traced_tts(text: str) -> bytes:
        order.append("tts")
        return b"wav"

    async def review(job, preview=None):
        order.append("review")
        return {}

    out = Outbox()
    session = VoiceSession(
        out, capture(), script.reply, script.stt, traced_tts, 60.0, review=review
    )
    await session.on_control({"type": "text", "text": "Hi"})
    await session.wait_idle()
    assert order == ["tts", "tts", "review"]


def make_guessing(script: Script, final_stt) -> tuple[VoiceSession, Outbox]:
    out = Outbox()
    session = VoiceSession(
        out,
        capture(),
        script.reply,
        script.stt,
        script.tts,
        FRAME * 2 / 16000,
        final_stt=final_stt,
        guess_after_ms=FRAME_MS * 2,
    )
    return session, out


async def test_hands_free_final_transcript_starts_in_the_pause():
    script, finals = Script(), []
    session, out = make_guessing(script, lambda audio: finals.append(audio.size) or "I go home")
    await session.on_control({"type": "mode", "mode": "handsfree"})
    for value in [0.3, 0.3, 0.3, 0.0, 0.0]:
        await session.on_audio(pcm(value))
    await asyncio.sleep(0.05)
    assert finals == [5 * FRAME]  # started before the turn ended: speech + 2 quiet frames
    await session.on_audio(pcm(0.0))  # the third quiet frame ends the turn
    await session.wait_idle()
    assert finals == [5 * FRAME]  # reused, not transcribed again
    assert {"type": "final", "text": "I go home", "seq": 1} in out.events


async def test_a_guess_is_dropped_when_the_learner_goes_on():
    script, finals = Script(), []
    session, out = make_guessing(script, lambda audio: finals.append(audio.size) or "I go home")
    await session.on_control({"type": "mode", "mode": "handsfree"})
    for value in [0.3, 0.3, 0.0, 0.0, 0.3, 0.0, 0.0, 0.0]:
        await session.on_audio(pcm(value))
    await session.wait_idle()
    # the first pause was transcribed, then the second pause; the second one is used
    assert finals == [4 * FRAME, 7 * FRAME]
    assert [e["type"] for e in out.events].count("final") == 1


async def test_no_live_transcript_during_a_pause():
    script = Script()
    session, out = make_guessing(script, lambda audio: "x")
    await session.on_control({"type": "mode", "mode": "handsfree"})
    for value in [0.3, 0.3]:
        await session.on_audio(pcm(value))
    await asyncio.sleep(0.05)
    calls = len(script.stt_calls)
    for value in [0.0] * 2:
        await session.on_audio(pcm(value))
        await asyncio.sleep(0.05)
    assert len(script.stt_calls) == calls


async def test_interrupt_stops_the_tutor_and_frees_the_microphone():
    import time as _time

    script = Script()

    def slow_tts(text: str) -> bytes:
        _time.sleep(0.2)
        return script.tts(text)

    out = Outbox()
    session = VoiceSession(out, capture(), script.reply, script.stt, slow_tts, 60.0)
    await session.on_control({"type": "ptt_start"})
    await session.on_audio(pcm(0.3, 3))
    await session.on_control({"type": "ptt_stop"})
    while not out.audio:  # the first sentence is playing
        await asyncio.sleep(0.01)
    await session.on_control({"type": "interrupt"})

    assert not session.busy
    assert out.events[-1] == {"type": "audio_end", "interrupted": True}
    assert len(out.audio) == 1  # the second sentence was never sent
    await session.on_control({"type": "ptt_start"})  # the learner can talk right away
    assert out.events[-1] == {"type": "vad", "speaking": True}


async def test_interrupt_without_a_reply_playing_does_nothing():
    session, out = make(Script())
    await session.on_control({"type": "interrupt"})
    assert out.events == [] and not session.busy


def make_opening(text: str | None, fail: bool = False):
    async def opening() -> RoutedCompletion | None:
        if fail:
            from app.llm.router import AllProvidersFailed

            raise AllProvidersFailed([])
        if text is None:
            return None
        return RoutedCompletion(text=text, provider="groq", is_local=False)

    return opening


async def test_the_tutor_opens_the_conversation_and_the_mic_waits():
    script = Script()
    out = Outbox()
    opening = make_opening("Hi Ana! How is the new backend job going?")
    session = VoiceSession(out, capture(), script.reply, script.stt, script.tts, opening=opening)
    session.open()
    assert session.busy
    await session.on_control({"type": "ptt_start"})  # ignored while the tutor opens
    await session.wait_idle()

    assert out.types() == ["opening", "reply", "audio_end"]
    assert out.events[1]["text"] == "Hi Ana! How is the new backend job going?"
    spoken = " ".join(meta["text"] for meta, _ in out.audio)
    assert spoken == "Hi Ana! How is the new backend job going?"
    assert not session.busy and script.replies == []


async def test_a_failed_opening_lets_the_learner_start():
    out = Outbox()
    script = Script()
    session = VoiceSession(
        out, capture(), script.reply, script.stt, script.tts, opening=make_opening(None, fail=True)
    )
    session.open()
    await session.wait_idle()
    assert out.types() == ["opening", "error"]
    assert not session.busy


async def test_no_opening_when_the_conversation_already_started():
    out = Outbox()
    script = Script()
    session = VoiceSession(
        out, capture(), script.reply, script.stt, script.tts, opening=make_opening(None)
    )
    session.open()
    await session.wait_idle()
    assert out.types() == ["opening", "audio_end"] and out.audio == []
    assert not session.busy
