import pytest

from app.conversation.history import build_messages, for_provider, trim_for_budget
from app.conversation.profile import Profile, profile_prompt
from app.conversation.prompts import OPENING, tutor_prompt
from app.llm.base import Message
from tests.fakes import FakeProvider


def test_build_messages_orders_system_history_then_user():
    msgs = build_messages("sys", [("user", "a"), ("assistant", "b")], "c")
    assert [(m.role, m.content) for m in msgs] == [
        ("system", "sys"),
        ("user", "a"),
        ("assistant", "b"),
        ("user", "c"),
    ]


def test_build_messages_rejects_unknown_roles():
    with pytest.raises(ValueError):
        build_messages("sys", [("system", "sneaky")], "c")


def test_trim_keeps_system_and_most_recent_turns_within_budget():
    msgs = build_messages(
        "sys",
        [("user", "x" * 50), ("assistant", "y" * 50), ("user", "z" * 50), ("assistant", "w" * 50)],
        "now",
    )
    trimmed = trim_for_budget(msgs, budget_chars=110)
    assert trimmed[0] == Message("system", "sys")
    assert [m.content[0] for m in trimmed[1:]] == ["z", "w", "n"]


def test_trim_always_keeps_latest_user_message_even_if_too_long():
    msgs = build_messages("sys", [("user", "old")], "x" * 500)
    assert trim_for_budget(msgs, budget_chars=10)[-1].content == "x" * 500


def test_trim_never_starts_with_assistant_turn():
    msgs = build_messages("sys", [("user", "u" * 40), ("assistant", "a" * 10)], "q")
    trimmed = trim_for_budget(msgs, budget_chars=12)
    assert trimmed[1].role == "user"


def test_prepare_trims_only_for_local_provider():
    msgs = build_messages("sys", [("user", "x" * 100), ("assistant", "y" * 100)], "q")
    prepare = for_provider(budget_chars=5)
    assert prepare(FakeProvider("groq"), msgs) == msgs
    assert len(prepare(FakeProvider("ollama", is_local=True), msgs)) == 2


@pytest.mark.parametrize("scenario", ["free", "tech_interview", "casual", "travel", "work_meeting"])
def test_prompt_includes_level_and_scenario(scenario):
    prompt = tutor_prompt(scenario, "B1")
    assert "B1" in prompt and "only English" in prompt


def test_custom_prompt_uses_learner_topic():
    assert "electric cars" in tutor_prompt("custom", "B2", "electric cars")


def test_history_opened_by_the_tutor_starts_with_the_opening_request():
    msgs = build_messages("sys", [("assistant", "Hi Ana! How was work?")], "Busy!")
    assert [(m.role, m.content) for m in msgs] == [
        ("system", "sys"),
        ("user", OPENING),
        ("assistant", "Hi Ana! How was work?"),
        ("user", "Busy!"),
    ]


def test_prompt_includes_the_profile_before_the_memory():
    profile = profile_prompt(
        Profile(name="Ana", occupation="Backend developer", goal="Job interviews abroad")
    )
    prompt = tutor_prompt("casual", "B1", memory="Remembered stuff", profile=profile)
    assert "- Name: Ana" in prompt and "- Job or studies: Backend developer" in prompt
    assert "hardest" not in prompt  # empty answers are left out
    assert prompt.index("Ana") < prompt.index("Remembered stuff")


def test_no_profile_adds_nothing():
    assert profile_prompt(None) is None
    assert tutor_prompt("casual", "B1") == tutor_prompt("casual", "B1", profile=None)


def test_prompt_includes_what_the_learner_wants_to_practise_today():
    prompt = tutor_prompt("casual", "B1", focus="usar el pasado simple")
    assert "practise today" in prompt and "usar el pasado simple" in prompt
    assert "practise today" not in tutor_prompt("casual", "B1")
