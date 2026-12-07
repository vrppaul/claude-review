"""What a rule the review brings is: a class reading a file's syntax tree, and what it finds there.

A rule reads the tree its file's grammar parsed (`read_code`), so a word in a
comment, a string or a component's markup is never code it finds anything
in. A rule is written for one language: the language's module (`python.py`,
`script.py`) makes it with its words and what it needs of each grammar the
language is read by, and a file of any other grammar it passes over.
"""

from abc import ABC, abstractmethod
from typing import override

from pydantic import BaseModel, ConfigDict
from tree_sitter import Language, Node

from claude_review.domain.findings import Detection
from claude_review.domain.models import FIRST_LINE
from claude_review.domain.rules import Rule, RuleChoice, RuleId, RuleLanguage, RuleName, RuleSource
from claude_review.services.code_names.reading import ReadCode

# Whose rules these are: the first part of each one's id, and what the reader knows them as
BUILTIN_SOURCE = RuleSource(id="builtin", name="Built in")

# What a rule's query captures the node it is about as, and a function's parameters; the name that node defines is
# captured as `@name`
FOUND_CAPTURE = "found"
PARAMETERS_CAPTURE = "parameters"

# Node types every grammar here writes alike: a name, a return, a statement of one expression, and a comment
NAME = "identifier"
RETURN = "return_statement"
EXPRESSION_STATEMENT = "expression_statement"
COMMENT = "comment"


class RuleWords(BaseModel):
    """What a built-in rule says of itself in a language it is written for: its own name in its id, its title, what it
    catches, what its findings do until the reader chooses, and what a finding says."""

    model_config = ConfigDict(frozen=True)

    name: RuleName
    title: str
    catches: str
    by_default: RuleChoice
    # What a finding says, the words found standing for `{name}`
    says: str

    def rule_for(self, language: RuleLanguage) -> Rule:
        """The rule as written for a language."""
        return Rule(
            source=BUILTIN_SOURCE.id,
            language=language,
            name=self.name,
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


class GrammarRule[Shapes](SyntaxRule):
    """A built-in rule written for one language, in its words, and read in each grammar of the language by what the
    rule needs of it, its `Shapes`."""

    def __init__(self, language: RuleLanguage, words: RuleWords, grammars: dict[Language, Shapes]) -> None:
        self._rule = words.rule_for(language)
        self._says = words.says
        self._grammars = grammars

    @property
    @override
    def rule(self) -> Rule:
        return self._rule

    @override
    def hits(self, code: ReadCode) -> list[RuleHit]:
        shapes = self._grammars.get(code.grammar.language)
        if shapes is None:
            return []
        return self._hits_by(code, shapes)

    @abstractmethod
    def _hits_by(self, code: ReadCode, shapes: Shapes) -> list[RuleHit]:
        """What it finds in code of a grammar it is written for, read by what it needs of that grammar."""

    def _hit_at(self, name: Node, code: ReadCode) -> RuleHit:
        """What it found at a name: where the name stands, and what the rule says of it."""
        return RuleHit(
            rule=self._rule.id,
            line=name.start_point.row + FIRST_LINE,
            column=code.column_of(name),
            words=code.text_of(name),
            message=self._says.format(name=code.text_of(name)),
        )


class Decorations(BaseModel):
    """How one grammar gives a function a decorator: what holds the function with its decorators, and what stands
    before it as one."""

    model_config = ConfigDict(frozen=True)

    decorated_in: frozenset[str]
    decorators: frozenset[str]


def decorated(function: Node, decorations: Decorations) -> bool:
    """Whether a function has any decorator, which ties it to more than its callers: a route's framework, an
    interface it overrides, a property read: its callers alone cannot change how it is written."""
    before = function.prev_named_sibling
    while before is not None and before.type == COMMENT:
        before = before.prev_named_sibling
    held = function.parent is not None and function.parent.type in decorations.decorated_in
    return held or (before is not None and before.type in decorations.decorators)
