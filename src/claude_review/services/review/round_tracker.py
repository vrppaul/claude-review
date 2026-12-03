"""Which round of the review is being written, the last one sent, and how the one under way stands.

Whoever tags its work with the round, as the content's source tags each
take, is handed the round being written to read (`RoundBeingWritten`), and
never what moves it on.
"""

from abc import ABC, abstractmethod
from typing import override

import structlog

from claude_review.domain.interfaces import Clock, PageChannel
from claude_review.domain.models import FIRST_ROUND, RoundSubmission, RoundUnderWay
from claude_review.domain.page_events import RoundsChanged

log = structlog.get_logger()


class RoundBeingWritten(ABC):
    """Which round of the review is being written, read at the moment it is asked, never changed."""

    @property
    @abstractmethod
    def current(self) -> int:
        """The round being written now."""


class RoundTracker(RoundBeingWritten):
    """The rounds of a review that stays open: the one being written, and the one sent until it is worked through.

    The inbox hands a round to an agent, and the agent says it has worked it
    through by what it does next; this alone keeps where that has got, and
    tells every page on screen whenever it moves.
    """

    def __init__(self, page: PageChannel, clock: Clock) -> None:
        self._page = page
        self._clock = clock
        self._current = FIRST_ROUND
        # The round sent last, which the review writes out as it ends
        self._last_sent: RoundSubmission | None = None
        # The round sent last, until the agent has worked it through; a push is gone once sent, so a page opened
        # later learns it here
        self._under_way: RoundUnderWay | None = None

    @property
    @override
    def current(self) -> int:
        return self._current

    @property
    def last_sent(self) -> RoundSubmission | None:
        return self._last_sent

    @property
    def under_way(self) -> RoundUnderWay | None:
        return self._under_way

    def catch_up(self, number: int) -> None:
        """Take a round the review is known to have got to, as it kept it or a page says, never going back.

        A review restarted mid-way that lost what it kept comes back believing
        it is round one, and would number the next round wrongly for everyone
        reading it; a reader opening fresh must not drag the review back to
        the beginning either.
        """
        if number > self._current:
            log.info("round_caught_up", was=self._current, now=number)
            self._current = number

    def sent(self, submission: RoundSubmission) -> None:
        """Take a round sent with the review going on: under way from now, waiting for an agent, the next one begun."""
        self._last_sent = submission
        self._under_way = RoundUnderWay(number=submission.number, sent_at=self._clock.now(), taken_at=None)
        self._current += 1
        self._tell()

    def ended_with(self, submission: RoundSubmission) -> None:
        """Take the round the review ends with, as the one it writes out: no agent works it through on screen."""
        self._last_sent = submission

    def taken(self, submission: RoundSubmission) -> None:
        """Note an agent taking a round from its inbox: the one under way, unless it took an older one first."""
        if self._under_way is None or self._under_way.number != submission.number:
            return
        self._under_way = self._under_way.taken(self._clock.now())
        log.info("round_taken", round=submission.number)
        self._tell()

    def worked_through(self) -> None:
        """Note the agent done with the round it took; one it has not taken waits on, as whatever it did was not it."""
        if self._under_way is None or self._under_way.taken_at is None:
            return
        log.info("round_worked_through", round=self._under_way.number)
        self._under_way = None
        self._tell()

    def _tell(self) -> None:
        self._page.tell(RoundsChanged(writing=self._current, under_way=self._under_way))
