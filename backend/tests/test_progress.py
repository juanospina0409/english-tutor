"""Scores, recurring errors, glossary and memory, from feedback cards (no database)."""

import json
from datetime import UTC, datetime, timedelta

from app.feedback.card import FeedbackCard, GrammarFix, PronunciationTip, Sound, VocabTip
from app.llm.router import FallbackRouter
from app.progress import memory, stats
from app.progress.stats import TurnRecord
from tests.fakes import Clock, FakeProvider

T0 = datetime(2026, 12, 1, tzinfo=UTC)


def card(
    *,
    spoken: bool = True,
    reviewed: bool = True,
    grammar: list[GrammarFix] | None = None,
    pronunciation: list[PronunciationTip] | None = None,
    vocabulary: list[VocabTip] | None = None,
    natural: str | None = None,
    checked: bool = True,
) -> FeedbackCard:
    return FeedbackCard(
        spoken=spoken,
        reviewed=reviewed,
        pronunciation_checked=checked,
        grammar=grammar or [],
        pronunciation=pronunciation or [],
        vocabulary=vocabulary or [],
        natural=natural,
    )


GO = GrammarFix(wrong="Yesterday I go", right="Yesterday I went", why="Pasado.")
THOUGHT = PronunciationTip(
    word="thought",
    ipa="θˈɔːt",
    guide="THOOT",
    sounds=[Sound(expected="θ", heard="t", tip="Lengua entre los dientes.")],
)


def turn(text: str, c: FeedbackCard | None, audio_s: float | None = None, **kw) -> TurnRecord:
    return TurnRecord(text=text, card=c, audio_s=audio_s, **kw)


# --- scores ---


def test_grammar_score_counts_fixes_per_word_on_reviewed_cards_only():
    turns = [
        turn("Yesterday I go to the park with my friends", card(grammar=[GO])),  # 9 words
        turn("It was really nice and sunny all day", card()),  # 8 words
        turn("ignored because nobody reviewed it at all", card(reviewed=False, grammar=[GO])),
    ]
    # 1 fix in 17 words: 1 - 5/17 = 0.706
    assert stats.grammar_score(turns) == 71
    assert stats.grammar_score([turn("Hi", card(reviewed=False))]) is None


def test_pronunciation_needs_checked_spoken_turns():
    spoken = turn("I thought the weather was lovely today", card(pronunciation=[THOUGHT]))
    # content words: thought weather lovely today = 4; 1 flagged: 3 of 4 fine
    assert stats.pronunciation_score([spoken]) == 75
    typed = turn("I thought the weather was lovely", card(spoken=False))
    unchecked = turn("I thought the weather was lovely", card(checked=False))
    assert stats.pronunciation_score([typed, unchecked]) is None


def test_fluency_combines_speaking_rate_and_turn_length():
    # 12 words in 6 s = 120 wpm (capped at 110) and 12 words per turn: perfect
    fast = turn("one two three four five six seven eight nine ten eleven twelve", card(), 6.0)
    assert stats.fluency_score([fast]) == 100
    # 6 words in 6 s = 60 wpm -> 0.545 rate; 6/12 length -> 0.6*0.545 + 0.4*0.5
    slow = turn("one two three four five six", card(), 6.0)
    assert stats.fluency_score([slow]) == 53
    assert stats.fluency_score([turn("typed only", card(spoken=False))]) is None


def test_vocabulary_rewards_variety_and_needs_enough_words():
    varied = turn(
        "Yesterday afternoon we visited beautiful museums, tasted delicious food, "
        "watched interesting performances and bought colourful souvenirs downtown",
        card(),
    )
    repetitive = turn("good good food good place good food good day good good", card())
    assert stats.vocabulary_score([varied]) > stats.vocabulary_score([repetitive])  # type: ignore[operator]
    assert stats.vocabulary_score([turn("short one", card())]) is None


def test_mattr_is_stable_for_long_texts():
    words = ["a", "b", "c", "d"] * 20
    assert stats.mattr(words, window=4) == 1.0
    assert stats.mattr(["x"] * 30, window=10) == 0.1


# --- errors ---


def test_grammar_keys_drop_the_context_words():
    assert stats.grammar_key("Yesterday I go", "Yesterday I went") == ("go>went", "go → went")
    assert stats.grammar_key("explain me", "explain to me") == (">to", "falta «to»")
    assert stats.grammar_key("I am agree", "I agree") == ("am>", "sobra «am»")


def test_top_errors_groups_the_same_mistake_in_different_sentences():
    other_go = GrammarFix(wrong="Last week I go", right="Last week I went", why="")
    turns = [
        turn("Yesterday I go and I thought so", card(grammar=[GO], pronunciation=[THOUGHT])),
        turn("Last week I go there", card(grammar=[other_go])),
        turn("I thought it", card(pronunciation=[THOUGHT])),
    ]
    top = stats.top_errors(turns)
    assert [(e.kind, e.label, e.count) for e in top] == [
        ("grammar", "go → went", 2),
        ("sound", "/θ/ → /t/", 2),
    ]


def test_recurring_errors_need_two_occurrences_and_track_sessions():
    turns = [
        turn("Yesterday I go", card(grammar=[GO]), session_id="s1", at=T0),
        turn("Yesterday I go", card(grammar=[GO]), session_id="s2", at=T0 + timedelta(days=1)),
        turn("I thought", card(pronunciation=[THOUGHT]), session_id="s2", at=T0),
    ]
    recurring = stats.recurring_errors(turns)
    assert [(e.label, e.count, len(e.sessions)) for e in recurring] == [("go → went", 2, 2)]
    assert recurring[0].last_seen == T0 + timedelta(days=1)


# --- glossary ---


def test_glossary_collects_each_term_once():
    vocab = VocabTip(word="stock up on", meaning="abastecerse de", example="We stocked up on food.")
    turns = [
        turn("Yesterday I go", card(grammar=[GO], vocabulary=[vocab], natural="I went yesterday.")),
        turn("Yesterday I go", card(grammar=[GO], pronunciation=[THOUGHT])),
    ]
    entries = stats.glossary(turns)
    assert [(e.kind, e.term) for e in entries] == [
        ("vocab", "stock up on"),
        ("correction", "Yesterday I went"),
        ("phrase", "I went yesterday."),
        ("pronunciation", "thought"),
    ]
    assert entries[1].detail == "en vez de «Yesterday I go»"


# --- memory ---


def test_memory_prompt_lists_notes_and_grammar_to_practise():
    recurring = stats.recurring_errors(
        [turn("Yesterday I go", card(grammar=[GO]))] * 2
        + [turn("I thought", card(pronunciation=[THOUGHT]))] * 2
    )
    prompt = memory.memory_prompt(["Works as a backend developer"], recurring)
    assert prompt is not None
    assert "- Works as a backend developer" in prompt
    assert "- Yesterday I go → Yesterday I went" in prompt
    assert "θ" not in prompt  # sounds are not something the tutor can steer
    assert memory.memory_prompt([], []) is None


def test_parse_notes_keeps_short_unique_strings():
    answer = 'Sure! {"notes": ["Likes hiking", "likes hiking", "", 3, "' + "x" * 200 + '"]}'
    assert memory.parse_notes(answer) == ["Likes hiking"]
    assert memory.parse_notes("no json") is None
    assert memory.parse_notes('{"notes": "Likes hiking"}') is None


async def test_update_notes_asks_with_the_schema_and_never_erases():
    answer = json.dumps({"notes": ["Works as a backend developer", "Plans a trip to Japan"]})
    local = FakeProvider("ollama", answer, is_local=True)
    router = FallbackRouter([local], clock=Clock())
    notes = await memory.update_notes(router, ["Likes hiking"], ["I'm going to Japan in May"])
    assert notes == ["Plans a trip to Japan"]  # the job was never mentioned: dropped
    sent = local.calls[0][1].content
    assert "- Likes hiking" in sent and "- I'm going to Japan in May" in sent
    assert local.options[0]["schema"] == memory.NOTES_SCHEMA

    empty = FakeProvider("ollama", '{"notes": []}', is_local=True)
    router = FallbackRouter([empty], clock=Clock())
    assert await memory.update_notes(router, ["Likes hiking"], ["Hello"]) is None
    assert await memory.update_notes(router, ["Likes hiking"], []) is None
    assert await memory.update_notes(FallbackRouter([], clock=Clock()), [], ["Hi"]) is None


def test_notes_the_learner_never_backed_are_dropped():
    # what gemma3:4b answered for three read-aloud sentences with nothing personal in them
    said = [
        "I would like a glass of water, please.",
        "He hasn't finished the schedule for the event.",
        "I think the weird is better in the suit.",
    ]
    invented = [
        "Works as a backend developer", "Has a sister named Emily", "Likes classical music",
        "Plans to visit Rome next year",
    ]  # fmt: skip
    assert [n for n in invented if memory.grounded(n, said)] == []
    assert memory.grounded("Plays football on Sundays", ["I play football every Sunday"])
    assert memory.grounded("Works as a nurse", ["Already known: Works as a nurse"])


def test_copied_sentences_and_quotes_are_not_facts():
    said = [
        "He hasn't finished the schedule for the event.",
        "I think the weird is better in the suit.",
    ]
    # what gemma3:4b answered once the invented facts were filtered out
    assert not memory.looks_like_a_fact("He hasn't finished the schedule for the event.", said)
    assert not memory.looks_like_a_fact("I think 'weird' is better in a suit.", said)
    assert not memory.looks_like_a_fact("Finished the schedule for the event", said)  # a copy
    assert memory.looks_like_a_fact("Plays football on Sundays", ["I play football every Sunday"])
    assert memory.looks_like_a_fact("Visited his brother's farm", ["I visited my brother's farm"])
    assert memory.looks_like_a_fact("Has a dog called Max", ["My dog Max is very old"])
