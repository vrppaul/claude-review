"""The rule against a function that only passes its call on: what it was given, and values fixed, handed to one call.

Such a function names nothing its call does not, unless its name says a
notion of its own, which the reader judges: the rule is off until chosen. A
function a decorator gives a role, a route or a command, is no such one, nor
a method handing its call to a part of its object, which is delegation.
"""

from typing import override

from pydantic import BaseModel, ConfigDict
from tree_sitter import Language, Node, Query, QueryCursor

from claude_review.domain.rules import Rule, RuleChoice, RuleLanguage
from claude_review.services.code_names.languages import NAME_CAPTURE
from claude_review.services.code_names.reading import ReadCode
from claude_review.services.findings.builtin.syntax_rule import (
    EXPRESSION_STATEMENT,
    FOUND_CAPTURE,
    NAME,
    PARAMETERS_CAPTURE,
    RETURN,
    Decorations,
    RuleHit,
    RuleWords,
    SyntaxRule,
    decorated,
)

PASS_THROUGH_WORDS = RuleWords(
    name="pass-through",
    title="Passes its call on",
    catches="A function that only calls another with what it was given and values fixed",
    by_default=RuleChoice.OFF,
    says="`{name}` only passes its call on",
)

# What a query of functions captures the one statement of a function's body as
STATEMENT_CAPTURE = "statement"
# The fields of a call that hold what it calls and what it hands over, and of a part, what it is read off
CALLEE_FIELD = "function"
ARGUMENTS_FIELD = "arguments"
PART_OF_FIELD = "object"
# A statement whose value is what the function does: a return, or an expression standing alone
DOING_STATEMENTS = frozenset({RETURN, EXPRESSION_STATEMENT})
# What Python calls to hand on to the class a method's class is made from
SUPER = "super"


class CallShapes(BaseModel):
    """How one grammar writes a function that passes its call on, by the types of its nodes."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    # Each function given a name whose body is one statement, captured as `@found`, with its name, its parameters and
    # that statement, or the expression an arrow function's body is
    functions: Query
    # The name each parameter binds, captured as `@name`, read in a function's parameters
    parameter_names: Query
    decorations: Decorations
    awaits: frozenset[str]
    calls: frozenset[str]
    # A part read off a value by a dot, the value being its `object`
    parts: frozenset[str]
    # What may stand at the root of what is called: a name, or the class a method is of
    callee_roots: frozenset[str]
    literals: frozenset[str]
    # What, inside a literal, makes it a value worked out: a string's interpolation
    interpolations: frozenset[str]
    # An argument that hands on the value it holds last: a keyword's, a spread's
    handing_on: frozenset[str]
    # What marks a parameter that declares a field of the object as well, which a constructor then does
    declaring: frozenset[str]
    # The name of the object a method is on: its parts are its state, neither given nor fixed, and a call to one of them
    # is delegation
    receivers: frozenset[str]


class PassThrough(SyntaxRule):
    """A function whose one statement calls another with only what it was given and values fixed."""

    def __init__(self, language: RuleLanguage, grammars: dict[Language, CallShapes]) -> None:
        self._rule = PASS_THROUGH_WORDS.rule_for(language)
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
            [function] = captures[FOUND_CAPTURE]
            [name] = captures[NAME_CAPTURE]
            [parameters] = captures[PARAMETERS_CAPTURE]
            [statement] = captures[STATEMENT_CAPTURE]
            if (
                not decorated(function, shapes.decorations)
                and not _declares_fields(parameters, shapes)
                and _passes_on(statement, _given(parameters, shapes, code), shapes, code)
            ):
                hits.append(RuleHit.of_name(self._rule.id, name, code, PASS_THROUGH_WORDS.says))
        return hits


def _declares_fields(parameters: Node, shapes: CallShapes) -> bool:
    """Whether any of a function's parameters declares a field of the object as well."""
    return any(
        marker.type in shapes.declaring for parameter in parameters.named_children for marker in parameter.children
    )


def _given(parameters: Node, shapes: CallShapes, code: ReadCode) -> frozenset[str]:
    """The names a function's parameters bind, its receiver's left out. An arrow function's one bare parameter is
    its parameters' node itself."""
    if parameters.type == NAME:
        return frozenset({code.text_of(parameters)})
    given = {
        code.text_of(name)
        for _, captures in QueryCursor(shapes.parameter_names).matches(parameters)
        for name in captures[NAME_CAPTURE]
    }
    return frozenset(given - shapes.receivers)


def _passes_on(statement: Node, given: frozenset[str], shapes: CallShapes, code: ReadCode) -> bool:
    """Whether a function's one statement, or the expression its body is, calls by a name only with what it was given
    and values fixed."""
    called = _done_by(statement, shapes)
    if called.type not in shapes.calls:
        return False
    callee = called.child_by_field_name(CALLEE_FIELD)
    arguments = called.child_by_field_name(ARGUMENTS_FIELD)
    return (
        callee is not None
        and arguments is not None
        and _called_by_a_name(callee, shapes, code)
        and all(_given_or_fixed(argument, given, shapes, code) for argument in arguments.named_children)
    )


def _done_by(statement: Node, shapes: CallShapes) -> Node:
    """What a statement does: the expression it returns or stands as, past an await; itself where it holds none."""
    done = statement
    for holding in (DOING_STATEMENTS, shapes.awaits):
        if done.type in holding and done.named_children:
            done = done.named_children[0]
    return done


def _called_by_a_name(callee: Node, shapes: CallShapes, code: ReadCode) -> bool:
    """Whether what is called is read off a name, the class a method is of, or what `super()` hands on to: never off
    the object a method is on, whose method hands the call to its own part, as delegation does."""
    root = _root_of(callee, shapes)
    if root.type in shapes.calls:
        made_by = root.child_by_field_name(CALLEE_FIELD)
        return made_by is not None and code.text_of(made_by) == SUPER
    return root.type in shapes.callee_roots and code.text_of(root) not in shapes.receivers


def _given_or_fixed(argument: Node, given: frozenset[str], shapes: CallShapes, code: ReadCode) -> bool:
    """Whether an argument is what the function was given, or a part of it, or a value fixed: a literal, a constant or a
    class, or a part of one."""
    if argument.type in shapes.handing_on:
        return _given_or_fixed(argument.named_children[-1], given, shapes, code)
    if argument.type in shapes.literals:
        return not any(child.type in shapes.interpolations for child in argument.named_children)
    root = _root_of(argument, shapes)
    if root.type != NAME:
        return False
    name = code.text_of(root)
    return name in given or _written_as_fixed(name)


def _root_of(node: Node, shapes: CallShapes) -> Node:
    """What a chain of parts is read off at its start, or the node itself where it is no part."""
    root = node
    while root.type in shapes.parts and (part_of := root.child_by_field_name(PART_OF_FIELD)) is not None:
        root = part_of
    return root


def _written_as_fixed(name: str) -> bool:
    """Whether a name is written as a constant's or a class's, capitalised: a value no call changes."""
    return name[:1].isupper()
