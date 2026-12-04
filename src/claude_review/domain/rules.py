"""The rules the review's detectors run, and what the reader chose each one's findings do in every review.

A rule says itself what it is and what its findings do until the reader
chooses; the reader's choice is theirs, kept with their settings, and
outlasts any review.
"""

import re
from enum import StrEnum, auto
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

# What stands between the source of a rule and its own name in its id
SOURCE_ENDS = "/"
# A rule's id: the source that runs it and its own name, each lower-case words joined by dashes
NAME_WORDS = r"[a-z0-9]+(-[a-z0-9]+)*"
RULE_ID = rf"^{NAME_WORDS}{re.escape(SOURCE_ENDS)}{NAME_WORDS}$"
RuleId = Annotated[str, Field(pattern=RULE_ID)]
SourceId = Annotated[str, Field(pattern=rf"^{NAME_WORDS}$")]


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


class RuleSource(BaseModel):
    """Whose rules they are: a detector, by the id each of its rules' ids begins with, and the name the reader knows
    it by."""

    model_config = ConfigDict(frozen=True)

    id: SourceId
    name: str


class RuleStanding(BaseModel):
    """A rule, and what its findings do for this reader now: as they chose, or as the rule does until they do."""

    model_config = ConfigDict(frozen=True)

    rule: Rule
    choice: RuleChoice


class SourceStanding(BaseModel):
    """A source, and each of its rules with what its findings do for this reader now."""

    model_config = ConfigDict(frozen=True)

    source: RuleSource
    rules: list[RuleStanding]


class SourceRules(BaseModel):
    """A source, and every rule it runs, as each says itself."""

    model_config = ConfigDict(frozen=True)

    source: RuleSource
    rules: list[Rule]

    @model_validator(mode="after")
    def rules_its_own(self) -> Self:
        """Every rule is the source's own, its id begun with the source's: a reader's choice is kept by a rule's id,
        so one under another source's would be that source's rule."""
        own = f"{self.source.id}{SOURCE_ENDS}"
        strays = [rule.id for rule in self.rules if not rule.id.startswith(own)]
        if strays:
            msg = f"{self.source.id} lists rules not its own: {', '.join(strays)}"
            raise ValueError(msg)
        return self

    def standing(self, chosen: dict[RuleId, RuleChoice]) -> SourceStanding:
        """The source's rules, each with what its findings do for a reader who made these choices."""
        return SourceStanding(
            source=self.source, rules=[RuleStanding(rule=rule, choice=choice_of(rule, chosen)) for rule in self.rules]
        )


def choice_of(rule: Rule, chosen: dict[RuleId, RuleChoice]) -> RuleChoice:
    """What a rule's findings do for a reader who made these choices: theirs, or the rule's own until they chose."""
    return chosen.get(rule.id, rule.by_default)
