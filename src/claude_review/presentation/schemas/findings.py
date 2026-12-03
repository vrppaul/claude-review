"""What the page is told of the findings on the lines the take on screen added, and of the rules they are found by."""

from typing import Self

from pydantic import ConfigDict

from claude_review.domain import findings, rules
from claude_review.domain.findings import FindingsReading
from claude_review.domain.rules import RuleChoice, RuleId
from claude_review.presentation.schemas.base import Schema


class Finding(Schema):
    """What one rule found on a line the change added, what the finding is known by across takes, and whether its rule
    sends it with the reader's round by itself."""

    fingerprint: str
    # Whose rule and which: `builtin/nested-function`
    rule: str
    # The rule's name: "Function inside a function"
    title: str
    path: str
    # Numbered on the take's new side
    line: int
    # The characters on the line before the words that break the rule, and those words
    column: int
    words: str
    message: str
    sends: bool

    @classmethod
    def from_domain(cls, shown: findings.FindingShown) -> Self:
        finding = shown.finding
        return cls(
            fingerprint=finding.fingerprint,
            rule=finding.rule.id,
            title=finding.rule.title,
            path=finding.path,
            line=finding.line,
            column=finding.column,
            words=finding.words,
            message=finding.message,
            sends=shown.sends,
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
    # The detector that runs it: `builtin`
    source: str
    title: str
    # What it catches, in a line
    catches: str
    choice: RuleChoice

    @classmethod
    def from_domain(cls, standing: rules.RuleStanding) -> Self:
        return cls(
            id=standing.rule.id,
            source=standing.rule.source,
            title=standing.rule.title,
            catches=standing.rule.catches,
            choice=standing.choice,
        )


class RulesStanding(Schema):
    """Response for GET and PUT /api/rules — every rule the review's detectors run, in the order they list them, and
    what each one's findings do for the reader now. A review of files or of a conversation runs none."""

    rules: list[RuleStanding]

    @classmethod
    def from_domain(cls, standing: list[rules.RuleStanding]) -> Self:
        return cls(rules=[RuleStanding.from_domain(rule_standing) for rule_standing in standing])


class RuleChoiceRequest(Schema):
    """Request body for PUT /api/rules — what the reader chose a rule's findings do, in every review."""

    model_config = ConfigDict(extra="forbid")

    rule: RuleId
    choice: RuleChoice
