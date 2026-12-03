"""Who last changed the lines of a repository's files, and how those lines came to be, read from git.

Each answer is read anew: the page keeps what it was told for as long as it
lives, so the server keeps nothing of it.
"""

import time
from pathlib import Path

import structlog

from claude_review.domain.exceptions import FileUnreadableError, LineRangeError
from claude_review.domain.interfaces import ReviewedRepository
from claude_review.domain.line_history import FileBlame, LinesHistory
from claude_review.domain.models import FIRST_LINE, DiffHunk, LineSpan, runs_backwards
from claude_review.services.code_names.timing import milliseconds_between
from claude_review.services.file_lines import lines_of
from claude_review.services.unified_diff import parse_unified_diff

log = structlog.get_logger()

# How many commits a history of lines goes back: past what a reader steps through one by one, and few enough for
# what each did to those lines to come in one answer
HISTORY_DEPTH = 30


class CodeHistory:
    """Reads who changed the lines of one repository's files, and how they came to be."""

    def __init__(self, repository: ReviewedRepository, root: Path) -> None:
        self._repository = repository
        self._root = root

    async def blame(self, revision: str, path: str) -> FileBlame:
        """Who changed each line of a file last, as the commit holds it.

        Raises:
            GitError: if git cannot say it.
        """
        started = time.perf_counter()
        blame = await self._repository.blame(self._root, revision, path)
        log.debug("file_blamed", runs=len(blame.runs), blamed_ms=milliseconds_between(started, time.perf_counter()))
        return blame

    async def history(self, revision: str, path: str, lines: LineSpan) -> LinesHistory:
        """How some lines of a file as the commit holds it came to be, newest change first.

        Raises:
            LineRangeError: if the lines run backwards, start below the first, or run past the file's end.
            FileUnreadableError: if the review reads no lines of the file: it is too large.
            GitError: if git cannot say it.
        """
        await self._check_lines_held(revision, path, lines)
        started = time.perf_counter()
        written = await self._repository.changes_of_lines(self._root, revision, path, lines, depth=HISTORY_DEPTH)
        history = LinesHistory(
            changes=[change.read(_hunks_of(change.diff)) for change in written.changes], older=written.older
        )
        log.debug(
            "lines_traced",
            changes=len(history.changes),
            older=history.older,
            traced_ms=milliseconds_between(started, time.perf_counter()),
        )
        return history

    async def _check_lines_held(self, revision: str, path: str, lines: LineSpan) -> None:
        """Refuse lines the file as the commit holds it has not, before git is asked to follow them and fails.

        Raises:
            LineRangeError: if the lines run backwards, start below the first, or run past the file's end.
            FileUnreadableError: if the review reads no lines of the file: it is too large.
        """
        if lines.first < FIRST_LINE or runs_backwards(lines.first, lines.last):
            msg = f"not a line range: {lines.first}-{lines.last}"
            raise LineRangeError(msg)
        content = (await self._repository.files_of(self._root, revision, [path])).contents.get(path)
        if content is None:
            msg = f"the review reads no lines of {path}"
            raise FileUnreadableError(msg)
        held = len(lines_of(content))
        if lines.last > held:
            msg = f"{path} has {held} lines, not {lines.first}-{lines.last}"
            raise LineRangeError(msg)


def _hunks_of(diff: str) -> list[DiffHunk]:
    """What a commit did to some lines of one file, read from the diff git wrote of them: none for a commit that
    only merged."""
    return next((file.hunks for file in parse_unified_diff(diff)), [])
