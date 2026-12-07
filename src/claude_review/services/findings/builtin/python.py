"""The rules the review brings for Python, each made with what it reads a Python file by."""

from tree_sitter import Query

from claude_review.domain.rules import RuleLanguage
from claude_review.services.code_names.languages import PYTHON_DEFINITIONS, PYTHON_FUNCTIONS, PYTHON_LANGUAGE
from claude_review.services.findings.builtin.nested_function import NamedFunctions, NestedFunction
from claude_review.services.findings.builtin.short_name import ShortName
from claude_review.services.findings.builtin.syntax_rule import SyntaxRule

PYTHON = RuleLanguage(id="python", name="Python")

PYTHON_NAMED_FUNCTIONS = "(function_definition name: (identifier) @name) @found"

# The names a file binds besides those the review looks a name up by: a loop's target, a comprehension's, and what a
# `with` or an `except` names. An import's are left out: a short one is the module's own convention
PYTHON_BOUND_NAMES = """
(for_statement left: [(identifier) @name (pattern_list (identifier) @name) (tuple_pattern (identifier) @name)])
(for_in_clause left: [(identifier) @name (pattern_list (identifier) @name) (tuple_pattern (identifier) @name)])
(as_pattern_target [(identifier) @name (tuple (identifier) @name)])
"""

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
]
