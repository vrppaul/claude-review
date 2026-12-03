"""The findings of the take on screen, as the review's `ReviewFindings` holds them: their one owner.

Each take is looked at in the background, from the moment it is taken: the
pages are told it is being read, then what was found, or that it could not
be read. A later take takes the place of one still being read, whose
findings no page is ever told, and a review that ends calls off a look
under way. The source works the findings out; a test puts one in its place
that answers each take as the test says, when the test says.
"""

import asyncio
from pathlib import Path
from typing import override

from structlog.typing import EventDict

from claude_review.domain.findings import Finding, FindingsReading, TakeFindings
from claude_review.domain.interfaces import GitError
from claude_review.domain.models import BlobsAt, TreeState
from claude_review.domain.page_events import FindingsChanged, ReviewEnded
from claude_review.services.review.content_sources import CodeRead, FixedSource, content_source
from claude_review.services.review.review_content import ReviewContent
from claude_review.services.review.review_findings import FindingsSource, ReviewFindings
from claude_review.services.review.review_lifetime import EndReason, ReviewLifetime
from tests.helpers import (
    SETTLE_SECONDS,
    FixedClock,
    RecordingPage,
    added_line,
    diff_file,
    files_opening_of,
    one_line_file,
)
from tests.without_git import RepositoryHeldStill, change_held_still, parsing_in_tests

NO_TREE: TreeState = frozenset()
OPENED = ReviewContent.opening_on([]).taken_again([], NO_TREE, written_as="tree-opened")
RETAKEN = OPENED.taken_again([], NO_TREE, written_as="tree-retaken")


def found_in(take: int) -> TakeFindings:
    """What the detectors found in a take: one finding, on a line numbered by the take, so takes differ."""
    finding = Finding(
        fingerprint=f"fingerprint-of-take-{take}",
        rule="builtin/nested-function",
        path="src/outer.py",
        line=take,
        message="`inner` is defined inside another function",
    )
    return TakeFindings(take=take, reading=FindingsReading.READ, findings=[finding], failed=[])


class SourceOfTheTest(FindingsSource):
    """A source that answers each take with what the test sets on its answer, once the test sets it."""

    def __init__(self) -> None:
        loop = asyncio.get_running_loop()
        self.answers: dict[int, asyncio.Future[TakeFindings]] = {
            OPENED.take: loop.create_future(),
            RETAKEN.take: loop.create_future(),
        }

    @override
    async def findings_of(self, content: ReviewContent) -> TakeFindings:
        return await self.answers[content.take]


class FindingsOfTheTest:
    """The findings of a review, its pages, its lifetime and the source behind them, as one test holds them."""

    def __init__(self) -> None:
        self.page = RecordingPage()
        self.source = SourceOfTheTest()
        self.lifetime = ReviewLifetime(self.page)
        self.findings = ReviewFindings(self.source, self.page, self.lifetime)


async def until_reading(findings: ReviewFindings, reading: FindingsReading) -> None:
    """Return once the take looked at last has got so far, the loop turned as often as that takes, failing the test
    where it never does."""
    async with asyncio.timeout(SETTLE_SECONDS):
        while findings.held.reading is not reading:
            await asyncio.sleep(0)


async def test_the_pages_are_told_a_take_is_being_read_and_then_what_was_found() -> None:
    held = FindingsOfTheTest()

    held.findings.look_at(OPENED)
    held.source.answers[OPENED.take].set_result(found_in(OPENED.take))
    await until_reading(held.findings, FindingsReading.READ)

    assert held.page.told == [
        FindingsChanged(findings=TakeFindings.detecting(OPENED.take)),
        FindingsChanged(findings=found_in(OPENED.take)),
    ]


async def test_a_later_take_takes_the_place_of_one_still_being_read() -> None:
    """The earlier take's reading is called off: its findings are told to no page and held by nobody."""
    held = FindingsOfTheTest()

    held.findings.look_at(OPENED)
    await asyncio.sleep(0)
    held.findings.look_at(RETAKEN)
    held.source.answers[RETAKEN.take].set_result(found_in(RETAKEN.take))
    await until_reading(held.findings, FindingsReading.READ)

    assert (held.findings.held, held.page.told[-1], held.source.answers[OPENED.take].cancelled()) == (
        found_in(RETAKEN.take),
        FindingsChanged(findings=found_in(RETAKEN.take)),
        True,
    )


async def test_a_take_whose_reading_failed_is_told_unread() -> None:
    held = FindingsOfTheTest()

    held.findings.look_at(OPENED)
    held.source.answers[OPENED.take].set_exception(ValueError("a detector's own fault"))
    await until_reading(held.findings, FindingsReading.UNREAD)

    assert held.page.told[-1] == FindingsChanged(findings=TakeFindings.unread(OPENED.take))


class SourceRetakenAsItFails(SourceOfTheTest):
    """A source whose reading of the opened take fails just as the review looks at the take after it."""

    def __init__(self) -> None:
        super().__init__()
        self.findings: ReviewFindings | None = None

    @override
    async def findings_of(self, content: ReviewContent) -> TakeFindings:
        return await READINGS[content.take](self, content)

    async def _fails_as_retaken(self, content: ReviewContent) -> TakeFindings:
        self.findings.look_at(RETAKEN)
        msg = "a detector's own fault"
        raise ValueError(msg)

    async def _answers(self, content: ReviewContent) -> TakeFindings:
        return await self.answers[content.take]


# How the source of `SourceRetakenAsItFails` reads each take
READINGS = {OPENED.take: SourceRetakenAsItFails._fails_as_retaken, RETAKEN.take: SourceRetakenAsItFails._answers}


async def test_a_failed_reading_a_later_take_replaced_is_logged_and_the_later_take_stands(
    logged: list[EventDict],
) -> None:
    page = RecordingPage()
    source = SourceRetakenAsItFails()
    findings = ReviewFindings(source, page, ReviewLifetime(page))
    source.findings = findings

    findings.look_at(OPENED)
    await asyncio.sleep(0)
    source.answers[RETAKEN.take].set_result(found_in(RETAKEN.take))
    await until_reading(findings, FindingsReading.READ)
    await asyncio.sleep(0)

    assert (findings.held, FindingsChanged(findings=TakeFindings.unread(OPENED.take)) in page.told) == (
        found_in(RETAKEN.take),
        False,
    )
    assert [(entry["event"], entry["log_level"], entry["take"]) for entry in logged] == [
        ("findings_reading_failed", "error", OPENED.take)
    ]


async def test_a_review_that_ends_calls_off_the_reading_under_way_and_tells_nothing_after() -> None:
    held = FindingsOfTheTest()

    held.findings.look_at(OPENED)
    await asyncio.sleep(0)
    held.lifetime.end(EndReason.FINISHED)
    async with asyncio.timeout(SETTLE_SECONDS):
        await asyncio.wait({held.source.answers[OPENED.take]})

    await asyncio.sleep(0)

    assert (held.source.answers[OPENED.take].cancelled(), held.page.told[-1]) == (True, ReviewEnded(finished=True))


class RepositoryGitCannotRead(RepositoryHeldStill):
    """A repository held still whose trees git can no longer read: their objects pruned, the store gone."""

    @override
    async def blobs_at(self, root: Path, tree: str, paths: list[str]) -> BlobsAt:
        msg = "fatal: not a tree object"
        raise GitError(msg)


async def test_a_take_git_cannot_read_is_said_unread() -> None:
    files = [diff_file("src/outer.py", [added_line(1, "def outer():")])]
    source = content_source(
        change_held_still(files, title=""),
        code=CodeRead(repository=RepositoryGitCannotRead(files), parsing=parsing_in_tests()),
        detectors=[],
        clock=FixedClock(0),
    )

    taken = OPENED.taken_again(files, NO_TREE, written_as="tree-pruned")

    found = await source.findings_of(taken)

    assert found == TakeFindings.unread(taken.take)


async def test_a_review_of_files_finds_nothing_in_them() -> None:
    opening = files_opening_of([one_line_file()])
    source = FixedSource(opening)

    found = await source.findings_of(source.content)

    assert (found.reading, found.findings, found.failed) == (FindingsReading.READ, [], [])
