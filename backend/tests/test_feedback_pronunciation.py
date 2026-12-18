"""Pronunciation feedback with real espeak references and synthetic 'heard' phonemes."""

from app.feedback.align import align
from app.feedback.phonetics import normalize, normalize_all, phones_of, respell, words_of
from app.feedback.pronunciation import Misheard, assess, sounds_alike
from app.feedback.tips import TIPS, tip_for


def heard(text: str, swap: dict[str, str] | None = None) -> list[str]:
    """What a perfect speaker says, with some sounds replaced."""
    phones = [p for w in words_of(text) for p in normalize_all(phones_of(w))]
    return [(swap or {}).get(p, p) for p in phones]


def test_respelling_marks_the_stressed_syllable_for_a_spanish_reader():
    assert respell(phones_of("comfortable")) == "KAMF-te-bel"
    assert respell(phones_of("thought")) == "THOOT"
    assert respell(phones_of("development")) == "di-VE-lep-ment"
    assert respell(phones_of("village")) == "VI-lich"


def test_normalize_splits_r_coloured_vowels_and_drops_marks():
    assert normalize("ˈɪɹ") == ["ɪ", "ɹ"]
    assert normalize("ˈiː") == ["i"]
    assert normalize("ᵻ") == ["ɪ"]


def test_alignment_reports_what_was_heard_instead():
    matches = align(["θ", "ɔ", "t"], ["t", "ɔ", "t"])
    assert [(m.expected, m.heard, m.cost) for m in matches] == [
        ("θ", "t", 1.0),
        ("ɔ", "ɔ", 0.0),
        ("t", "t", 0.0),
    ]
    assert align(["k", "æ", "t"], ["k", "æ"])[-1].heard is None


def test_a_perfect_sentence_has_no_pronunciation_tips():
    assert assess("I thought about the weather", heard("I thought about the weather")) == []


def test_th_said_as_t_is_reported_with_its_tip():
    tips = assess("I thought about it", heard("I thought about it", {"θ": "t"}))
    assert [t.word for t in tips] == ["thought"]
    assert (tips[0].sounds[0].expected, tips[0].sounds[0].heard) == ("θ", "t")
    assert tips[0].sounds[0].tip == TIPS["θ"]
    assert tips[0].guide == "THOOT" and tips[0].ipa == "θˈɔːt"


def test_function_words_and_homographs_are_not_scored():
    said = "I live with the team"
    tips = assess(said, heard(said, {"ð": "d", "ɪ": "i", "aɪ": "a"}))
    assert {t.word for t in tips}.isdisjoint({"i", "live", "with", "the"})


def test_a_misheard_word_is_scored_as_the_word_the_learner_meant():
    said = "I think the weird is nice"
    # The learner said "weather" with d for ð, so the recognizer wrote "weird".
    sounds = heard("I think the weather is nice", {"ð": "d"})
    tips = assess(said, sounds, [Misheard("weird", "weather")])
    assert tips[0].word == "weather" and tips[0].heard_as == "weird"
    assert ("ð", "d") in [(s.expected, s.heard) for s in tips[0].sounds]


def test_a_misheard_pair_not_in_the_sentence_is_ignored():
    said = "I like the beach"
    assert assess(said, heard(said), [Misheard("weird", "weather")]) == []


def test_sounds_alike_accepts_near_words_and_rejects_unrelated_ones():
    assert sounds_alike("weird", "weather")
    assert sounds_alike("live", "leave")
    assert not sounds_alike("team", "dog")
    assert not sounds_alike("school", "school")


def test_missing_final_consonant_tip():
    assert "Se perdió" in tip_for("t", None)
    assert tip_for("ʔx", "a") == "Revisa el sonido /ʔx/."


def test_the_phoneme_model_is_released_only_after_the_idle_time(tmp_path):
    import time

    from app.feedback.recognizer import PhonemeRecognizer

    recognizer = PhonemeRecognizer(tmp_path, threads=1, idle_unload_s=60)
    recognizer._session = object()  # noqa: SLF001 - pretend it is loaded
    recognizer._last_used = time.monotonic()  # noqa: SLF001
    assert not recognizer.unload_if_idle() and recognizer.loaded
    recognizer._last_used -= 61  # noqa: SLF001
    assert recognizer.unload_if_idle() and not recognizer.loaded


def test_prefetch_without_a_model_does_nothing(tmp_path):
    from app.feedback.recognizer import PhonemeRecognizer

    recognizer = PhonemeRecognizer(tmp_path, threads=1, idle_unload_s=60)
    recognizer.prefetch()
    assert not recognizer.loaded and recognizer._timer is None  # noqa: SLF001


def test_two_sessions_never_analyse_audio_at_the_same_time(tmp_path):
    import threading
    import time

    import numpy as np

    from app.feedback.recognizer import PhonemeRecognizer

    running, most = 0, 0

    class Session:
        def run(self, _outputs, _inputs):
            nonlocal running, most
            running += 1
            most = max(most, running)
            time.sleep(0.05)
            running -= 1
            return [np.zeros((1, 1, 1))]

    recognizer = PhonemeRecognizer(tmp_path, threads=1, idle_unload_s=0)
    recognizer._session = Session()  # noqa: SLF001 - pretend it is loaded
    audio = np.ones(16000, dtype=np.float32)
    threads = [threading.Thread(target=recognizer.recognize, args=(audio,)) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert most == 1
