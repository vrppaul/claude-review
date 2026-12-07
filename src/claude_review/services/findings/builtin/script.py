"""The rules the review brings for JavaScript and TypeScript, one language to the reader: each made with what it reads
a file of each of their grammars by. A Svelte component's scripts are read as TypeScript."""

from tree_sitter import Query

from claude_review.domain.rules import RuleChoice, RuleLanguage
from claude_review.services.code_names.languages import (
    DESTRUCTURED_NAMES,
    JAVASCRIPT_DEFINITIONS,
    JAVASCRIPT_LANGUAGE,
    SCRIPT_FUNCTIONS,
    TSX_LANGUAGE,
    TYPESCRIPT_DEFINITIONS,
    TYPESCRIPT_LANGUAGE,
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

# A function given a name whose body is one statement, or an arrow function's one expression it calls
SCRIPT_ONE_STATEMENT_FUNCTIONS = """
[(function_declaration name: (identifier) @name parameters: (formal_parameters) @parameters
   body: (statement_block . (_) @statement .))
 (method_definition name: (_) @name parameters: (formal_parameters) @parameters
   body: (statement_block . (_) @statement .))] @found
(variable_declarator name: (identifier) @name
  value: [(arrow_function parameters: (formal_parameters) @parameters body: (statement_block . (_) @statement .))
          (function_expression parameters: (formal_parameters) @parameters body: (statement_block . (_) @statement .))
          (arrow_function parameters: (formal_parameters) @parameters
            body: [(call_expression) (await_expression)] @statement)
          (arrow_function parameter: (identifier) @parameters
            body: [(call_expression) (await_expression)] @statement)]) @found
"""

SCRIPT_FUNCTIONS_WITH_BODIES = """
[(function_declaration parameters: (formal_parameters) @parameters body: (statement_block) @body)
 (generator_function_declaration parameters: (formal_parameters) @parameters body: (statement_block) @body)
 (function_expression parameters: (formal_parameters) @parameters body: (statement_block) @body)
 (arrow_function parameters: (formal_parameters) @parameters body: (statement_block) @body)
 (method_definition parameters: (formal_parameters) @parameters body: (statement_block) @body)] @found
"""

# A parameter that may be null or undefined: in JavaScript one given either by default; in TypeScript one by its type,
# which the rule reads for either, one given either by default, or one optional
SCRIPT_MAY_BE_NULL = {
    JAVASCRIPT_LANGUAGE: "(assignment_pattern left: (identifier) @name right: [(null) (undefined)])",
    **dict.fromkeys(
        (TYPESCRIPT_LANGUAGE, TSX_LANGUAGE),
        """
(required_parameter pattern: (identifier) @name type: (type_annotation) @type)
(required_parameter pattern: (identifier) @name value: [(null) (undefined)])
(optional_parameter pattern: (identifier) @name)
""",
    ),
}

# The name each parameter binds, whatever its type or default; one destructured binds none the function hands on whole
SCRIPT_PARAMETER_NAMES = {
    JAVASCRIPT_LANGUAGE: """
(formal_parameters (identifier) @name)
(assignment_pattern left: (identifier) @name)
(rest_pattern (identifier) @name)
""",
    **dict.fromkeys(
        (TYPESCRIPT_LANGUAGE, TSX_LANGUAGE),
        """
[(required_parameter pattern: (identifier) @name) (optional_parameter pattern: (identifier) @name)]
(rest_pattern (identifier) @name)
""",
    ),
}

SCRIPT_NULL_GUARD_WORDS = RuleWords(
    name="null-guard",
    title="Returns when given null",
    catches=(
        "A parameter that may be null or undefined only for the function to return at once: its callers should check it"
    ),
    by_default=RuleChoice.OFF,
    says="`{name}` may be null only for the function to return at once: let its callers check it",
)
SCRIPT_DECORATIONS = Decorations(decorated_in=frozenset(), decorators=frozenset({"decorator"}))

SCRIPT_RULES: list[SyntaxRule] = [
    NestedFunction(
        SCRIPT,
        NESTED_FUNCTION_WORDS,
        {
            grammar: NamedFunctions(named=Query(grammar, SCRIPT_NAMED_FUNCTIONS), functions=SCRIPT_FUNCTIONS)
            for grammar in SCRIPT_GRAMMARS
        },
    ),
    ShortName(
        SCRIPT,
        SHORT_NAME_WORDS,
        {
            JAVASCRIPT_LANGUAGE: Query(JAVASCRIPT_LANGUAGE, JAVASCRIPT_DEFINITIONS + SCRIPT_BOUND_NAMES),
            **{
                grammar: Query(grammar, TYPESCRIPT_DEFINITIONS + SCRIPT_BOUND_NAMES)
                for grammar in (TYPESCRIPT_LANGUAGE, TSX_LANGUAGE)
            },
        },
    ),
    PassThrough(
        SCRIPT,
        PASS_THROUGH_WORDS,
        {
            grammar: CallShapes(
                functions=Query(grammar, SCRIPT_ONE_STATEMENT_FUNCTIONS),
                parameter_names=Query(grammar, SCRIPT_PARAMETER_NAMES[grammar]),
                decorations=SCRIPT_DECORATIONS,
                awaits=frozenset({"await_expression"}),
                calls=frozenset({"call_expression"}),
                parts=frozenset({"member_expression"}),
                callee_roots=frozenset({"identifier", "this", "super"}),
                literals=frozenset({"string", "template_string", "number", "true", "false", "null", "undefined"}),
                interpolations=frozenset({"template_substitution"}),
                handing_on=frozenset({"spread_element"}),
                # A modifier of access or of overriding, or `readonly`, makes a constructor's parameter a field too
                declaring=frozenset({"accessibility_modifier", "override_modifier", "readonly"}),
                receivers=frozenset({"this"}),
            )
            for grammar in SCRIPT_GRAMMARS
        },
    ),
    NoneGuard(
        SCRIPT,
        SCRIPT_NULL_GUARD_WORDS,
        {
            grammar: GuardShapes(
                functions=Query(grammar, SCRIPT_FUNCTIONS_WITH_BODIES),
                may_be_nothing=Query(grammar, SCRIPT_MAY_BE_NULL[grammar]),
                decorations=SCRIPT_DECORATIONS,
                unions=frozenset({"type_annotation", "union_type", "parenthesized_type", "literal_type"}),
                generics=frozenset(),
                optional_generics=frozenset(),
                union_generics=frozenset(),
                block="statement_block",
                nothing=frozenset({"null", "undefined"}),
                either=OperatorShape(node="binary_expression", operators=frozenset({"||"})),
                negation=OperatorShape(node="unary_expression", operators=frozenset({"!"})),
                equal=OperatorShape(node="binary_expression", operators=frozenset({"===", "=="})),
            )
            for grammar in SCRIPT_GRAMMARS
        },
    ),
]
