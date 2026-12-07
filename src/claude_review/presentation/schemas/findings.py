"""What the page is told of the findings on the lines the take on screen added, and of the rules they are found by."""

from typing import Self

from pydantic import ConfigDict, StrictBool

from claude_review.domain import findings, rules
from claude_review.domain.findings import FindingChoice, FindingsReading
from claude_review.domain.rules import RuleChoice, RuleId
from claude_review.presentation.schemas.base import Schema


class Finding(Schema):
    """What one rule found on a line the change added, what the finding is known by across takes, whether it goes with
    the reader's next round, what the reader and its rule say of it, and the round it went with."""

    fingerprint: str
    # Whose rule, for which language, and which: `builtin/python/nested-function`
    rule: str
    # The name of the language the rule is written for: "Python"
    language: str
    # The rule's name: "Function inside a function"
    title: str
    path: str
    # Numbered on the take's new side
    line: int
    # The characters on the line before the words that break the rule, and those words
    column: int
    words: str
    message: str
    # As the reader chose, or as its rule says while they chose nothing; never once a round sent it
    goes: bool
    # Its rule sends its findings with the round by itself
    rule_sends: bool
    # The reader called it not useful: it goes with no round, and the page draws it on no line
    not_useful: bool
    # None while no round has sent it
    sent_in_round: int | None

    @classmethod
    def from_domain(cls, shown: findings.FindingShown) -> Self:
        finding = shown.finding
        return cls(
            fingerprint=finding.fingerprint,
            rule=finding.rule.id,
            language=finding.rule.language.name,
            title=finding.rule.title,
            path=finding.path,
            line=finding.line,
            column=finding.column,
            words=finding.words,
            message=finding.message,
            goes=shown.goes,
            rule_sends=shown.rule_sends,
            not_useful=shown.not_useful,
            sent_in_round=shown.sent_in_round,
        )


class TakeFindings(Schema):
    """Response for GET /api/findings — the findings on the lines one take added, as the reader chose each rule's
    findings do, and how far their reading got.

    The take is the one `GET /api/diff` names: a page draws them on the take they are of, and on no other. None of a
    rule the reader turned off is among them.
    """

    take: int
    reading: FindingsReading
    # In the order of the review's own diff, file by file and line by line
    findings: list[Finding]
    # The source of each detector that could say nothing of the take: none of its findings is among them
    failed: list[str]

    @classmethod
    def from_domain(cls, found: findings.FindingsShown) -> Self:
        return cls(
            take=found.take,
            reading=found.reading,
            findings=[Finding.from_domain(shown) for shown in found.findings],
            failed=found.failed,
        )


class RuleStanding(Schema):
    """A rule the review's detectors run, and what its findings do for the reader now."""

    id: str
    title: str
    # What it catches, in a line
    catches: str
    choice: RuleChoice

    @classmethod
    def from_domain(cls, standing: rules.RuleStanding) -> Self:
        return cls(
            id=standing.rule.id,
            title=standing.rule.title,
            catches=standing.rule.catches,
            choice=standing.choice,
        )


class SourceStanding(Schema):
    """A detector of the review, and every rule it runs for one language, with what its findings do for the reader
    now."""

    # What each of its rules' ids begins with: `builtin`
    id: str
    # What the reader knows it by: `Built in`
    name: str
    rules: list[RuleStanding]

    @classmethod
    def from_domain(cls, standing: rules.SourceStanding) -> Self:
        return cls(
            id=standing.source.id,
            name=standing.source.name,
            rules=[RuleStanding.from_domain(rule_standing) for rule_standing in standing.rules],
        )


class LanguageStanding(Schema):
    """A language rules are written for, and each of the review's detectors that runs rules for it, in the order they
    are listed, with those rules."""

    # What each of its rules' ids names after the source: `python`
    id: str
    # What the reader knows it by: `Python`
    name: str
    sources: list[SourceStanding]

    @classmethod
    def from_domain(cls, standing: rules.LanguageStanding) -> Self:
        return cls(
            id=standing.language.id,
            name=standing.language.name,
            sources=[SourceStanding.from_domain(source_standing) for source_standing in standing.sources],
        )


class RulesStanding(Schema):
    """Response for GET and PUT /api/rules — every rule the review's detectors run, by the language it is written for,
    the languages in the order of their names, with what each one's findings do for the reader now. A review of files
    or of a conversation runs none."""

    languages: list[LanguageStanding]

    @classmethod
    def from_domain(cls, standing: list[rules.LanguageStanding]) -> Self:
        return cls(languages=[LanguageStanding.from_domain(language_standing) for language_standing in standing])


class RuleChoiceRequest(Schema):
    """Request body for PUT /api/rules — what the reader chose a rule's findings do, in every review."""

    model_config = ConfigDict(extra="forbid")

    rule: RuleId
    choice: RuleChoice


class FindingGoesRequest(Schema):
    """Request body for PUT /api/findings/{fingerprint}/goes — whether the reader chose to send a finding with their
    next round, whatever its rule says."""

    model_config = ConfigDict(extra="forbid")

    goes: StrictBool

    def to_domain(self) -> FindingChoice:
        """The reader's choice, as the review keeps it."""
        return FindingChoice.SEND if self.goes else FindingChoice.KEEP_BACK


class FindingNotUsefulRequest(Schema):
    """Request body for PUT /api/findings/{fingerprint}/not-useful — whether the reader called a finding not useful in
    this review, or took that back."""

    model_config = ConfigDict(extra="forbid")

    not_useful: StrictBool
