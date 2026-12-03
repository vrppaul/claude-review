"""What the page is told of who changed the lines a change stands among, and how a run of them came to be."""

from typing import Self

from claude_review.domain import line_history
from claude_review.domain.models import EpochMillis
from claude_review.presentation.schemas.base import Schema
from claude_review.presentation.schemas.content import DiffHunk


class Commit(Schema):
    """A commit as the reader is told of it: its whole id, who wrote it, when, and the line that sums it up."""

    sha: str
    author: str
    at: EpochMillis
    summary: str

    @classmethod
    def from_domain(cls, commit: line_history.Commit) -> Self:
        return cls(sha=commit.sha, author=commit.author, at=commit.at, summary=commit.summary)


class BlameRun(Schema):
    """Lines of a file one after another that one commit changed last, numbered as the review's base holds them."""

    first: int
    last: int
    commit: Commit

    @classmethod
    def from_domain(cls, run: line_history.BlameRun) -> Self:
        return cls(first=run.lines.first, last=run.lines.last, commit=Commit.from_domain(run.commit))


class BlameResponse(Schema):
    """Response for GET /api/blame — who changed each line of a file last, as the review's base holds it."""

    # Where the base holds the file: where it moved from, if the change moved it
    path: str
    # From the file's first line to its last, in runs by commit
    runs: list[BlameRun]

    @classmethod
    def from_domain(cls, blame: line_history.FileBlame) -> Self:
        return cls(path=blame.path, runs=[BlameRun.from_domain(run) for run in blame.runs])


class LinesChange(Schema):
    """A commit that changed some lines, and what it did to them."""

    commit: Commit
    # Its message after the summary, its trailers left out
    body: str
    hunks: list[DiffHunk]

    @classmethod
    def from_domain(cls, change: line_history.LinesChange) -> Self:
        return cls(
            commit=Commit.from_domain(change.commit),
            body=change.body,
            hunks=[DiffHunk.from_domain(hunk) for hunk in change.hunks],
        )


class LineHistoryResponse(Schema):
    """Response for GET /api/line-history — how some lines of a file came to be, newest change first."""

    # Where the base holds the file: where it moved from, if the change moved it
    path: str
    first: int
    last: int
    changes: list[LinesChange]
    # How many older changes were left out
    older: int

    @classmethod
    def from_domain(cls, history: line_history.LinesHistory) -> Self:
        return cls(
            path=history.path,
            first=history.lines.first,
            last=history.lines.last,
            changes=[LinesChange.from_domain(change) for change in history.changes],
            older=history.older,
        )
