"""The rule against a parameter that may be nothing only for the function to return at once when it is.

Whether to call the function at all is then its callers' to decide: they
check, and the parameter takes only a value. A check at the head of the
body that only returns is such a guard, however many stand there.
"""

from typing import override

from pydantic import BaseModel, ConfigDict
from tree_sitter import Language, Node, Query, QueryCursor

from claude_review.domain.models import FIRST_LINE
from claude_review.domain.rules import Rule, RuleLanguage
from claude_review.services.code_names.languages import NAME_CAPTURE
from claude_review.services.code_names.reading import ReadCode
from claude_review.services.findings.builtin.syntax_rule import RuleHit, RuleWords, SyntaxRule

# What a query of functions captures a function's parameters and its body as
PARAMETERS_CAPTURE = "parameters"
BODY_CAPTURE = "body"
# The fields of a branch that hold what it asks, what it does then, and what it does else
CONDITION_FIELD = "condition"
CONSEQUENCE_FIELD = "consequence"
ALTERNATIVE_FIELD = "alternative"
# Node types every grammar here writes alike: a branch, a return, a comment, a name, a statement of one expression,
# a string, and an expression in parentheses
BRANCH = "if_statement"
RETURN = "return_statement"
COMMENT = "comment"
NAME = "identifier"
EXPRESSION_STATEMENT = "expression_statement"
STRING = "string"
PARENTHESES = "parenthesized_expression"


class OperatorShape(BaseModel):
    """A node of an operator, by its type and the operators that make it the one meant: `x is None`, `not x`."""

    model_config = ConfigDict(frozen=True)

    node: str
    operators: frozenset[str]


class GuardShapes(BaseModel):
    """How one grammar writes a parameter that may be nothing, and a check that it is."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    # Each function with a body of statements, captured as `@found`, with its parameters and its body
    functions: Query
    # Each parameter that may be nothing, by its name captured as `@name`, read in a function's parameters
    may_be_nothing: Query
    block: str
    nothing: frozenset[str]
    either: OperatorShape
    negation: OperatorShape
    # A comparison that holds when its sides are equal: `is` or `==`, never `is not`
    equal: OperatorShape


class NoneGuard(SyntaxRule):
    """A parameter that may be nothing, which a guard at the head of the function only returns on when it is."""

    def __init__(
        self, language: RuleLanguage, words: RuleWords, says: str, grammars: dict[Language, GuardShapes]
    ) -> None:
        """Says what it found in the words of its language: `says` takes the parameter's `{name}`."""
        self._rule = words.rule_for(language)
        self._says = says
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
        hits = []
        for _, captures in QueryCursor(shapes.functions).matches(code.root):
            [parameters] = captures[PARAMETERS_CAPTURE]
            [body] = captures[BODY_CAPTURE]
            guarded = _guarded(body, shapes, code)
            hits.extend(
                RuleHit(
                    rule=self._rule.id,
                    line=name.start_point.row + FIRST_LINE,
                    column=code.column_of(name),
                    words=code.text_of(name),
                    message=self._says.format(name=code.text_of(name)),
                )
                for name in _may_be_nothing(parameters, shapes)
                if code.text_of(name) in guarded
            )
        return hits


def _may_be_nothing(parameters: Node, shapes: GuardShapes) -> list[Node]:
    """The name of each of a function's parameters that may be nothing, in the order written."""
    names = [
        name
        for _, captures in QueryCursor(shapes.may_be_nothing).matches(parameters)
        for name in captures[NAME_CAPTURE]
    ]
    return sorted(names, key=lambda name: name.start_byte)


def _guarded(body: Node, shapes: GuardShapes, code: ReadCode) -> frozenset[str]:
    """The names the guards at the head of a body check for nothing: each guard a branch that only returns."""
    guarded: set[str] = set()
    for statement in _statements(body):
        if not _only_returns(statement, shapes):
            break
        condition = statement.child_by_field_name(CONDITION_FIELD)
        guarded |= _checked_for_nothing(condition, shapes, code) if condition is not None else set()
    return frozenset(guarded)


def _statements(block: Node) -> list[Node]:
    """A block's statements, its comments and a docstring at its head left out."""
    statements = [child for child in block.named_children if child.type != COMMENT]
    if statements and _is_docstring(statements[0]):
        return statements[1:]
    return statements


def _is_docstring(statement: Node) -> bool:
    """Whether a statement is a string alone, as a docstring or a directive is."""
    return statement.type == EXPRESSION_STATEMENT and [child.type for child in statement.named_children] == [STRING]


def _only_returns(statement: Node, shapes: GuardShapes) -> bool:
    """Whether a statement is a branch with no other way, which does nothing but return."""
    if statement.type != BRANCH or statement.child_by_field_name(ALTERNATIVE_FIELD) is not None:
        return False
    consequence = statement.child_by_field_name(CONSEQUENCE_FIELD)
    if consequence is None:
        return False
    done = _statements(consequence) if consequence.type == shapes.block else [consequence]
    return [step.type for step in done] == [RETURN]


def _checked_for_nothing(condition: Node, shapes: GuardShapes, code: ReadCode) -> set[str]:
    """The names a condition checks for nothing, where it checks nothing else: each check, or either of several."""
    checks = _either(condition, shapes)
    if not all(_checks_a_name(check, shapes) for check in checks):
        return set()
    return {code.text_of(name) for check in checks for name in check.named_children if name.type == NAME}


def _either(condition: Node, shapes: GuardShapes) -> list[Node]:
    """What a condition asks either of, its parentheses taken off: the condition itself where it asks one thing."""
    if condition.type == PARENTHESES and condition.named_children:
        return _either(condition.named_children[0], shapes)
    if _is(condition, shapes.either):
        return [part for side in condition.named_children for part in _either(side, shapes)]
    return [condition]


def _checks_a_name(check: Node, shapes: GuardShapes) -> bool:
    """Whether a check asks whether a name is nothing: negated, or equal to nothing."""
    sides = [side.type for side in check.named_children]
    if _is(check, shapes.negation):
        return sides == [NAME]
    if not _is(check, shapes.equal):
        return False
    match sides:
        case [left, right]:
            return (left == NAME and right in shapes.nothing) or (right == NAME and left in shapes.nothing)
        case _:
            return False


def _is(node: Node, shape: OperatorShape) -> bool:
    """Whether a node is of this shape: its type, and every operator in it one of the shape's."""
    operators = {child.type for child in node.children if not child.is_named}
    return node.type == shape.node and bool(operators) and operators <= shape.operators
