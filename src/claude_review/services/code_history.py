"""Who last changed the lines of a repository's files, and how those lines came to be, each read from git once.

What git says of a commit's lines never changes, so a blame or a history is
kept by the commit and the lines it was asked of: a reader who shows a
file's blame again, or opens a run's history twice, waits on git once.
"""

import time
from pathlib import Path

import structlog
from pydantic import BaseModel, ConfigDict

from claude_review.domain.exceptions import LineRangeError
from claude_review.domain.interfaces import HistoryRead
from claude_review.domain.line_history import FileBlame, LinesHistory
from claude_review.domain.models import FIRST_LINE, DiffHunk, LineSpan, runs_backwards
from claude_review.services.code_names.timing import milliseconds_between
from claude_review.services.unified_diff import parse_unified_diff

log = structlog.get_logger()

# How many commits a history of lines goes back: past what a reader steps through one by one, and few enough for
# what each did to those lines to come in one answer
HISTORY_DEPTH = 30


class BlameAsked(BaseModel):
    """What decides a blame: the commit it is of, and the file's path there."""

    model_config = ConfigDict(frozen=True)

    revision: str
    path: str


class HistoryAsked(BaseModel):
    """What decides a history of lines: the commit it goes back from, the file's path there, and its lines."""

    model_config = ConfigDict(frozen=True)

    revision: str
    path: str
    lines: LineSpan


class CodeHistory:
    """Reads who changed the lines of one repository's files, and how they came to be, keeping each answer."""

    def __init__(self, repository: HistoryRead, root: Path) -> None:
        self._repository = repository
        self._root = root
        self._blames: dict[BlameAsked, FileBlame] = {}
        self._histories: dict[HistoryAsked, LinesHistory] = {}

    async def blame(self, revision: str, path: str) -> FileBlame:
        """Who changed each line of a file last, as the commit holds it.

        Raises:
            GitError: if git cannot say it.
        """
        asked = BlameAsked(revision=revision, path=path)
        kept = self._blames.get(asked)
        if kept is not None:
            return kept
        started = time.perf_counter()
        blame = await self._repository.blame(self._root, revision, path)
        log.debug("file_blamed", runs=len(blame.runs), blamed_ms=milliseconds_between(started, time.perf_counter()))
        self._blames[asked] = blame
        return blame

    async def history(self, revision: str, path: str, lines: LineSpan) -> LinesHistory:
        """How some lines of a file as the commit holds it came to be, newest change first.

        Raises:
            LineRangeError: if the lines run backwards, or start below the first.
            GitError: if git cannot say it.
        """
        if lines.first < FIRST_LINE or runs_backwards(lines.first, lines.last):
            msg = f"not a line range: {lines.first}-{lines.last}"
            raise LineRangeError(msg)
        asked = HistoryAsked(revision=revision, path=path, lines=lines)
        kept = self._histories.get(asked)
        if kept is not None:
            return kept
        started = time.perf_counter()
        written = await self._repository.changes_of_lines(self._root, revision, path, lines, depth=HISTORY_DEPTH)
        history = LinesHistory(
            path=path,
            lines=lines,
            changes=[change.read(_hunks_of(change.diff)) for change in written.changes],
            older=written.older,
        )
        log.debug(
            "lines_traced",
            changes=len(history.changes),
            older=history.older,
            traced_ms=milliseconds_between(started, time.perf_counter()),
        )
        self._histories[asked] = history
        return history


def _hunks_of(diff: str) -> list[DiffHunk]:
    """What a commit did to some lines of one file, read from the diff git wrote of them: none for a commit that
    only merged."""
    return next((file.hunks for file in parse_unified_diff(diff)), [])
