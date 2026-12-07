"""The rule against a function defined inside another: a helper is a function of its module, read and tested by
itself."""

from typing import override

from pydantic import BaseModel, ConfigDict
from tree_sitter import Node, Query, QueryCursor

from claude_review.domain.rules import RuleChoice
from claude_review.services.code_names.languages import NAME_CAPTURE
from claude_review.services.code_names.reading import ReadCode
from claude_review.services.findings.builtin.syntax_rule import FOUND_CAPTURE, GrammarRule, RuleHit, RuleWords

NESTED_FUNCTION_WORDS = RuleWords(
    name="nested-function",
    title="Function inside a function",
    catches="A helper defined in the body of another function",
    by_default=RuleChoice.SHOW,
    says="`{name}` is defined inside another function",
)


class NamedFunctions(BaseModel):
    """How one grammar names its functions: a query of each function given a name, and the nodes that are
    functions."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    # Each function a name is given, captured as `@found`
    named: Query
    functions: frozenset[str]


class NestedFunction(GrammarRule[NamedFunctions]):
    """A function defined inside another, which a helper never is. A function handed to a call is given no name, and
    is none."""

    @override
    def _hits_by(self, code: ReadCode, shapes: NamedFunctions) -> list[RuleHit]:
        hits = []
        for _, captures in QueryCursor(shapes.named).matches(code.root):
            [function] = captures[FOUND_CAPTURE]
            [name] = captures[NAME_CAPTURE]
            if _inside_function(function, code.grammar.scopes, shapes.functions):
                hits.append(self._hit_at(name, code))
        return hits


def _inside_function(node: Node, scopes: frozenset[str], functions: frozenset[str]) -> bool:
    """Whether the nearest node holding this one that opens a scope is a function, not a class or a namespace."""
    holding = node.parent
    while holding is not None and holding.type not in scopes:
        holding = holding.parent
    return holding is not None and holding.type in functions
