"""Who the learner is, asked once before the first session (and editable later).

The answers go into the tutor's instructions so it opens each conversation with a question
about the learner's life and goals instead of a generic "How are you?". The learner may
answer in Spanish or English: the tutor reads both and always speaks English.
"""

from pydantic import BaseModel, Field, field_validator


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    occupation: str = Field(min_length=1, max_length=300)  # job or studies
    goal: str = Field(min_length=1, max_length=400)  # why they want better English
    situations: str = Field(default="", max_length=400)  # where they use or will use it
    interests: str = Field(default="", max_length=400)  # hobbies, topics they enjoy
    struggles: str = Field(default="", max_length=400)  # what feels hardest

    @field_validator("*", mode="before")
    @classmethod
    def strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


# Field → how the tutor reads it. Order matters: most useful first.
_LABELS = {
    "name": "Name",
    "occupation": "Job or studies",
    "goal": "Why they are improving their English",
    "situations": "Where they use or will use English",
    "interests": "Interests and hobbies",
    "struggles": "What they find hardest",
}


def profile_prompt(profile: Profile | None) -> str | None:
    """The block added to the tutor's instructions, or None without a profile."""
    if profile is None:
        return None
    data = profile.model_dump()
    listed = "\n".join(f"- {label}: {data[key]}" for key, label in _LABELS.items() if data[key])
    return (
        "About the learner, in their own words (possibly in Spanish; you still speak only "
        "English). Use it to choose topics and questions that matter to them; never list "
        f"it back:\n{listed}"
    )
