"""The rules the review brings: a row each in `BUILTIN_RULES`, each a class reading a file's syntax tree.

A rule reads the tree its file's grammar parsed (`read_code`), so a word in a
comment, a string or a component's markup is never code it finds anything
in. What a rule needs of each language is data beside it, by the grammar's
language; a language it has none for it passes over.
"""

from abc import ABC, abstractmethod
from typing import override

from pydantic import BaseModel, ConfigDict
from tree_sitter import Language, Node, Query, QueryCursor

from claude_review.domain.findings import Detection
from claude_review.domain.models import FIRST_LINE
from claude_review.domain.rules import SOURCE_ENDS, Rule, RuleChoice, RuleId, RuleSource
from claude_review.services.code_names.languages import (
    DESTRUCTURED_NAMES,
    JAVASCRIPT_DEFINITIONS,
    JAVASCRIPT_LANGUAGE,
    NAME_CAPTURE,
    PYTHON_DEFINITIONS,
    PYTHON_FUNCTIONS,
    PYTHON_LANGUAGE,
    SCRIPT_FUNCTIONS,
    TSX_LANGUAGE,
    TYPESCRIPT_DEFINITIONS,
    TYPESCRIPT_LANGUAGE,
)
from claude_review.services.code_names.reading import ReadCode

# Whose rules these are: the first part of each one's id, and what the reader knows them as
BUILTIN_SOURCE = RuleSource(id="builtin", name="Built in")
NESTED_FUNCTION = Rule(
    id=f"{BUILTIN_SOURCE.id}{SOURCE_ENDS}nested-function",
    title="Function inside a function",
    catches="A helper defined in the body of another function",
    by_default=RuleChoice.SHOW,
)
NESTED_FUNCTION_SAYS = "`{name}` is defined inside another function"
SHORT_NAME = Rule(
    id=f"{BUILTIN_SOURCE.id}{SOURCE_ENDS}short-name",
    title="Short name",
    catches="A name of one or two characters, too short to say what it holds",
    by_default=RuleChoice.SHOW,
)
SHORT_NAME_SAYS = "`{name}` is too short to say what it holds"
# The fewest characters a name takes to say what it holds
SHORTEST_NAME = 3
# What may stand before a name to make it private or reactive, and is not counted in it
NAME_MARKS = "_#$"
# Names shorter than that which say it all the same, in any case and marked or not: words a name is made of, as
# `id`, `at` or `to` are
SHORT_WORDS = frozenset({"id", "ok", "at", "by", "to", "of", "on", "up", "go"})
# The name of a value thrown away, which says so by being nothing but the mark
THROWAWAY = "_"

# The names a file binds besides those the review looks a name up by: a loop's target, a comprehension's, what a
# `with` or an `except` names, and a catch's. An import's are left out: a short one is the module's own convention
PYTHON_BOUND_NAMES = """
(for_statement left: [(identifier) @name (pattern_list (identifier) @name) (tuple_pattern (identifier) @name)])
(for_in_clause left: [(identifier) @name (pattern_list (identifier) @name) (tuple_pattern (identifier) @name)])
(as_pattern_target [(identifier) @name (tuple (identifier) @name)])
"""
SCRIPT_BOUND_NAMES = f"""
(for_in_statement left: [(identifier) @name {DESTRUCTURED_NAMES}])
(catch_clause parameter: (identifier) @name)
"""

# What a rule's query captures the node it is about as; the name that node defines is captured as `@name`
FOUND_CAPTURE = "found"

PYTHON_NAMED_FUNCTIONS = "(function_definition name: (identifier) @name) @found"
# A function declared, and one of statements written as a value and given a name by a declaration. One handed to a
# call has no name, and an arrow function of one expression is a lambda, named only to be handed on
SCRIPT_NAMED_FUNCTIONS = """
(function_declaration name: (identifier) @name) @found
(generator_function_declaration name: (identifier) @name) @found
(variable_declarator
  name: (identifier) @name
  value: [(arrow_function body: (statement_block)) (function_expression) (generator_function)]) @found
"""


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
        """What it finds in the code."""


class NamedFunctions(BaseModel):
    """How one language names its functions: a query of each function given a name, and the nodes that are
    functions."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    # Each function a name is given, captured as `@found`
    named: Query
    functions: frozenset[str]


class NestedFunction(SyntaxRule):
    """A function defined inside another, which a helper never is: it is a function of its module, read and tested
    by itself. A function handed to a call is given no name, and is none."""

    def __init__(self, languages: dict[Language, NamedFunctions]) -> None:
        self._languages = languages

    @property
    @override
    def rule(self) -> Rule:
        return NESTED_FUNCTION

    @override
    def hits(self, code: ReadCode) -> list[RuleHit]:
        named = self._languages.get(code.grammar.language)
        if named is None:
            return []
        hits = []
        for _, captures in QueryCursor(named.named).matches(code.root):
            [function] = captures[FOUND_CAPTURE]
            [name] = captures[NAME_CAPTURE]
            if _inside_function(function, code.grammar.scopes, named.functions):
                hits.append(
                    RuleHit(
                        rule=NESTED_FUNCTION.id,
                        line=name.start_point.row + FIRST_LINE,
                        column=code.column_of(name),
                        words=code.text_of(name),
                        message=NESTED_FUNCTION_SAYS.format(name=code.text_of(name)),
                    )
                )
        return hits


class ShortName(SyntaxRule):
    """A name bound too short to say what it holds, which sends its reader to look up what it is, a word of its own
    excepted."""

    def __init__(self, bound_names: dict[Language, Query]) -> None:
        self._bound_names = bound_names

    @property
    @override
    def rule(self) -> Rule:
        return SHORT_NAME

    @override
    def hits(self, code: ReadCode) -> list[RuleHit]:
        bound_names = self._bound_names.get(code.grammar.language)
        if bound_names is None:
            return []
        # By where each stands: two patterns of the query may capture one name
        defined = {
            name.start_byte: name
            for _, captures in QueryCursor(bound_names).matches(code.root)
            for name in captures[NAME_CAPTURE]
        }
        return [
            RuleHit(
                rule=SHORT_NAME.id,
                line=name.start_point.row + FIRST_LINE,
                column=code.column_of(name),
                words=code.text_of(name),
                message=SHORT_NAME_SAYS.format(name=code.text_of(name)),
            )
            for _, name in sorted(defined.items())
            if _too_short(code.text_of(name))
        ]


def _too_short(name: str) -> bool:
    """Whether a name is too short to say what it holds."""
    bare = name.lstrip(NAME_MARKS)
    return name != THROWAWAY and bare.casefold() not in SHORT_WORDS and len(bare) < SHORTEST_NAME


def _inside_function(node: Node, scopes: frozenset[str], functions: frozenset[str]) -> bool:
    """Whether the nearest node holding this one that opens a scope is a function, not a class or a namespace."""
    holding = node.parent
    while holding is not None and holding.type not in scopes:
        holding = holding.parent
    return holding is not None and holding.type in functions


# A Svelte component's scripts are read as TypeScript
NAMED_FUNCTIONS = {
    PYTHON_LANGUAGE: NamedFunctions(named=Query(PYTHON_LANGUAGE, PYTHON_NAMED_FUNCTIONS), functions=PYTHON_FUNCTIONS),
    **{
        language: NamedFunctions(named=Query(language, SCRIPT_NAMED_FUNCTIONS), functions=SCRIPT_FUNCTIONS)
        for language in (JAVASCRIPT_LANGUAGE, TYPESCRIPT_LANGUAGE, TSX_LANGUAGE)
    },
}

# Every name a file of each language binds: what the review looks a name up by, and what a loop or a catch binds
BOUND_NAMES = {
    PYTHON_LANGUAGE: Query(PYTHON_LANGUAGE, PYTHON_DEFINITIONS + PYTHON_BOUND_NAMES),
    JAVASCRIPT_LANGUAGE: Query(JAVASCRIPT_LANGUAGE, JAVASCRIPT_DEFINITIONS + SCRIPT_BOUND_NAMES),
    **{
        language: Query(language, TYPESCRIPT_DEFINITIONS + SCRIPT_BOUND_NAMES)
        for language in (TYPESCRIPT_LANGUAGE, TSX_LANGUAGE)
    },
}

# Every rule the built-in detector runs: a rule is added by a row here and its class
BUILTIN_RULES: list[SyntaxRule] = [NestedFunction(NAMED_FUNCTIONS), ShortName(BOUND_NAMES)]
