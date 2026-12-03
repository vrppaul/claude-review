"""The findings of the take on screen, for the review's life: what its detectors found on the lines the change added.

Each take is looked at in the background from the moment it is taken, so
the agent's retake never waits on parsing, and a later take takes the place
of one still being read: findings are of one take, and only the latest is on
screen. Every page is told the findings whole, each time they change.
"""

import asyncio
from abc import ABC, abstractmethod

from claude_review.domain.findings import TakeFindings
from claude_review.domain.interfaces import PageChannel
from claude_review.domain.models import FIRST_TAKE
from claude_review.domain.page_events import FindingsChanged
from claude_review.services.review.review_content import ReviewContent


class FindingsSource(ABC):
    """Where the findings of a take are worked out: the source of the review's content, which alone can read it."""

    @abstractmethod
    async def findings_of(self, content: ReviewContent) -> TakeFindings:
        """What the detectors found on the lines a take added; unread, never raised, where it cannot be read."""


class ReviewFindings:
    """The findings of the take on screen, as they now stand."""

    def __init__(self, source: FindingsSource, page: PageChannel) -> None:
        self._source = source
        self._page = page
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
        self._tell(await self._source.findings_of(content))

    def _tell(self, findings: TakeFindings) -> None:
        """Hold the findings of the take on screen as they now stand, and tell the pages."""
        self._held = findings
        self._page.tell(FindingsChanged(findings=findings))
