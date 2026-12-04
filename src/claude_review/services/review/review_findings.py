"""The findings of the take on screen, for the review's life: what its detectors found on the lines the change added.

Each take is looked at in the background from the moment it is taken, so
the agent's retake never waits on parsing, and a later take takes the place
of one still being read: findings are of one take, and only the latest is on
screen. A reading lasts no longer than the review. Every page is told the
findings whole, each time they change, as the reader chose each rule's
findings do: their choices are read from their settings, the one place they
are kept, whenever the findings are shown. A round sends the findings the
pages were shown go with it, and no finding goes by itself twice.
"""

import asyncio
from abc import ABC, abstractmethod
from typing import override

import structlog
from pydantic import BaseModel, ConfigDict

from claude_review.domain.exceptions import UnknownRuleError
from claude_review.domain.findings import Finding, FindingsShown, TakeFindings
from claude_review.domain.interfaces import PageChannel, RecordChange
from claude_review.domain.models import FIRST_TAKE, ReaderSettings
from claude_review.domain.page_events import FindingsChanged
from claude_review.domain.rules import RuleChoice, RuleId, SourceRules, SourceStanding
from claude_review.services.reader_record_service import ReaderRecordService
from claude_review.services.review.review_content import ReviewContent
from claude_review.services.review.review_lifetime import ReviewLifetime

log = structlog.get_logger()


class FindingsSource(ABC):
    """Where the findings of a take are worked out: the source of the review's content, which alone can read it."""

    @property
    @abstractmethod
    def sources(self) -> list[SourceRules]:
        """Each of its detectors, and every rule it runs, in the order they list them."""

    @abstractmethod
    async def findings_of(self, content: ReviewContent) -> TakeFindings:
        """What the detectors found on the lines a take added; unread, never raised, where it cannot be read."""


class RuleChosen(BaseModel, RecordChange[ReaderSettings]):
    """What the reader chose a rule's findings do, as a change to their settings."""

    model_config = ConfigDict(frozen=True)

    rule: RuleId
    choice: RuleChoice

    @override
    def applied_to(self, record: ReaderSettings) -> ReaderSettings:
        return record.with_rule_chosen(self.rule, self.choice)


class ReviewFindings:
    """The findings of the take on screen, as they now stand, and the rules they are found by."""

    def __init__(
        self,
        source: FindingsSource,
        page: PageChannel,
        lifetime: ReviewLifetime,
        *,
        settings: ReaderRecordService[ReaderSettings],
    ) -> None:
        self._source = source
        self._page = page
        self._lifetime = lifetime
        self._settings = settings
        # Until the review opens, and looks at the take it opens on
        self._held = TakeFindings.detecting(FIRST_TAKE)
        # The reader's choices as the pages were last shown the findings by: a round sends what they were shown goes
        self._told_by: dict[RuleId, RuleChoice] = {}
        # By fingerprint, the round that sent each finding: none goes again by itself
        self._sent: dict[str, int] = {}
        # The look at the latest take, while it lasts
        self._looking: asyncio.Task[None] | None = None
        # Held while the pages are shown the findings and while a rule is chosen: each reads the choices, and the
        # pages must be shown last what the reader chose last
        self._showing = asyncio.Lock()

    @property
    def sent(self) -> dict[str, int]:
        """By fingerprint, the round that sent each finding: what the review keeps, to send none again once reopened."""
        return self._sent

    def go_on_from(self, sent: dict[str, int]) -> None:
        """Take the findings rounds sent as the review was kept, before it looks at the take it opens on."""
        self._sent = sent

    def shown(self) -> FindingsShown:
        """The findings of the take on screen, as the pages were last shown them."""
        return self._held.shown(self._told_by, self._sent)

    def send(self, round_number: int) -> list[Finding]:
        """Send with a round the findings the pages were shown go with it, and show the pages they went."""
        going = self.shown().going
        self._sent = self._sent | {finding.fingerprint: round_number for finding in going}
        if going:
            self._page.tell(FindingsChanged(findings=self.shown()))
        return going

    async def rules(self) -> list[SourceStanding]:
        """Each of the review's detectors, and every rule it runs with what its findings do for the reader now."""
        chosen = await self._chosen()
        return [source.standing(chosen) for source in self._source.sources]

    async def choose(self, rule: RuleId, choice: RuleChoice) -> list[SourceStanding]:
        """Keep what the reader chose a rule's findings do, for every review, and show the pages the findings again.

        Raises:
            UnknownRuleError: if none of the review's detectors runs the rule.
        """
        if rule not in {known.id for source in self._source.sources for known in source.rules}:
            msg = f"No rule {rule} is run in this review"
            raise UnknownRuleError(msg)
        async with self._showing:
            chosen = (await self._settings.change(RuleChosen(rule=rule, choice=choice))).rule_choices
            self._told_by = chosen
            self._page.tell(FindingsChanged(findings=self.shown()))
        return [source.standing(chosen) for source in self._source.sources]

    def look_at(self, content: ReviewContent) -> None:
        """Begin reading a take for findings, in place of any take still being read, and tell the pages."""
        if self._looking is not None:
            self._looking.cancel()
        # Held at once, so the findings asked for from now on are of this take, before any page is told
        self._held = TakeFindings.detecting(content.take)
        self._looking = asyncio.create_task(self._look(content))

    async def _look(self, content: ReviewContent) -> None:
        """Read a take for findings and tell the pages what was found, or that the reading failed, unless the review
        ends first or a later take takes its place, either of which calls the reading off.

        Told in the look itself, so a look called off tells nothing and a later take's state stands. A failure is
        logged as the reading ends, whether or not the look was called off meanwhile.
        """
        await self._show(TakeFindings.detecting(content.take))
        reading = asyncio.ensure_future(self._source.findings_of(content))
        reading.add_done_callback(lambda read: _log_failure(content.take, read))
        try:
            if not await self._lifetime.before_the_end(asyncio.wait({reading})):
                return
        finally:
            # A look called off, or a review ended, calls the reading off with it
            reading.cancel()
        failure = reading.exception()
        await self._show(reading.result() if failure is None else TakeFindings.unread(content.take))

    async def _show(self, findings: TakeFindings) -> None:
        """Hold the findings of the take on screen and show them to the pages as the reader's choices now say, unless
        the review ends first."""
        async with self._showing:
            chosen = asyncio.ensure_future(self._chosen())
            if not await self._lifetime.before_the_end(chosen):
                return
            self._held = findings
            self._told_by = chosen.result()
            self._page.tell(FindingsChanged(findings=self.shown()))

    async def _chosen(self) -> dict[RuleId, RuleChoice]:
        """What the reader chose each rule's findings do, as their settings now say."""
        return (await self._settings.current()).rule_choices


def _log_failure(take: int, read: asyncio.Future[TakeFindings]) -> None:
    """Log the reading of a take that failed: a detector's fault the review did not foresee."""
    if not read.cancelled() and read.exception() is not None:
        log.error("findings_reading_failed", take=take, exc_info=read.exception())
