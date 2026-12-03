"""The rules the review's detectors run, and what the reader chose each one's findings do in every review.

A rule says itself what it is and what its findings do until the reader
chooses; the reader's choice is theirs, kept with their settings, and
outlasts any review.
"""

import re
from enum import StrEnum, auto
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

# What stands between the source of a rule and its own name in its id
SOURCE_ENDS = "/"
# A rule's id: the source that runs it and its own name, each lower-case words joined by dashes
NAME_WORDS = r"[a-z0-9]+(-[a-z0-9]+)*"
RULE_ID = rf"^{NAME_WORDS}{re.escape(SOURCE_ENDS)}{NAME_WORDS}$"
RuleId = Annotated[str, Field(pattern=RULE_ID)]


class RuleChoice(StrEnum):
    """What a rule's findings do in every review.

    SEND — each goes with the reader's round by itself, unless they keep it back.
    SHOW — each is marked on its line, and goes only if the reader sends it.
    OFF — none is marked.
    """

    SEND = auto()
    SHOW = auto()
    OFF = auto()


class Rule(BaseModel):
    """A rule a detector runs, as it says itself: its id, its name, what it catches, and what its findings do until the
    reader chooses."""

    model_config = ConfigDict(frozen=True)

    id: RuleId
    title: str
    catches: str
    by_default: RuleChoice

    @property
    def source(self) -> str:
        """Whose rule it is: the detector that runs it."""
        return self.id.partition(SOURCE_ENDS)[0]


class RuleStanding(BaseModel):
    """A rule, and what its findings do for this reader now: as they chose, or as the rule does until they do."""

    model_config = ConfigDict(frozen=True)

    rule: Rule
    choice: RuleChoice


def choice_of(rule: Rule, chosen: dict[RuleId, RuleChoice]) -> RuleChoice:
    """What a rule's findings do for a reader who made these choices: theirs, or the rule's own until they chose."""
    return chosen.get(rule.id, rule.by_default)
