"""The rules the review brings for Python, each made with what it reads a Python file by."""

from tree_sitter import Query

from claude_review.domain.rules import RuleChoice, RuleLanguage
from claude_review.services.code_names.languages import (
    PYTHON_DEFINITIONS,
    PYTHON_FUNCTIONS,
    PYTHON_LANGUAGE,
    PYTHON_WRAPPERS,
)
from claude_review.services.findings.builtin.nested_function import NamedFunctions, NestedFunction
from claude_review.services.findings.builtin.none_guard import GuardShapes, NoneGuard, OperatorShape
from claude_review.services.findings.builtin.pass_through import CallShapes, PassThrough
from claude_review.services.findings.builtin.short_name import ShortName
from claude_review.services.findings.builtin.syntax_rule import RuleWords, SyntaxRule

PYTHON = RuleLanguage(id="python", name="Python")

PYTHON_NAMED_FUNCTIONS = "(function_definition name: (identifier) @name) @found"

# The names a file binds besides those the review looks a name up by: a loop's target, a comprehension's, and what a
# `with` or an `except` names. An import's are left out: a short one is the module's own convention
PYTHON_BOUND_NAMES = """
(for_statement left: [(identifier) @name (pattern_list (identifier) @name) (tuple_pattern (identifier) @name)])
(for_in_clause left: [(identifier) @name (pattern_list (identifier) @name) (tuple_pattern (identifier) @name)])
(as_pattern_target [(identifier) @name (tuple (identifier) @name)])
"""

# A function whose body is one statement, after a docstring or none
PYTHON_ONE_STATEMENT_FUNCTIONS = """
(function_definition name: (identifier) @name parameters: (parameters) @parameters
  body: (block . (_) @statement .)) @found
(function_definition name: (identifier) @name parameters: (parameters) @parameters
  body: (block . (expression_statement (string)) . (_) @statement .)) @found
"""

PYTHON_FUNCTIONS_WITH_BODIES = "(function_definition parameters: (parameters) @parameters body: (block) @body) @found"

# A type that admits None: a union with it, or `Optional`
PYTHON_TYPE_OF_NONE = """(type [
  (binary_operator left: (none))
  (binary_operator right: (none))
  (generic_type (identifier) @optional (#eq? @optional "Optional"))])"""

# A parameter typed so, or given None by default
PYTHON_MAY_BE_NONE = f"""
(typed_parameter (identifier) @name type: {PYTHON_TYPE_OF_NONE})
(typed_default_parameter name: (identifier) @name type: {PYTHON_TYPE_OF_NONE})
(default_parameter name: (identifier) @name value: (none))
"""

PYTHON_NONE_GUARD_WORDS = RuleWords(
    name="none-guard",
    title="Returns when given None",
    catches="A parameter that may be None only for the function to return at once: its callers should check it",
    by_default=RuleChoice.OFF,
)
PYTHON_NONE_GUARD_SAYS = "`{name}` may be None only for the function to return at once: let its callers check it"

PYTHON_RULES: list[SyntaxRule] = [
    NestedFunction(
        PYTHON,
        {
            PYTHON_LANGUAGE: NamedFunctions(
                named=Query(PYTHON_LANGUAGE, PYTHON_NAMED_FUNCTIONS), functions=PYTHON_FUNCTIONS
            )
        },
    ),
    ShortName(PYTHON, {PYTHON_LANGUAGE: Query(PYTHON_LANGUAGE, PYTHON_DEFINITIONS + PYTHON_BOUND_NAMES)}),
    PassThrough(
        PYTHON,
        {
            PYTHON_LANGUAGE: CallShapes(
                functions=Query(PYTHON_LANGUAGE, PYTHON_ONE_STATEMENT_FUNCTIONS),
                decorated_in=PYTHON_WRAPPERS,
                decorators=frozenset(),
                statements=frozenset({"return_statement", "expression_statement"}),
                awaits=frozenset({"await"}),
                calls=frozenset({"call"}),
                parts=frozenset({"attribute"}),
                callee_roots=frozenset({"identifier"}),
                names=frozenset({"identifier"}),
                literals=frozenset({"string", "integer", "float", "true", "false", "none"}),
                interpolations=frozenset({"interpolation"}),
                handing_on=frozenset({"keyword_argument", "list_splat", "dictionary_splat"}),
                types=frozenset({"type"}),
                receivers=frozenset({"self"}),
            )
        },
    ),
    NoneGuard(
        PYTHON,
        PYTHON_NONE_GUARD_WORDS,
        PYTHON_NONE_GUARD_SAYS,
        {
            PYTHON_LANGUAGE: GuardShapes(
                functions=Query(PYTHON_LANGUAGE, PYTHON_FUNCTIONS_WITH_BODIES),
                may_be_nothing=Query(PYTHON_LANGUAGE, PYTHON_MAY_BE_NONE),
                block="block",
                nothing=frozenset({"none"}),
                either=OperatorShape(node="boolean_operator", operators=frozenset({"or"})),
                negation=OperatorShape(node="not_operator", operators=frozenset({"not"})),
                equal=OperatorShape(node="comparison_operator", operators=frozenset({"is", "=="})),
            )
        },
    ),
]
