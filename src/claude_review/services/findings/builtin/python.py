"""The rules the review brings for Python, each made with what it reads a Python file by."""

from tree_sitter import Query

from claude_review.domain.rules import RuleChoice, RuleLanguage
from claude_review.services.code_names.languages import (
    PYTHON_DEFINITIONS,
    PYTHON_FUNCTIONS,
    PYTHON_LANGUAGE,
    PYTHON_WRAPPERS,
)
from claude_review.services.findings.builtin.nested_function import (
    NESTED_FUNCTION_WORDS,
    NamedFunctions,
    NestedFunction,
)
from claude_review.services.findings.builtin.none_guard import GuardShapes, NoneGuard, OperatorShape
from claude_review.services.findings.builtin.pass_through import PASS_THROUGH_WORDS, CallShapes, PassThrough
from claude_review.services.findings.builtin.short_name import SHORT_NAME_WORDS, ShortName
from claude_review.services.findings.builtin.syntax_rule import Decorations, RuleWords, SyntaxRule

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

# The name each parameter binds, whatever its type or default
PYTHON_PARAMETER_NAMES = """
(parameters (identifier) @name)
(typed_parameter . (identifier) @name)
[(default_parameter name: (identifier) @name) (typed_default_parameter name: (identifier) @name)]
[(list_splat_pattern (identifier) @name) (dictionary_splat_pattern (identifier) @name)]
"""

# A parameter by its type, which the rule reads for None, or given None by default
PYTHON_MAY_BE_NONE = """
(typed_parameter . (identifier) @name type: (type) @type)
(typed_default_parameter name: (identifier) @name type: (type) @type)
[(default_parameter name: (identifier) @name value: (none))
 (typed_default_parameter name: (identifier) @name value: (none))]
"""

PYTHON_NONE_GUARD_WORDS = RuleWords(
    name="none-guard",
    title="Returns when given None",
    catches="A parameter that may be None only for the function to return at once: its callers should check it",
    by_default=RuleChoice.OFF,
    says="`{name}` may be None only for the function to return at once: let its callers check it",
)
PYTHON_DECORATIONS = Decorations(decorated_in=PYTHON_WRAPPERS, decorators=frozenset())

PYTHON_RULES: list[SyntaxRule] = [
    NestedFunction(
        PYTHON,
        NESTED_FUNCTION_WORDS,
        {
            PYTHON_LANGUAGE: NamedFunctions(
                named=Query(PYTHON_LANGUAGE, PYTHON_NAMED_FUNCTIONS), functions=PYTHON_FUNCTIONS
            )
        },
    ),
    ShortName(
        PYTHON,
        SHORT_NAME_WORDS,
        {PYTHON_LANGUAGE: Query(PYTHON_LANGUAGE, PYTHON_DEFINITIONS + PYTHON_BOUND_NAMES)},
    ),
    PassThrough(
        PYTHON,
        PASS_THROUGH_WORDS,
        {
            PYTHON_LANGUAGE: CallShapes(
                functions=Query(PYTHON_LANGUAGE, PYTHON_ONE_STATEMENT_FUNCTIONS),
                parameter_names=Query(PYTHON_LANGUAGE, PYTHON_PARAMETER_NAMES),
                decorations=PYTHON_DECORATIONS,
                awaits=frozenset({"await"}),
                calls=frozenset({"call"}),
                parts=frozenset({"attribute"}),
                callee_roots=frozenset({"identifier"}),
                literals=frozenset({"string", "integer", "float", "true", "false", "none"}),
                interpolations=frozenset({"interpolation"}),
                handing_on=frozenset({"keyword_argument", "list_splat", "dictionary_splat"}),
                declaring=frozenset(),
                receivers=frozenset({"self"}),
            )
        },
    ),
    NoneGuard(
        PYTHON,
        PYTHON_NONE_GUARD_WORDS,
        {
            PYTHON_LANGUAGE: GuardShapes(
                functions=Query(PYTHON_LANGUAGE, PYTHON_FUNCTIONS_WITH_BODIES),
                may_be_nothing=Query(PYTHON_LANGUAGE, PYTHON_MAY_BE_NONE),
                decorations=PYTHON_DECORATIONS,
                unions=frozenset({"type", "binary_operator", "parenthesized_expression", "type_parameter"}),
                generics=frozenset({"generic_type", "subscript"}),
                optional_generics=frozenset({"Optional"}),
                union_generics=frozenset({"Union"}),
                block="block",
                nothing=frozenset({"none"}),
                either=OperatorShape(node="boolean_operator", operators=frozenset({"or"})),
                negation=OperatorShape(node="not_operator", operators=frozenset({"not"})),
                equal=OperatorShape(node="comparison_operator", operators=frozenset({"is", "=="})),
            )
        },
    ),
]
