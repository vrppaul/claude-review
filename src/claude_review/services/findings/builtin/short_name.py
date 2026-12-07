"""The rule against a name too short to say what it holds, which sends its reader to look up what it is."""

from typing import override

from tree_sitter import Language, Query, QueryCursor

from claude_review.domain.models import FIRST_LINE
from claude_review.domain.rules import Rule, RuleChoice, RuleLanguage
from claude_review.services.code_names.languages import NAME_CAPTURE
from claude_review.services.code_names.reading import ReadCode
from claude_review.services.findings.builtin.syntax_rule import BUILTIN_SOURCE, RuleHit, SyntaxRule

# The rule's own name in its id, in every language it is written for
SHORT_NAME_NAME = "short-name"
SHORT_NAME_TITLE = "Short name"
SHORT_NAME_CATCHES = "A name of one or two characters, too short to say what it holds"
SHORT_NAME_SAYS = "`{name}` is too short to say what it holds"
# The fewest characters a name takes to say what it holds
SHORTEST_NAME = 3
# What may stand before a name to make it private or reactive, and is not counted in it
NAME_MARKS = "_#$"
# Names shorter than that which say it all the same, in any case and marked or not: words a name is made of, as
# `id`, `at` or `to` are
SHORT_WORDS = frozenset({"id", "ok", "at", "by", "to", "of", "on", "up", "go"})
# The name of a value thrown away, which says so by being nothing but the mark
THROWAWAY = "_"


class ShortName(SyntaxRule):
    """A name bound too short to say what it holds, a word of its own excepted."""

    def __init__(self, language: RuleLanguage, grammars: dict[Language, Query]) -> None:
        """Reads each grammar's names by its query of every name a file binds, each captured as `@name`."""
        self._rule = Rule(
            id=BUILTIN_SOURCE.id_of(language, SHORT_NAME_NAME),
            language=language,
            title=SHORT_NAME_TITLE,
            catches=SHORT_NAME_CATCHES,
            by_default=RuleChoice.SHOW,
        )
        self._grammars = grammars

    @property
    @override
    def rule(self) -> Rule:
        return self._rule

    @override
    def hits(self, code: ReadCode) -> list[RuleHit]:
        bound_names = self._grammars.get(code.grammar.language)
        if bound_names is None:
            return []
        # By where each stands: two patterns of the query may capture one name
        defined = {
            name.start_byte: name
            for _, captures in QueryCursor(bound_names).matches(code.root)
            for name in captures[NAME_CAPTURE]
        }
        return [
            RuleHit(
                rule=self._rule.id,
                line=name.start_point.row + FIRST_LINE,
                column=code.column_of(name),
                words=code.text_of(name),
                message=SHORT_NAME_SAYS.format(name=code.text_of(name)),
            )
            for _, name in sorted(defined.items())
            if _too_short(code.text_of(name))
        ]


def _too_short(name: str) -> bool:
    """Whether a name is too short to say what it holds."""
    bare = name.lstrip(NAME_MARKS)
    return name != THROWAWAY and bare.casefold() not in SHORT_WORDS and len(bare) < SHORTEST_NAME
