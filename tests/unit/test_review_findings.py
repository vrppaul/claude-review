"""The findings of the take on screen, as the review's `ReviewFindings` holds them: their one owner.

Each take is looked at in the background, from the moment it is taken: the
pages are told it is being read, then what was found. A later take takes
the place of one still being read, whose findings no page is ever told.
The source works the findings out; a test puts one in its place that
answers each take when the test lets it.
"""

import asyncio
from typing import override

from claude_review.domain.findings import Finding, FindingsFound, FindingsReading, TakeFindings
from claude_review.domain.models import TreeState
from claude_review.domain.page_events import FindingsChanged
from claude_review.services.review.content_sources import FixedSource
from claude_review.services.review.review_content import ReviewContent
from claude_review.services.review.review_findings import FindingsSource, ReviewFindings
from tests.helpers import SETTLE_SECONDS, RecordingPage, files_opening_of, one_line_file

NO_TREE: TreeState = frozenset()
OPENED = ReviewContent.opening_on([]).taken_again([], NO_TREE, written_as="tree-opened")
RETAKEN = OPENED.taken_again([], NO_TREE, written_as="tree-retaken")


def found_in(take: int) -> FindingsFound:
    """What the detectors found in a take: one finding, on a line numbered by the take, so takes differ."""
    finding = Finding(
        fingerprint=f"fingerprint-of-take-{take}",
        rule="builtin/nested-function",
        path="src/outer.py",
        line=take,
        message="`inner` is defined inside another function",
    )
    return FindingsFound(findings=[finding], failed=[])


class SourceOfTheTest(FindingsSource):
    """A source that answers each take with what `found_in` says of it, once the test lets that take through."""

    def __init__(self) -> None:
        self.let_through: dict[int, asyncio.Event] = {OPENED.take: asyncio.Event(), RETAKEN.take: asyncio.Event()}

    @override
    async def findings_of(self, content: ReviewContent) -> TakeFindings:
        await self.let_through[content.take].wait()
        return found_in(content.take).read_in(content.take)


async def until_read(findings: ReviewFindings) -> None:
    """Return once the take looked at last is read, the loop turned as often as that takes, failing the test where it
    never is."""
    async with asyncio.timeout(SETTLE_SECONDS):
        while findings.held.reading is not FindingsReading.READ:
            await asyncio.sleep(0)


async def test_the_pages_are_told_a_take_is_being_read_and_then_what_was_found() -> None:
    page = RecordingPage()
    source = SourceOfTheTest()
    findings = ReviewFindings(source, page)

    findings.look_at(OPENED)
    source.let_through[OPENED.take].set()
    await until_read(findings)

    assert page.told == [
        FindingsChanged(findings=TakeFindings.detecting(OPENED.take)),
        FindingsChanged(findings=found_in(OPENED.take).read_in(OPENED.take)),
    ]


async def test_a_later_take_takes_the_place_of_one_still_being_read() -> None:
    """The earlier take's findings, worked out after all, are told to no page and held by nobody."""
    page = RecordingPage()
    source = SourceOfTheTest()
    findings = ReviewFindings(source, page)

    findings.look_at(OPENED)
    await asyncio.sleep(0)
    findings.look_at(RETAKEN)
    source.let_through[OPENED.take].set()
    source.let_through[RETAKEN.take].set()
    await until_read(findings)

    assert (findings.held, page.told[-1]) == (
        found_in(RETAKEN.take).read_in(RETAKEN.take),
        FindingsChanged(findings=found_in(RETAKEN.take).read_in(RETAKEN.take)),
    )
    assert FindingsChanged(findings=found_in(OPENED.take).read_in(OPENED.take)) not in page.told


async def test_a_review_of_files_finds_nothing_in_them() -> None:
    opening = files_opening_of([one_line_file()])
    source = FixedSource(opening)

    found = await source.findings_of(source.content)

    assert (found.reading, found.findings, found.failed) == (FindingsReading.READ, [], [])
