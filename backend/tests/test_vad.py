import numpy as np
import pytest

from app.speech.vad import FRAME, FRAME_MS, EndpointConfig, Endpointer, SileroStream


def frame(value: float = 0.0) -> np.ndarray:
    return np.full(FRAME, value, dtype=np.float32)


def run(endpointer: Endpointer, probs: list[float]) -> list[tuple[int, str]]:
    events = []
    for i, p in enumerate(probs):
        event = endpointer.feed(frame(i), p)
        if event:
            events.append((i, event))
    return events


CFG = EndpointConfig(threshold=0.5, silence_ms=FRAME_MS * 5, start_frames=3, preroll_frames=4)


def test_start_needs_several_voiced_frames():
    assert run(Endpointer(CFG), [0.9, 0.9, 0.1, 0.9, 0.9]) == []
    assert run(Endpointer(CFG), [0.1, 0.9, 0.9, 0.9]) == [(3, "start")]


def test_end_after_enough_silence():
    probs = [0.9] * 3 + [0.9] * 4 + [0.1] * 5
    assert run(Endpointer(CFG), probs) == [(2, "start"), (11, "end")]


def test_short_pause_does_not_end_the_utterance():
    probs = [0.9] * 3 + [0.1] * 4 + [0.9] + [0.1] * 4
    assert run(Endpointer(CFG), probs) == [(2, "start")]


def test_hysteresis_keeps_borderline_frames_as_speech():
    probs = [0.9] * 3 + [0.4] * 10  # 0.4 is above threshold - 0.15
    assert run(Endpointer(CFG), probs) == [(2, "start")]


def test_audio_includes_preroll_so_the_first_word_is_kept():
    endpointer = Endpointer(CFG)
    run(endpointer, [0.0, 0.1, 0.9, 0.9, 0.9, 0.9])
    starts = endpointer.audio()[::FRAME].tolist()
    assert starts == [1.0, 2.0, 3.0, 4.0, 5.0]  # 4 pre-roll frames + 1 after the start
    assert endpointer.take().size == 5 * FRAME
    assert endpointer.audio().size == 0


def test_max_length_forces_the_end():
    cfg = EndpointConfig(start_frames=1, preroll_frames=1, max_s=FRAME_MS * 4 / 1000)
    # A voice that keeps going after the cut opens a new utterance.
    assert run(Endpointer(cfg), [0.9] * 6) == [(0, "start"), (3, "end"), (4, "start")]


def test_silero_model_scores_silence_low_and_keeps_state():
    vad = SileroStream()
    silence = [vad.prob(frame()) for _ in range(10)]
    assert max(silence) < 0.2
    vad.reset()
    assert vad.prob(frame()) == pytest.approx(silence[0], abs=1e-4)
