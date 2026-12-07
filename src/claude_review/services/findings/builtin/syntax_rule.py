"""What a rule the review brings is: a class reading a file's syntax tree, and what it finds there.

A rule reads the tree its file's grammar parsed (`read_code`), so a word in a
comment, a string or a component's markup is never code it finds anything
in. A rule is written for one language: the language's module (`python.py`,
`script.py`) makes it with what it needs of each grammar the language is
read by, and a file of any other grammar it passes over.
"""

from abc import ABC, abstractmethod

from pydantic import BaseModel, ConfigDict

from claude_review.domain.findings import Detection
from claude_review.domain.rules import Rule, RuleChoice, RuleId, RuleLanguage, RuleSource
from claude_review.services.code_names.reading import ReadCode

# Whose rules these are: the first part of each one's id, and what the reader knows them as
BUILTIN_SOURCE = RuleSource(id="builtin", name="Built in")

# What a rule's query captures the node it is about as; the name that node defines is captured as `@name`
FOUND_CAPTURE = "found"


class RuleWords(BaseModel):
    """What a built-in rule says of itself in every language it is written for: its own name in its id, its title,
    what it catches, and what its findings do until the reader chooses."""

    model_config = ConfigDict(frozen=True)

    name: str
    title: str
    catches: str
    by_default: RuleChoice

    def rule_for(self, language: RuleLanguage) -> Rule:
        """The rule as written for a language."""
        return Rule(
            id=BUILTIN_SOURCE.id_of(language, self.name),
            language=language,
            title=self.title,
            catches=self.catches,
            by_default=self.by_default,
        )


class RuleHit(BaseModel):
    """What a built-in rule found at a line of a file's content, wherever the file stands."""

    model_config = ConfigDict(frozen=True)

    rule: RuleId
    line: int
    # The characters on the line before the words that break the rule
    column: int
    words: str
    message: str

    def at(self, path: str) -> Detection:
        """The hit as found in the file at this path."""
        return Detection(
            rule=self.rule, path=path, line=self.line, column=self.column, words=self.words, message=self.message
        )


class SyntaxRule(ABC):
    """A built-in rule: what it is, and what it finds in a file's code, as the file's grammar read it."""

    @property
    @abstractmethod
    def rule(self) -> Rule:
        """The rule as it says itself."""

    @abstractmethod
    def hits(self, code: ReadCode) -> list[RuleHit]:
        """What it finds in the code: nothing in a file of a grammar its language is not read by."""
