"""The findings of the take on screen, for the review's life: what its detectors found on the lines the change added.

Each take is looked at in the background from the moment it is taken, so
the agent's retake never waits on parsing, and a later take takes the place
of one still being read: findings are of one take, and only the latest is on
screen. A reading lasts no longer than the review. Every page is told the
findings whole, each time they change, as the reader chose each rule's
findings do: their choices are read from their settings, the one place they
are kept, whenever the findings are shown, and as a round is sent with the
findings that go. What the reader chose for one finding in this review, and
the round that sent it, the review keeps by its fingerprint. No finding goes
twice.
"""

import asyncio
from abc import ABC, abstractmethod
from typing import override

import structlog
from pydantic import BaseModel, ConfigDict

from claude_review.domain.exceptions import FindingSentError, UnknownFindingError, UnknownRuleError
from claude_review.domain.findings import (
    NOTHING_KEPT,
    Finding,
    FindingChoice,
    FindingKept,
    FindingsShown,
    TakeFindings,
)
from claude_review.domain.interfaces import PageChannel, RecordChange
from claude_review.domain.models import FIRST_TAKE, ReaderSettings
from claude_review.domain.page_events import FindingsChanged
from claude_review.domain.rules import LanguageStanding, RuleChoice, RuleId, SourceRules, standing_by_language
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
        # By fingerprint, what the reader chose for each finding and the round that sent it: none goes again
        self._kept: dict[str, FindingKept] = {}
        # The look at the latest take, while it lasts
        self._looking: asyncio.Task[None] | None = None
        # Held while the pages are shown the findings and while a rule or a finding is chosen: each reads the
        # choices, and the pages must be shown last what the reader chose last
        self._showing = asyncio.Lock()

    @property
    def kept(self) -> dict[str, FindingKept]:
        """By fingerprint, what the reader chose for each finding and the round that sent it: what the review keeps,
        to go on as it was once reopened."""
        return self._kept

    def go_on_from(self, kept: dict[str, FindingKept]) -> None:
        """Take what the review kept of its findings, before it looks at the take it opens on."""
        self._kept = kept

    async def shown(self) -> FindingsShown:
        """The findings of the take on screen, as the reader chose each rule's findings and each finding do."""
        return self._held.shown(await self.chosen(), self._kept)

    def send(self, round_number: int, chosen: dict[RuleId, RuleChoice]) -> list[Finding]:
        """Send with a round the findings that go with it, by the reader's choices read for it, and show the pages
        they went."""
        going = self._held.shown(chosen, self._kept).going
        self._kept = self._kept | {
            finding.fingerprint: self._kept.get(finding.fingerprint, NOTHING_KEPT).sent_with(round_number)
            for finding in going
        }
        if going:
            self._page.tell(FindingsChanged(findings=self._held.shown(chosen, self._kept)))
        return going

    async def choose_finding(self, fingerprint: str, choice: FindingChoice) -> None:
        """Keep whether the reader chose to send a finding with their next round, and show the pages the findings
        again.

        Raises:
            UnknownFindingError: if the take on screen holds no such finding.
            FindingSentError: if a round sent it already.
        """
        async with self._showing:
            kept = self._kept_on_screen(fingerprint)
            if kept.sent_in_round is not None:
                msg = f"The finding went with round {kept.sent_in_round} already"
                raise FindingSentError(msg)
            # A round is sent without the lock: what is kept is read and written with nothing awaited between
            self._kept = self._kept | {fingerprint: kept.chosen(choice)}
            await self._show_kept()

    async def call_not_useful(self, fingerprint: str, *, not_useful: bool) -> None:
        """Keep that the reader called a finding not useful, or took that back, and show the pages the findings again.

        Raises:
            UnknownFindingError: if the take on screen holds no such finding.
        """
        async with self._showing:
            # A round is sent without the lock: what is kept is read and written with nothing awaited between
            self._kept = self._kept | {fingerprint: self._kept_on_screen(fingerprint).called(not_useful=not_useful)}
            await self._show_kept()

    def _kept_on_screen(self, fingerprint: str) -> FindingKept:
        """What the review keeps of a finding of the take on screen: nothing chosen and nothing sent, where it keeps
        nothing yet.

        Raises:
            UnknownFindingError: if the take on screen holds no such finding.
        """
        if not self._held.holds(fingerprint):
            msg = f"No finding {fingerprint} is on screen"
            raise UnknownFindingError(msg)
        return self._kept.get(fingerprint, NOTHING_KEPT)

    async def _show_kept(self) -> None:
        """Show the pages the findings as the reader's choices now stand."""
        self._page.tell(FindingsChanged(findings=self._held.shown(await self.chosen(), self._kept)))

    async def rules(self) -> list[LanguageStanding]:
        """Every rule the review's detectors run, by the language it is written for, with what its findings do for the
        reader now."""
        return standing_by_language(self._source.sources, await self.chosen())

    async def choose(self, rule: RuleId, choice: RuleChoice) -> list[LanguageStanding]:
        """Keep what the reader chose a rule's findings do, for every review, and show the pages the findings again.

        Raises:
            UnknownRuleError: if none of the review's detectors runs the rule.
        """
        if rule not in {known.id for source in self._source.sources for known in source.rules}:
            msg = f"No rule {rule} is run in this review"
            raise UnknownRuleError(msg)
        async with self._showing:
            chosen = (await self._settings.change(RuleChosen(rule=rule, choice=choice))).rule_choices
            self._page.tell(FindingsChanged(findings=self._held.shown(chosen, self._kept)))
        return standing_by_language(self._source.sources, chosen)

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
            chosen = asyncio.ensure_future(self.chosen())
            if not await self._lifetime.before_the_end(chosen):
                return
            self._held = findings
            self._page.tell(FindingsChanged(findings=findings.shown(chosen.result(), self._kept)))

    async def chosen(self) -> dict[RuleId, RuleChoice]:
        """What the reader chose each rule's findings do, as their settings now say: in every review they have open."""
        return (await self._settings.current()).rule_choices


def _log_failure(take: int, read: asyncio.Future[TakeFindings]) -> None:
    """Log the reading of a take that failed: a detector's fault the review did not foresee."""
    if not read.cancelled() and read.exception() is not None:
        log.error("findings_reading_failed", take=take, exc_info=read.exception())
