import io
import wave

import numpy as np

from app.speech.text import clean_for_speech, split_sentences
from app.speech.tts import to_wav


def test_split_into_sentences():
    text = "That sounds great! Where are you going first? I love London."
    assert split_sentences(text) == [
        "That sounds great!",
        "Where are you going first?",
        "I love London.",
    ]


def test_short_pieces_join_the_next_sentence():
    assert split_sentences("Great! Tell me more about your trip.") == [
        "Great! Tell me more about your trip."
    ]


def test_short_tail_joins_the_previous_sentence():
    assert split_sentences("Tell me more about your trip. Okay?") == [
        "Tell me more about your trip. Okay?"
    ]


def test_markup_and_emoji_are_not_spoken():
    assert clean_for_speech("**Great** job! 😊  Keep   going ✨") == "Great job! Keep going"


def test_empty_text_has_no_sentences():
    assert split_sentences("  😊 ") == []


def test_to_wav_is_16_bit_mono():
    data = to_wav(np.array([0.0, 0.5, -2.0], dtype=np.float32), 24000)
    with wave.open(io.BytesIO(data)) as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, 24000)
        frames = np.frombuffer(wav.readframes(3), dtype="<i2")
    assert frames.tolist() == [0, 16383, -32767]  # clipped, not wrapped
