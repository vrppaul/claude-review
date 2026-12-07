"""The rule against a parameter that may be nothing only for the function to return at once when it is.

Whether to call the function at all is then its callers' to decide: they
check, and the parameter takes only a value. A check at the head of the
body that only returns is such a guard, however many stand there.
"""

from typing import override

from pydantic import BaseModel, ConfigDict
from tree_sitter import Node, Query, QueryCursor

from claude_review.services.code_names.languages import NAME_CAPTURE
from claude_review.services.code_names.reading import ReadCode
from claude_review.services.findings.builtin.syntax_rule import (
    COMMENT,
    EXPRESSION_STATEMENT,
    FOUND_CAPTURE,
    NAME,
    PARAMETERS_CAPTURE,
    RETURN,
    Decorations,
    GrammarRule,
    RuleHit,
    decorated,
)

# What a query of functions captures a function's body as, and one of parameters a parameter's type
BODY_CAPTURE = "body"
TYPE_CAPTURE = "type"
# What stands between a generic's module and its own name: `typing.Optional`
DOT = "."
# The fields of a branch that hold what it asks, what it does then, and what it does else
CONDITION_FIELD = "condition"
CONSEQUENCE_FIELD = "consequence"
ALTERNATIVE_FIELD = "alternative"
# Node types every grammar here writes alike besides those of every rule: a branch, a string, and an expression in
# parentheses
BRANCH = "if_statement"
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
    # Each parameter that may be nothing by its type or by default, its name captured as `@name`, and its type as
    # `@type` where only the type says it, read in a function's parameters
    may_be_nothing: Query
    # A function with a decorator is tied to more than its callers, who cannot change its parameters alone
    decorations: Decorations
    # What a type is made of others by: a union, the parentheses round one, the wrappers of a type
    unions: frozenset[str]
    # A generic type, by the name after its head's last dot: one that admits nothing, and one that is a union
    generics: frozenset[str]
    optional_generics: frozenset[str]
    union_generics: frozenset[str]
    block: str
    nothing: frozenset[str]
    either: OperatorShape
    negation: OperatorShape
    # A comparison that holds when its sides are equal: `is` or `==`, never `is not`
    equal: OperatorShape


class NoneGuard(GrammarRule[GuardShapes]):
    """A parameter that may be nothing, which a guard at the head of the function only returns on when it is. Its
    words are each language's, which names nothing its own way: None, null."""

    @override
    def _hits_by(self, code: ReadCode, shapes: GuardShapes) -> list[RuleHit]:
        hits = []
        for _, captures in QueryCursor(shapes.functions).matches(code.root):
            [function] = captures[FOUND_CAPTURE]
            [parameters] = captures[PARAMETERS_CAPTURE]
            [body] = captures[BODY_CAPTURE]
            if decorated(function, shapes.decorations):
                continue
            guarded = _guarded(body, shapes, code)
            hits.extend(
                self._hit_at(name, code)
                for name in _may_be_nothing(parameters, shapes, code)
                if code.text_of(name) in guarded
            )
        return hits


def _may_be_nothing(parameters: Node, shapes: GuardShapes, code: ReadCode) -> list[Node]:
    """The name of each of a function's parameters that may be nothing, once and in the order written: by default, or
    by a type that admits it."""
    names = {
        name.start_byte: name
        for _, captures in QueryCursor(shapes.may_be_nothing).matches(parameters)
        for name in captures[NAME_CAPTURE]
        if all(_admits_nothing(written, shapes, code) for written in captures.get(TYPE_CAPTURE, []))
    }
    return [name for _, name in sorted(names.items())]


def _admits_nothing(written: Node, shapes: GuardShapes, code: ReadCode) -> bool:
    """Whether a type admits nothing: is it, holds it in a union however deep, or is a generic that admits it."""
    if written.type in shapes.nothing:
        return True
    if written.type in shapes.unions:
        return any(_admits_nothing(part, shapes, code) for part in written.named_children)
    if written.type not in shapes.generics:
        return False
    [head, *parameters] = written.named_children
    generic = code.text_of(head).rsplit(DOT, 1)[-1]
    if generic in shapes.optional_generics:
        return True
    return generic in shapes.union_generics and any(_admits_nothing(part, shapes, code) for part in parameters)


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
