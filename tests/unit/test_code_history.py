"""Functional requirement tests for reading who changed a repository's lines: git is asked each answer once."""

from pathlib import Path
from typing import override

from claude_review.domain.interfaces import HistoryRead
from claude_review.domain.line_history import FileBlame, LinesChangesWritten
from claude_review.domain.models import LineSpan
from claude_review.services.code_history import CodeHistory

ROOT = Path("/repository")
BASE = "base-commit"
PATH = "src/app.py"
LINES = LineSpan(first=3, last=4)


class HistoryCounted(HistoryRead):
    """A repository that says nothing changed any line, and counts how often it was asked."""

    def __init__(self) -> None:
        self.asked = 0

    @override
    async def blame(self, root: Path, revision: str, path: str) -> FileBlame:
        self.asked += 1
        return FileBlame(path=path, runs=[])

    @override
    async def changes_of_lines(
        self, root: Path, revision: str, path: str, lines: LineSpan, *, depth: int
    ) -> LinesChangesWritten:
        self.asked += 1
        return LinesChangesWritten(changes=[], older=0)


async def test_a_blame_and_a_history_asked_again_are_read_from_git_once() -> None:
    repository = HistoryCounted()
    history = CodeHistory(repository, ROOT)

    await history.blame(BASE, PATH)
    await history.blame(BASE, PATH)
    await history.history(BASE, PATH, LINES)
    await history.history(BASE, PATH, LINES)

    assert repository.asked == 2
