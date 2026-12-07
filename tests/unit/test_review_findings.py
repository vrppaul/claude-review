"""The findings of the take on screen, as the review's `ReviewFindings` holds them: their one owner.

Each take is looked at in the background, from the moment it is taken: the
pages are told it is being read, then what was found, or that it could not
be read. A later take takes the place of one still being read, whose
findings no page is ever told, and a review that ends calls off a look
under way. The source works the findings out; a test puts one in its place
that answers each take as the test says, when the test says. A page is shown
each finding as the reader chose its rule's findings do, in their settings.
"""

import asyncio
from pathlib import Path
from typing import override

from structlog.typing import EventDict

import pytest

from claude_review.domain.exceptions import FindingSentError, UnknownFindingError, UnknownRuleError
from claude_review.domain.findings import Finding, FindingChoice, FindingsReading, TakeFindings
from claude_review.domain.interfaces import GitError
from claude_review.domain.models import BlobsAt, ReaderSettings, TreeState
from claude_review.domain.rules import Rule, RuleChoice, RuleLanguage, RuleSource, SourceRules
from claude_review.domain.page_events import FindingsChanged, ReviewEnded
from claude_review.services.review.content_sources import CodeRead, FixedSource, content_source
from claude_review.services.review.review_content import ReviewContent
from claude_review.services.review.review_findings import FindingsSource, ReviewFindings
from claude_review.services.reader_record_service import ReaderRecordService
from claude_review.services.review.review_lifetime import EndReason, ReviewLifetime
from tests.helpers import (
    SETTLE_SECONDS,
    FixedClock,
    KeptInMemory,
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
PYTHON = RuleLanguage(id="python", name="Python")
NESTED = Rule(
    source="builtin",
    language=PYTHON,
    name="nested-function",
    title="Function inside a function",
    catches="A helper defined in the body of another function",
    by_default=RuleChoice.SEND,
)
PASSES_ON = Rule(
    source="builtin",
    language=PYTHON,
    name="pass-through",
    title="Passes its call on",
    catches="A function that only calls another",
    by_default=RuleChoice.SHOW,
)
SHORT_NAME = Rule(
    source="builtin",
    language=PYTHON,
    name="short-name",
    title="Short name",
    catches="A name of one or two letters",
    by_default=RuleChoice.SEND,
)
EVERY_RULE = [NESTED, PASSES_ON, SHORT_NAME]
# What a reader who never chose is shown
NONE_CHOSEN = {}
# What a review no round sent findings in holds
NONE_SENT = {}
FIRST_ROUND_SENT = 1
SECOND_ROUND_SENT = 2


def found_in(take: int) -> TakeFindings:
    """What the detectors found in a take: one finding, on a line numbered by the take, so takes differ."""
    return TakeFindings(take=take, reading=FindingsReading.READ, findings=[finding_of(NESTED, take)], failed=[])


def finding_of(rule: Rule, line: int) -> Finding:
    return Finding(
        fingerprint=f"fingerprint-of-{rule.id}-on-{line}",
        rule=rule,
        path="src/outer.py",
        line=line,
        column=4,
        words="what",
        message="what the rule found",
    )


def found_by_every_rule(take: int) -> TakeFindings:
    """What the detectors found in a take: one finding of each rule, a line each."""
    return TakeFindings(
        take=take,
        reading=FindingsReading.READ,
        findings=[finding_of(rule, line) for line, rule in enumerate(EVERY_RULE, start=1)],
        failed=[],
    )


class SourceOfTheTest(FindingsSource):
    """A source that answers each take with what the test sets on its answer, once the test sets it."""

    def __init__(self) -> None:
        loop = asyncio.get_running_loop()
        self.answers: dict[int, asyncio.Future[TakeFindings]] = {
            OPENED.take: loop.create_future(),
            RETAKEN.take: loop.create_future(),
        }
        # Each take it was asked to read, in the order asked
        self.asked: list[int] = []

    @property
    @override
    def sources(self) -> list[SourceRules]:
        return [SourceRules(source=RuleSource(id="builtin", name="Built in"), rules=EVERY_RULE)]

    @override
    async def findings_of(self, content: ReviewContent) -> TakeFindings:
        self.asked.append(content.take)
        return await self.answers[content.take]


class SettingsReadHeld(KeptInMemory):
    """The reader's settings, read as the file is, in a wait: the read the test holds waits until the test lets it go."""

    def __init__(self) -> None:
        super().__init__()
        self.read_held = asyncio.Event()
        self._let_go = asyncio.Event()
        self._held: list[asyncio.Event] = []

    def hold_the_next_read(self) -> None:
        self._held.append(self._let_go)

    def let_go(self) -> None:
        self._let_go.set()

    @override
    async def read(self) -> ReaderSettings | None:
        """The record as it was when the read began, as a file read in a thread holds it."""
        record, held, self._held = self.record, self._held, []
        for let_go in held:
            self.read_held.set()
            await let_go.wait()
        return record


class FindingsOfTheTest:
    """The findings of a review, its pages, its lifetime, the source behind them and the reader's settings, as one
    test holds them."""

    def __init__(self, settings: SettingsReadHeld) -> None:
        self.page = RecordingPage()
        self.source = SourceOfTheTest()
        self.lifetime = ReviewLifetime(self.page)
        self.settings = settings
        self.findings = ReviewFindings(
            self.source, self.page, self.lifetime, settings=ReaderRecordService(settings, ReaderSettings)
        )


async def until_reading(findings: ReviewFindings, reading: FindingsReading) -> None:
    """Return once the take looked at last has got so far, the loop turned as often as that takes, failing the test
    where it never does."""
    async with asyncio.timeout(SETTLE_SECONDS):
        while (await findings.shown()).reading is not reading:
            await asyncio.sleep(0)


def sent_by_rule(told: FindingsChanged) -> list[tuple[str, bool]]:
    """Each finding the pages were last told, by its rule, and whether it goes with the next round by itself."""
    return [(shown.finding.rule.id, shown.goes) for shown in told.findings.findings]


def sent_in(told: FindingsChanged) -> list[tuple[str, bool, int | None]]:
    """Each finding the pages were last told, by its rule, whether it goes with the next round, and the round it went
    with."""
    return [(shown.finding.rule.id, shown.goes, shown.sent_in_round) for shown in told.findings.findings]


async def test_the_pages_are_told_a_take_is_being_read_and_then_what_was_found() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())

    held.findings.look_at(OPENED)
    held.source.answers[OPENED.take].set_result(found_in(OPENED.take))
    await until_reading(held.findings, FindingsReading.READ)

    assert held.page.told == [
        FindingsChanged(findings=TakeFindings.detecting(OPENED.take).shown(NONE_CHOSEN, NONE_SENT)),
        FindingsChanged(findings=found_in(OPENED.take).shown(NONE_CHOSEN, NONE_SENT)),
    ]


async def test_a_later_take_takes_the_place_of_one_still_being_read() -> None:
    """The earlier take's reading is called off: its findings are told to no page and held by nobody."""
    held = FindingsOfTheTest(SettingsReadHeld())

    held.findings.look_at(OPENED)
    async with asyncio.timeout(SETTLE_SECONDS):
        while not held.source.asked:
            await asyncio.sleep(0)
    held.findings.look_at(RETAKEN)
    held.source.answers[RETAKEN.take].set_result(found_in(RETAKEN.take))
    await until_reading(held.findings, FindingsReading.READ)

    assert (await held.findings.shown(), held.page.told[-1], held.source.answers[OPENED.take].cancelled()) == (
        found_in(RETAKEN.take).shown(NONE_CHOSEN, NONE_SENT),
        FindingsChanged(findings=found_in(RETAKEN.take).shown(NONE_CHOSEN, NONE_SENT)),
        True,
    )


async def test_a_take_whose_reading_failed_is_told_unread() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())

    held.findings.look_at(OPENED)
    held.source.answers[OPENED.take].set_exception(ValueError("a detector's own fault"))
    await until_reading(held.findings, FindingsReading.UNREAD)

    assert held.page.told[-1] == FindingsChanged(
        findings=TakeFindings.unread(OPENED.take).shown(NONE_CHOSEN, NONE_SENT)
    )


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
    findings = ReviewFindings(
        source, page, ReviewLifetime(page), settings=ReaderRecordService(KeptInMemory(), ReaderSettings)
    )
    source.findings = findings

    findings.look_at(OPENED)
    await asyncio.sleep(0)
    source.answers[RETAKEN.take].set_result(found_in(RETAKEN.take))
    await until_reading(findings, FindingsReading.READ)
    await asyncio.sleep(0)

    assert (
        await findings.shown(),
        FindingsChanged(findings=TakeFindings.unread(OPENED.take).shown(NONE_CHOSEN, NONE_SENT)) in page.told,
    ) == (
        found_in(RETAKEN.take).shown(NONE_CHOSEN, NONE_SENT),
        False,
    )
    assert [(entry["event"], entry["log_level"], entry["take"]) for entry in logged] == [
        ("findings_reading_failed", "error", OPENED.take)
    ]


async def test_a_review_that_ends_calls_off_the_reading_under_way_and_tells_nothing_after() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())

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


async def test_the_pages_are_shown_each_finding_as_the_reader_chose_its_rule_does() -> None:
    """A rule the reader never chose for does as it says itself; one they turned off shows nothing."""
    settings = SettingsReadHeld()
    settings.record = ReaderSettings(rule_choices={SHORT_NAME.id: RuleChoice.OFF})
    held = FindingsOfTheTest(settings)

    held.findings.look_at(OPENED)
    held.source.answers[OPENED.take].set_result(found_by_every_rule(OPENED.take))
    await until_reading(held.findings, FindingsReading.READ)

    assert sent_by_rule(held.page.told[-1]) == [(NESTED.id, True), (PASSES_ON.id, False)]


async def test_a_rule_chosen_anew_is_kept_for_the_reader_and_the_pages_are_shown_the_findings_again() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())
    held.findings.look_at(OPENED)
    held.source.answers[OPENED.take].set_result(found_by_every_rule(OPENED.take))
    await until_reading(held.findings, FindingsReading.READ)

    await held.findings.choose(PASSES_ON.id, RuleChoice.SEND)

    assert (held.settings.record.rule_choices, sent_by_rule(held.page.told[-1])) == (
        {PASSES_ON.id: RuleChoice.SEND},
        [(NESTED.id, True), (PASSES_ON.id, True), (SHORT_NAME.id, True)],
    )


async def test_a_round_sends_the_findings_the_readers_choices_send_by_themselves_and_shows_the_pages_they_went() -> (
    None
):
    held = FindingsOfTheTest(SettingsReadHeld())
    held.findings.look_at(OPENED)
    held.source.answers[OPENED.take].set_result(found_by_every_rule(OPENED.take))
    await until_reading(held.findings, FindingsReading.READ)

    sent = held.findings.send(FIRST_ROUND_SENT, NONE_CHOSEN)

    assert ([finding.rule.id for finding in sent], sent_in(held.page.told[-1])) == (
        [NESTED.id, SHORT_NAME.id],
        [
            (NESTED.id, False, FIRST_ROUND_SENT),
            (PASSES_ON.id, False, None),
            (SHORT_NAME.id, False, FIRST_ROUND_SENT),
        ],
    )


async def test_a_finding_a_round_sent_goes_with_the_next_round_no_more() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())
    held.findings.look_at(OPENED)
    held.source.answers[OPENED.take].set_result(found_by_every_rule(OPENED.take))
    await until_reading(held.findings, FindingsReading.READ)
    held.findings.send(FIRST_ROUND_SENT, NONE_CHOSEN)

    sent = held.findings.send(SECOND_ROUND_SENT, NONE_CHOSEN)

    assert sent == []


def chosen_in(told: FindingsChanged) -> list[tuple[str, bool, bool, bool]]:
    """Each finding the pages were last told, by its rule: whether it goes, whether its rule sends it by itself, and
    whether the reader called it not useful."""
    return [(shown.finding.rule.id, shown.goes, shown.rule_sends, shown.not_useful) for shown in told.findings.findings]


async def every_rule_found(held: FindingsOfTheTest) -> None:
    """The review opened on a take each rule found one thing in, read."""
    held.findings.look_at(OPENED)
    held.source.answers[OPENED.take].set_result(found_by_every_rule(OPENED.take))
    await until_reading(held.findings, FindingsReading.READ)


async def test_a_finding_the_reader_chose_to_send_goes_with_the_round_though_its_rule_only_shows_it() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())
    await every_rule_found(held)

    await held.findings.choose_finding(finding_of(PASSES_ON, 2).fingerprint, FindingChoice.SEND)
    sent = held.findings.send(FIRST_ROUND_SENT, NONE_CHOSEN)

    assert [finding.rule.id for finding in sent] == [NESTED.id, PASSES_ON.id, SHORT_NAME.id]


async def test_a_finding_the_reader_kept_back_stays_out_of_the_round_its_rule_sends_it_with() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())
    await every_rule_found(held)

    await held.findings.choose_finding(finding_of(NESTED, 1).fingerprint, FindingChoice.KEEP_BACK)

    assert chosen_in(held.page.told[-1]) == [
        (NESTED.id, False, True, False),
        (PASSES_ON.id, False, False, False),
        (SHORT_NAME.id, True, True, False),
    ]


async def test_a_finding_called_not_useful_goes_with_no_round_until_the_reader_takes_that_back() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())
    await every_rule_found(held)
    nested = finding_of(NESTED, 1).fingerprint

    await held.findings.call_not_useful(nested, not_useful=True)
    called = chosen_in(held.page.told[-1])[0]
    await held.findings.call_not_useful(nested, not_useful=False)
    taken_back = chosen_in(held.page.told[-1])[0]

    assert (called, taken_back) == ((NESTED.id, False, True, True), (NESTED.id, True, True, False))


async def test_choosing_for_a_finding_the_take_on_screen_does_not_hold_is_refused() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())
    await every_rule_found(held)

    with pytest.raises(UnknownFindingError):
        await held.findings.choose_finding("no-such-fingerprint", FindingChoice.SEND)


async def test_choosing_whether_a_finding_a_round_sent_goes_is_refused() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())
    await every_rule_found(held)
    held.findings.send(FIRST_ROUND_SENT, NONE_CHOSEN)

    with pytest.raises(FindingSentError):
        await held.findings.choose_finding(finding_of(NESTED, 1).fingerprint, FindingChoice.KEEP_BACK)


async def test_a_finding_a_round_sent_while_a_choice_for_it_waited_stays_sent() -> None:
    """Two choices wait while a rule chosen before them waits on the reader's settings, and the round goes meanwhile:
    whether a sent finding goes is refused, and one called not useful after it went stays sent."""
    held = FindingsOfTheTest(SettingsReadHeld())
    await every_rule_found(held)
    held.settings.hold_the_next_read()
    rule_chosen = asyncio.create_task(held.findings.choose(PASSES_ON.id, RuleChoice.SHOW))
    async with asyncio.timeout(SETTLE_SECONDS):
        await held.settings.read_held.wait()
    send_chosen = asyncio.create_task(
        held.findings.choose_finding(finding_of(NESTED, 1).fingerprint, FindingChoice.SEND)
    )
    not_useful_called = asyncio.create_task(
        held.findings.call_not_useful(finding_of(SHORT_NAME, 3).fingerprint, not_useful=True)
    )
    await asyncio.sleep(0)

    held.findings.send(FIRST_ROUND_SENT, NONE_CHOSEN)
    held.settings.let_go()
    await rule_chosen
    await not_useful_called

    with pytest.raises(FindingSentError):
        await send_chosen
    [nested, _, short_name] = (await held.findings.shown()).findings
    assert (nested.sent_in_round, short_name.sent_in_round, short_name.not_useful) == (
        FIRST_ROUND_SENT,
        FIRST_ROUND_SENT,
        True,
    )


async def test_a_finding_chosen_to_send_goes_with_a_round_sent_while_the_pages_are_shown_the_choice() -> None:
    """The round goes while the choice waits on the reader's settings to show the pages: the choice is kept first."""
    held = FindingsOfTheTest(SettingsReadHeld())
    await every_rule_found(held)
    held.settings.hold_the_next_read()
    chosen = asyncio.create_task(held.findings.choose_finding(finding_of(PASSES_ON, 2).fingerprint, FindingChoice.SEND))
    async with asyncio.timeout(SETTLE_SECONDS):
        await held.settings.read_held.wait()

    sent = held.findings.send(FIRST_ROUND_SENT, NONE_CHOSEN)
    held.settings.let_go()
    await chosen

    assert [finding.rule.id for finding in sent] == [NESTED.id, PASSES_ON.id, SHORT_NAME.id]


async def test_choosing_for_a_rule_the_review_does_not_run_is_refused() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())

    with pytest.raises(UnknownRuleError):
        await held.findings.choose("other/python/no-such-rule", RuleChoice.SEND)


async def until_every_task_is_done() -> None:
    """Return once every task but the test's own has finished: whatever the review would still tell, it has."""
    async with asyncio.timeout(SETTLE_SECONDS):
        await asyncio.gather(*(asyncio.all_tasks() - {asyncio.current_task()}))


async def read_while_a_take_is_shown(held: FindingsOfTheTest) -> None:
    """Return once the opened take is read and its findings wait on the reader's settings to be shown."""
    held.findings.look_at(OPENED)
    async with asyncio.timeout(SETTLE_SECONDS):
        while not held.page.told:
            await asyncio.sleep(0)
    held.settings.hold_the_next_read()
    held.source.answers[OPENED.take].set_result(found_by_every_rule(OPENED.take))
    async with asyncio.timeout(SETTLE_SECONDS):
        await held.settings.read_held.wait()


async def test_a_review_that_ends_while_findings_wait_on_the_readers_settings_tells_them_to_no_page() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())
    await read_while_a_take_is_shown(held)

    held.lifetime.end(EndReason.FINISHED)
    held.settings.let_go()
    await until_every_task_is_done()

    assert held.page.told[-1] == ReviewEnded(finished=True)


async def test_a_rule_chosen_while_findings_wait_on_the_readers_settings_is_shown_last() -> None:
    held = FindingsOfTheTest(SettingsReadHeld())
    await read_while_a_take_is_shown(held)

    choosing = asyncio.create_task(held.findings.choose(PASSES_ON.id, RuleChoice.OFF))
    await asyncio.sleep(0)
    held.settings.let_go()
    async with asyncio.timeout(SETTLE_SECONDS):
        await choosing
    await until_reading(held.findings, FindingsReading.READ)

    assert sent_by_rule(held.page.told[-1]) == [(NESTED.id, True), (SHORT_NAME.id, True)]


async def test_the_findings_asked_for_once_a_later_take_is_looked_at_are_of_that_take() -> None:
    """Asked at once, before the look at it has told any page: never the findings of the take it replaces."""
    held = FindingsOfTheTest(SettingsReadHeld())
    held.findings.look_at(OPENED)
    held.source.answers[OPENED.take].set_result(found_in(OPENED.take))
    await until_reading(held.findings, FindingsReading.READ)

    held.findings.look_at(RETAKEN)
    shown = await held.findings.shown()

    assert (shown.take, shown.reading) == (RETAKEN.take, FindingsReading.DETECTING)
