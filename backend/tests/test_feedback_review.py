"""The card's language-model part: corrections computed in code, every item checked."""

import asyncio
import json

import numpy as np

from app.feedback.diff import Change, compare
from app.feedback.review import Reviewer, ReviewJob, check, parse
from app.llm.router import FallbackRouter
from tests.fakes import Clock, FakeProvider


def test_corrections_point_at_the_words_the_learner_said():
    changes, swaps = compare(
        "Yesterday I go to the supermarket and we buyed many things.",
        "Yesterday I went to the supermarket and we bought many things.",
        spoken=False,
    )
    assert changes == [Change("go", "went"), Change("buyed", "bought")]
    assert swaps == []


def test_insertions_and_deletions_show_the_words_around_them():
    changes, _ = compare("Can you explain me how?", "Can you explain to me how?", False)
    assert changes == [Change("explain me", "explain to me")]
    changes, _ = compare("I am agree with you", "I agree with you", False)
    assert changes == [Change("I am agree", "I agree")]


def test_contractions_and_numbers_in_words_are_not_mistakes():
    changes, _ = compare("I'm 30 and I've got it", "I am thirty and I have got it", False)
    assert changes == []


def test_a_similar_sounding_word_is_a_recognition_problem_only_when_spoken():
    said, fixed = "I think the weird is nice", "I think the weather is nice"
    changes, swaps = compare(said, fixed, spoken=True)
    assert changes == [] and [(s.heard, s.meant) for s in swaps] == [("weird", "weather")]
    assert compare(said, fixed, spoken=False)[0] == [Change("weird", "weather")]


def test_an_inflection_is_grammar_even_if_it_sounds_alike():
    changes, swaps = compare("the meeting is finish", "the meeting is finished", True)
    assert changes == [Change("finish", "finished")] and swaps == []


def test_parse_tolerates_code_fences():
    assert parse('```json\n{"corrected": "Hi"}\n```') == {"corrected": "Hi"}
    assert parse("no json here") is None


def test_natural_version_is_dropped_when_it_drifts_or_asks():
    text = "She don't like to wake up early"
    base = {"corrected": "She doesn't like to wake up early"}
    assert (
        check({**base, "natural": "Could you tell me about your week?"}, text, False).natural
        is None
    )
    assert check({**base, "natural": "She usually works late."}, text, False).natural is None
    kept = check({**base, "natural": "She doesn't like waking up early."}, text, False)
    assert kept.natural == "She doesn't like waking up early."


def test_explanations_are_attached_only_in_spanish():
    data = {
        "corrected": "She doesn't like it and she prefers tea",
        "explanations": [
            {"wrong": "don't", "right": "doesn't", "why": "Con she se usa doesn't."},
            {"wrong": "prefer", "right": "prefers", "why": "You should use the s."},
        ],
    }
    fixes = check(data, "She don't like it and she prefer tea", False).grammar
    assert [(f.wrong, f.why) for f in fixes] == [
        ("don't", "Con she se usa doesn't."),
        ("prefer", ""),
    ]


def test_vocabulary_must_be_new_and_explained_in_spanish():
    data = {
        "corrected": "I bought many things",
        "vocabulary": [
            {"word": "stock up on", "meaning": "abastecerse de algo", "example": "We stock up."},
            {"word": "bought", "meaning": "compré", "example": "I bought it."},
            {"word": "purchase", "meaning": "the act of buying", "example": "A purchase."},
        ],
    }
    vocab = check(data, "I bought many things", False).vocabulary
    assert [v.word for v in vocab] == ["stock up on"]


async def test_reviewer_builds_a_card_and_uses_the_short_prompt_locally():
    scripted = json.dumps({"corrected": "I went home", "natural": "I went back home."})
    local = FakeProvider("ollama", scripted, is_local=True)
    reviewer = Reviewer(FallbackRouter([local], clock=Clock()), None)
    card, provider = await reviewer.review(ReviewJob(1, "B1", "I go home", None))
    assert provider == "ollama" and card.reviewed and not card.spoken
    assert [(g.wrong, g.right) for g in card.grammar] == [("go", "went")]
    system = local.calls[0][0].content
    assert "explanations" not in system and '"corrected"' in system
    assert local.options[0]["schema"]["required"] == ["corrected", "natural"]


async def test_without_any_model_the_card_still_has_pronunciation():
    class Recognizer:
        available = True

        def recognize(self, audio: np.ndarray) -> list[str]:
            return ["aɪ", "t", "ɔ", "t"]  # "I thought" with t for θ

    reviewer = Reviewer(FallbackRouter([], clock=Clock()), Recognizer())  # type: ignore[arg-type]
    card, provider = await reviewer.review(ReviewJob(1, "B1", "I thought", np.zeros(16000)))
    assert provider is None and not card.reviewed and card.spoken
    assert [p.word for p in card.pronunciation] == ["thought"]


class SlowLocal:
    """A local model that answers only after the phonemes are known."""

    name, is_local = "ollama", True

    def __init__(self) -> None:
        self.release = asyncio.Event()

    async def complete(self, messages, **kwargs) -> str:
        await self.release.wait()
        return json.dumps({"corrected": "I thought", "natural": "I thought so."})


class ThoughtRecognizer:
    available = True

    def recognize(self, audio: np.ndarray) -> list[str]:
        return ["aɪ", "t", "ɔ", "t"]  # "I thought" with t for θ


async def test_pronunciation_is_previewed_before_the_model_answers():
    model = SlowLocal()
    previews = []

    async def preview(card) -> None:
        previews.append(card)
        model.release.set()

    reviewer = Reviewer(FallbackRouter([model], clock=Clock()), ThoughtRecognizer())  # type: ignore[list-item,arg-type]
    card, provider = await reviewer.review(
        ReviewJob(1, "B1", "I thought", np.zeros(16000)), preview
    )
    assert len(previews) == 1 and not previews[0].reviewed
    assert [p.word for p in previews[0].pronunciation] == ["thought"]
    assert provider == "ollama" and card.reviewed
    assert [p.word for p in card.pronunciation] == ["thought"]


async def test_no_preview_for_typed_turns():
    scripted = json.dumps({"corrected": "I went home", "natural": "I went back home."})
    reviewer = Reviewer(
        FallbackRouter([FakeProvider("ollama", scripted, is_local=True)], clock=Clock()), None
    )
    previews = []

    async def preview(card) -> None:
        previews.append(card)

    await reviewer.review(ReviewJob(1, "B1", "I go home", None), preview)
    assert previews == []
