"""What the page is told of the findings on the lines the take on screen added: what the review's detectors found."""

from typing import Self

from claude_review.domain import findings
from claude_review.domain.findings import FindingsReading
from claude_review.presentation.schemas.base import Schema


class Finding(Schema):
    """What one rule found on a line the change added, and what the finding is known by across takes."""

    fingerprint: str
    # Whose rule and which: `builtin/nested-function`
    rule: str
    path: str
    # Numbered on the take's new side
    line: int
    message: str

    @classmethod
    def from_domain(cls, finding: findings.Finding) -> Self:
        return cls(
            fingerprint=finding.fingerprint,
            rule=finding.rule,
            path=finding.path,
            line=finding.line,
            message=finding.message,
        )


class TakeFindings(Schema):
    """Response for GET /api/findings — the findings on the lines one take added, and how far their reading got.

    The take is the one `GET /api/diff` names: a page draws them on the take they are of, and on no other.
    """

    take: int
    reading: FindingsReading
    # In the order of the review's own diff, file by file and line by line
    findings: list[Finding]
    # The source of each detector that could say nothing of the take: none of its findings is among them
    failed: list[str]

    @classmethod
    def from_domain(cls, found: findings.TakeFindings) -> Self:
        return cls(
            take=found.take,
            reading=found.reading,
            findings=[Finding.from_domain(finding) for finding in found.findings],
            failed=found.failed,
        )
