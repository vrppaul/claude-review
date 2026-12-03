"""Who last changed the lines a change stands among, and how those lines came to be.

A reader weighing a change asks why the code round it reads as it does: who
wrote a line, when, and what else came with it. The lines are those of the
review's base, before the change: the ones a removed line and a kept one
stand on alike.
"""

from pydantic import BaseModel, ConfigDict

from claude_review.domain.models import DiffHunk, EpochMillis, LineSpan


class Commit(BaseModel):
    """A commit as the reader is told of it: its id, who wrote it, when, and the line that sums it up."""

    model_config = ConfigDict(frozen=True)

    sha: str
    author: str
    at: EpochMillis
    summary: str


class BlameRun(BaseModel):
    """Lines of a file one after another that one commit changed last."""

    model_config = ConfigDict(frozen=True)

    lines: LineSpan
    commit: Commit


class FileBlame(BaseModel):
    """Who changed each line of a file last, its lines in runs by commit from its first on."""

    path: str
    runs: list[BlameRun]


class LinesChangeWritten(BaseModel):
    """A commit that changed some lines of a file, and what it did to them as git wrote it: a unified diff."""

    commit: Commit
    # Its message after the summary, its trailers left out: who else wrote it, and where, is not why
    body: str
    diff: str

    def read(self, hunks: list[DiffHunk]) -> LinesChange:
        """The change, what it did to the lines read into hunks."""
        return LinesChange(commit=self.commit, body=self.body, hunks=hunks)


class LinesChangesWritten(BaseModel):
    """The commits that changed some lines of a file, newest first, as far back as was asked, and how many more."""

    changes: list[LinesChangeWritten]
    older: int


class LinesChange(BaseModel):
    """A commit that changed some lines of a file, and what it did to them."""

    commit: Commit
    # Its message after the summary, its trailers left out
    body: str
    hunks: list[DiffHunk]


class LinesHistory(BaseModel):
    """How some lines of a file came to be: each commit that changed them, newest first, and how many older ones were
    left out."""

    path: str
    lines: LineSpan
    changes: list[LinesChange]
    older: int
