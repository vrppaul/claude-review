"""What the review finds on the lines a change added: the reader's usual remarks, made before the reader makes them.

A finding is derived from a take, never written by anyone: a detector reads
the take's files and says what its rules found where, and the review keeps
what stands on a line the change added. Whose rule found it is the first
part of the rule's id, so a detector added later never shares a rule with
another.
"""

import re
from enum import StrEnum, auto
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from claude_review.domain.models import FIRST_LINE, FilePath

# What stands between the source of a rule and its own name in its id
SOURCE_ENDS = "/"
# A rule's id: the source that runs it and its own name, each lower-case words joined by dashes
NAME_WORDS = r"[a-z0-9]+(-[a-z0-9]+)*"
RULE_ID = rf"^{NAME_WORDS}{re.escape(SOURCE_ENDS)}{NAME_WORDS}$"
RuleId = Annotated[str, Field(pattern=RULE_ID)]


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
    rule: RuleId
    path: FilePath
    # Numbered on the take's new side
    line: int = Field(ge=FIRST_LINE)
    message: str


class Detection(BaseModel):
    """What one rule found at one line of a file, as its detector says it: any line, added or not."""

    model_config = ConfigDict(frozen=True)

    rule: RuleId
    path: FilePath
    line: int = Field(ge=FIRST_LINE)
    message: str

    def found(self, fingerprint: str) -> Finding:
        """The detection as a finding of its take, known by its fingerprint."""
        return Finding(fingerprint=fingerprint, rule=self.rule, path=self.path, line=self.line, message=self.message)


class DetectorFailedError(Exception):
    """A detector could say nothing of the files it was handed: none of its findings is shown for the take."""


class FindingsFound(BaseModel):
    """What the detectors found on the lines a take added, in the order of its diff."""

    model_config = ConfigDict(frozen=True)

    findings: list[Finding]
    # The source of each detector that could say nothing of the take: none of its findings is among them
    failed: list[str]

    def read_in(self, take: int) -> TakeFindings:
        """What was found, as the findings of this take, read."""
        return TakeFindings(take=take, reading=FindingsReading.READ, findings=self.findings, failed=self.failed)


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
    failed: list[str]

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
