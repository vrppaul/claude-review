"""The rules the review's detectors run, and what the reader chose each one's findings do in every review.

A rule says itself what it is and what its findings do until the reader
chooses; the reader's choice is theirs, kept with their settings, and
outlasts any review.
"""

import re
from enum import StrEnum, auto
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

# What stands between the parts of a rule's id: the source that runs it, the language it reads and its own name
ID_PARTS_JOIN = "/"
# Each part of a rule's id: lower-case words joined by dashes
NAME_WORDS = r"[a-z0-9]+(-[a-z0-9]+)*"
RULE_ID = rf"^{NAME_WORDS}(?:{re.escape(ID_PARTS_JOIN)}{NAME_WORDS}){{2}}$"
ID_PART = rf"^{NAME_WORDS}$"
RuleId = Annotated[str, Field(pattern=RULE_ID)]
SourceId = Annotated[str, Field(pattern=ID_PART)]
LanguageId = Annotated[str, Field(pattern=ID_PART)]
RuleName = Annotated[str, Field(pattern=ID_PART)]


class RuleChoice(StrEnum):
    """What a rule's findings do in every review.

    SEND — each goes with the reader's round by itself, unless they keep it back.
    SHOW — each is marked on its line, and goes only if the reader sends it.
    OFF — none is marked.
    """

    SEND = auto()
    SHOW = auto()
    OFF = auto()


class RuleLanguage(BaseModel):
    """A language rules are written for, apart from any other's: by the id its rules' ids name, and its name."""

    model_config = ConfigDict(frozen=True)

    id: LanguageId
    name: str


class Rule(BaseModel):
    """A rule a detector runs, as it says itself: the source that runs it, the language it reads, its own name, its
    title, what it catches, and what its findings do until the reader chooses."""

    model_config = ConfigDict(frozen=True)

    source: SourceId
    language: RuleLanguage
    name: RuleName
    title: str
    catches: str
    by_default: RuleChoice

    @property
    def id(self) -> RuleId:
        """What the rule is known by, and a reader's choice of it kept by: the same rule of two languages is two."""
        return ID_PARTS_JOIN.join((self.source, self.language.id, self.name))


class RuleSource(BaseModel):
    """Whose rules they are: a detector, by the id each of its rules names first, and the name the reader knows it
    by."""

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


class LanguageStanding(BaseModel):
    """A language, and each source with rules written for it, those rules with what their findings do for this reader
    now."""

    model_config = ConfigDict(frozen=True)

    language: RuleLanguage
    sources: list[SourceStanding]


class SourceRules(BaseModel):
    """A source, and every rule it runs, as each says itself."""

    model_config = ConfigDict(frozen=True)

    source: RuleSource
    rules: list[Rule]

    @model_validator(mode="after")
    def rules_its_own(self) -> Self:
        """Every rule is the source's own: a reader's choice is kept by a rule's id, so one under another source's
        would be that source's rule."""
        strays = [rule.id for rule in self.rules if rule.source != self.source.id]
        if strays:
            msg = f"{self.source.id} lists rules not its own: {', '.join(strays)}"
            raise ValueError(msg)
        return self

    def standing_in(self, language: RuleLanguage, chosen: dict[RuleId, RuleChoice]) -> SourceStanding:
        """The source's rules for a language, each with what its findings do for a reader who made these choices."""
        return SourceStanding(
            source=self.source,
            rules=[
                RuleStanding(rule=rule, choice=choice_of(rule, chosen))
                for rule in self.rules
                if rule.language.id == language.id
            ],
        )


def standing_by_language(sources: list[SourceRules], chosen: dict[RuleId, RuleChoice]) -> list[LanguageStanding]:
    """Every rule these sources run, by the language it is written for: the languages in the order of their names, and
    in each the sources that write rules for it, in the order given."""
    languages = {rule.language.id: rule.language for source in sources for rule in source.rules}
    return [
        LanguageStanding(
            language=language,
            sources=[standing for source in sources if (standing := source.standing_in(language, chosen)).rules],
        )
        for language in sorted(languages.values(), key=lambda language: language.name)
    ]


def choice_of(rule: Rule, chosen: dict[RuleId, RuleChoice]) -> RuleChoice:
    """What a rule's findings do for a reader who made these choices: theirs, or the rule's own until they chose."""
    return chosen.get(rule.id, rule.by_default)
