"""The findings of the take on screen, for the review's life: what its detectors found on the lines the change added.

Each take is looked at in the background from the moment it is taken, so
the agent's retake never waits on parsing, and a later take takes the place
of one still being read: findings are of one take, and only the latest is on
screen. A reading lasts no longer than the review. Every page is told the
findings whole, each time they change.
"""

import asyncio
from abc import ABC, abstractmethod

import structlog

from claude_review.domain.findings import TakeFindings
from claude_review.domain.interfaces import PageChannel
from claude_review.domain.models import FIRST_TAKE
from claude_review.domain.page_events import FindingsChanged
from claude_review.services.review.review_content import ReviewContent
from claude_review.services.review.review_lifetime import ReviewLifetime

log = structlog.get_logger()


class FindingsSource(ABC):
    """Where the findings of a take are worked out: the source of the review's content, which alone can read it."""

    @abstractmethod
    async def findings_of(self, content: ReviewContent) -> TakeFindings:
        """What the detectors found on the lines a take added; unread, never raised, where it cannot be read."""


class ReviewFindings:
    """The findings of the take on screen, as they now stand."""

    def __init__(self, source: FindingsSource, page: PageChannel, lifetime: ReviewLifetime) -> None:
        self._source = source
        self._page = page
        self._lifetime = lifetime
        # Until the review opens, and looks at the take it opens on
        self._held = TakeFindings.detecting(FIRST_TAKE)
        # The look at the latest take, while it lasts
        self._looking: asyncio.Task[None] | None = None

    @property
    def held(self) -> TakeFindings:
        return self._held

    def look_at(self, content: ReviewContent) -> None:
        """Begin reading a take for findings, in place of any take still being read, and tell the pages."""
        if self._looking is not None:
            self._looking.cancel()
        self._tell(TakeFindings.detecting(content.take))
        self._looking = asyncio.create_task(self._look(content))

    async def _look(self, content: ReviewContent) -> None:
        """Read a take for findings and tell the pages what was found, or that the reading failed, unless the review
        ends first or a later take takes its place, either of which calls the reading off.

        Told in the look itself, so a look called off tells nothing and a later take's state stands. A failure is
        logged as the reading ends, whether or not the look was called off meanwhile.
        """
        reading = asyncio.ensure_future(self._source.findings_of(content))
        reading.add_done_callback(lambda read: _log_failure(content.take, read))
        try:
            if not await self._lifetime.before_the_end(asyncio.wait({reading})):
                return
        finally:
            # A look called off, or a review ended, calls the reading off with it
            reading.cancel()
        failure = reading.exception()
        self._tell(reading.result() if failure is None else TakeFindings.unread(content.take))

    def _tell(self, findings: TakeFindings) -> None:
        """Hold the findings of the take on screen as they now stand, and tell the pages."""
        self._held = findings
        self._page.tell(FindingsChanged(findings=findings))


def _log_failure(take: int, read: asyncio.Future[TakeFindings]) -> None:
    """Log the reading of a take that failed: a detector's fault the review did not foresee."""
    if not read.cancelled() and read.exception() is not None:
        log.error("findings_reading_failed", take=take, exc_info=read.exception())
