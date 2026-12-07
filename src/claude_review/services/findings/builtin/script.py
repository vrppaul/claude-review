"""The rules the review brings for JavaScript and TypeScript, one language to the reader: each made with what it reads
a file of each of their grammars by. A Svelte component's scripts are read as TypeScript."""

from tree_sitter import Query

from claude_review.domain.rules import RuleLanguage
from claude_review.services.code_names.languages import (
    DESTRUCTURED_NAMES,
    JAVASCRIPT_DEFINITIONS,
    JAVASCRIPT_LANGUAGE,
    SCRIPT_FUNCTIONS,
    TSX_LANGUAGE,
    TYPESCRIPT_DEFINITIONS,
    TYPESCRIPT_LANGUAGE,
)
from claude_review.services.findings.builtin.nested_function import NamedFunctions, NestedFunction
from claude_review.services.findings.builtin.short_name import ShortName
from claude_review.services.findings.builtin.syntax_rule import SyntaxRule

SCRIPT = RuleLanguage(id="script", name="JavaScript and TypeScript")

# A function declared, and one of statements written as a value and given a name by a declaration. One handed to a
# call has no name, and an arrow function of one expression is a lambda, named only to be handed on
SCRIPT_NAMED_FUNCTIONS = """
(function_declaration name: (identifier) @name) @found
(generator_function_declaration name: (identifier) @name) @found
(variable_declarator
  name: (identifier) @name
  value: [(arrow_function body: (statement_block)) (function_expression) (generator_function)]) @found
"""

# The names a file binds besides those the review looks a name up by: a loop's target and a catch's. An import's are
# left out: a short one is the module's own convention
SCRIPT_BOUND_NAMES = f"""
(for_in_statement left: [(identifier) @name {DESTRUCTURED_NAMES}])
(catch_clause parameter: (identifier) @name)
"""

SCRIPT_GRAMMARS = (JAVASCRIPT_LANGUAGE, TYPESCRIPT_LANGUAGE, TSX_LANGUAGE)

SCRIPT_RULES: list[SyntaxRule] = [
    NestedFunction(
        SCRIPT,
        {
            grammar: NamedFunctions(named=Query(grammar, SCRIPT_NAMED_FUNCTIONS), functions=SCRIPT_FUNCTIONS)
            for grammar in SCRIPT_GRAMMARS
        },
    ),
    ShortName(
        SCRIPT,
        {
            JAVASCRIPT_LANGUAGE: Query(JAVASCRIPT_LANGUAGE, JAVASCRIPT_DEFINITIONS + SCRIPT_BOUND_NAMES),
            **{
                grammar: Query(grammar, TYPESCRIPT_DEFINITIONS + SCRIPT_BOUND_NAMES)
                for grammar in (TYPESCRIPT_LANGUAGE, TSX_LANGUAGE)
            },
        },
    ),
]
