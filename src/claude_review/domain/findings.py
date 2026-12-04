"""What the review finds on the lines a change added: the reader's usual remarks, made before the reader makes them.

A finding is derived from a take, never written by anyone: a detector reads
the take's files and says what its rules found where, and the review keeps
what stands on a line the change added. A page is shown each finding as the
reader chose its rule's findings do: sent by itself, shown, or not at all.
"""

from enum import StrEnum, auto

from pydantic import BaseModel, ConfigDict, Field

from claude_review.domain.code_names import FIRST_COLUMN
from claude_review.domain.models import FIRST_LINE, FIRST_ROUND, FilePath
from claude_review.domain.rules import Rule, RuleChoice, RuleId, SourceId, choice_of


class FileToDetect(BaseModel):
    """A file of a take the change added lines to, as a detector reads it: whole, with the id of its content."""

    model_config = ConfigDict(frozen=True)

    path: FilePath
    object_id: str
    content: bytes


class Finding(BaseModel):
    """What one rule found on a line the change added, known by a fingerprint that holds while its line moves."""

    model_config = ConfigDict(frozen=True)

    fingerprint: str
    rule: Rule
    path: FilePath
    # Numbered on the take's new side
    line: int = Field(ge=FIRST_LINE)
    # The characters on the line before the words that break the rule
    column: int = Field(ge=FIRST_COLUMN)
    words: str
    message: str


class FindingShown(BaseModel):
    """A finding as a page is shown it: the finding, whether it goes with the reader's next round by itself, and the
    round it went with."""

    model_config = ConfigDict(frozen=True)

    finding: Finding
    goes: bool
    # None while no round has sent it
    sent_in_round: int | None = Field(ge=FIRST_ROUND)


class Detection(BaseModel):
    """What one rule found at one line of a file, as its detector says it: any line, added or not."""

    model_config = ConfigDict(frozen=True)

    rule: RuleId
    path: FilePath
    line: int = Field(ge=FIRST_LINE)
    # The characters on the line before the words that break the rule
    column: int = Field(ge=FIRST_COLUMN)
    words: str
    message: str


class DetectorFailedError(Exception):
    """A detector could say nothing of the files it was handed: none of its findings is shown for the take."""


class FindingsReading(StrEnum):
    """How far the findings of a take have got.

    DETECTING — its files are being read.
    READ — every detector that could has said what it found.
    UNREAD — its files could not be read: nothing can be said of them.
    """

    DETECTING = auto()
    READ = auto()
    UNREAD = auto()


class TakeFindings(BaseModel):
    """The findings on the lines one take added, in the order of its diff, and how far their reading got."""

    model_config = ConfigDict(frozen=True)

    take: int
    reading: FindingsReading
    findings: list[Finding]
    # The source of each detector that could say nothing of the take: none of its findings is among them
    failed: list[SourceId]

    @classmethod
    def detecting(cls, take: int) -> TakeFindings:
        """A take whose files are being read: nothing found yet."""
        return cls(take=take, reading=FindingsReading.DETECTING, findings=[], failed=[])

    @classmethod
    def unread(cls, take: int) -> TakeFindings:
        """A take whose files could not be read."""
        return cls(take=take, reading=FindingsReading.UNREAD, findings=[], failed=[])

    @classmethod
    def none_to_find(cls, take: int) -> TakeFindings:
        """A take of no repository's code: nothing in it is looked for, so nothing is found."""
        return cls(take=take, reading=FindingsReading.READ, findings=[], failed=[])

    def shown(self, chosen: dict[RuleId, RuleChoice], sent: dict[str, int]) -> FindingsShown:
        """The findings as a reader who made these choices is shown them, none of a rule they turned off.

        `sent` is the round that sent each finding, by its fingerprint. One its rule sends by itself goes with the
        next round, unless a round sent it already.
        """
        return FindingsShown(
            take=self.take,
            reading=self.reading,
            findings=[
                FindingShown(
                    finding=finding,
                    goes=choice is RuleChoice.SEND and finding.fingerprint not in sent,
                    sent_in_round=sent.get(finding.fingerprint),
                )
                for finding in self.findings
                if (choice := choice_of(finding.rule, chosen)) is not RuleChoice.OFF
            ],
            failed=self.failed,
        )


class FindingsShown(BaseModel):
    """The findings of a take as a page is shown them, in the order of its diff, and how far their reading got."""

    model_config = ConfigDict(frozen=True)

    take: int
    reading: FindingsReading
    findings: list[FindingShown]
    # The source of each detector that could say nothing of the take: none of its findings is among them
    failed: list[SourceId]

    @property
    def going(self) -> list[Finding]:
        """The findings that go with the reader's next round, in the order of the diff."""
        return [shown.finding for shown in self.findings if shown.goes]
