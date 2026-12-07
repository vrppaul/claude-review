"""The rule against a function defined inside another: a helper is a function of its module, read and tested by
itself."""

from typing import override

from pydantic import BaseModel, ConfigDict
from tree_sitter import Language, Node, Query, QueryCursor

from claude_review.domain.models import FIRST_LINE
from claude_review.domain.rules import Rule, RuleChoice, RuleLanguage
from claude_review.services.code_names.languages import NAME_CAPTURE
from claude_review.services.code_names.reading import ReadCode
from claude_review.services.findings.builtin.syntax_rule import BUILTIN_SOURCE, FOUND_CAPTURE, RuleHit, SyntaxRule

# The rule's own name in its id, in every language it is written for
NESTED_FUNCTION_NAME = "nested-function"
NESTED_FUNCTION_TITLE = "Function inside a function"
NESTED_FUNCTION_CATCHES = "A helper defined in the body of another function"
NESTED_FUNCTION_SAYS = "`{name}` is defined inside another function"


class NamedFunctions(BaseModel):
    """How one grammar names its functions: a query of each function given a name, and the nodes that are
    functions."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    # Each function a name is given, captured as `@found`
    named: Query
    functions: frozenset[str]


class NestedFunction(SyntaxRule):
    """A function defined inside another, which a helper never is. A function handed to a call is given no name, and
    is none."""

    def __init__(self, language: RuleLanguage, grammars: dict[Language, NamedFunctions]) -> None:
        self._rule = Rule(
            id=BUILTIN_SOURCE.id_of(language, NESTED_FUNCTION_NAME),
            language=language,
            title=NESTED_FUNCTION_TITLE,
            catches=NESTED_FUNCTION_CATCHES,
            by_default=RuleChoice.SHOW,
        )
        self._grammars = grammars

    @property
    @override
    def rule(self) -> Rule:
        return self._rule

    @override
    def hits(self, code: ReadCode) -> list[RuleHit]:
        named = self._grammars.get(code.grammar.language)
        if named is None:
            return []
        hits = []
        for _, captures in QueryCursor(named.named).matches(code.root):
            [function] = captures[FOUND_CAPTURE]
            [name] = captures[NAME_CAPTURE]
            if _inside_function(function, code.grammar.scopes, named.functions):
                hits.append(
                    RuleHit(
                        rule=self._rule.id,
                        line=name.start_point.row + FIRST_LINE,
                        column=code.column_of(name),
                        words=code.text_of(name),
                        message=NESTED_FUNCTION_SAYS.format(name=code.text_of(name)),
                    )
                )
        return hits


def _inside_function(node: Node, scopes: frozenset[str], functions: frozenset[str]) -> bool:
    """Whether the nearest node holding this one that opens a scope is a function, not a class or a namespace."""
    holding = node.parent
    while holding is not None and holding.type not in scopes:
        holding = holding.parent
    return holding is not None and holding.type in functions
