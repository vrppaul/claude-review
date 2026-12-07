"""One review, whole: everything it holds, and everything that happens to it, in one owner.

The review is read in a page and answered by an agent in another process,
and the two never talk to each other directly. Everything one hands the
other passes through here: what the reader asks lands in the agent's inbox,
what the agent says is told to every page on screen, and what the review
holds — its content, its rounds, the threads the page described — is kept
by the part that answers for it.

`Review` is made of those parts, each the one keeper of its own:
`ReviewLifetime` of when the review ends and why, `BrowserPresence` of
whether it is on the reader's screen, `Answerer` of the agent answering it,
`AgentInbox` of what the reader handed over for the agent, `RoundTracker`
of which round is being written, `Conversation` of what was said in the
panel, `ReaderThreads` of the threads the page holds, `ReviewStory` of the
story told of its change and of the reader's asking for one,
`ReviewChecks` of the checks the agent ran, `ReviewFindings` of what its
detectors found on the lines a take added, the `ReviewRecord` of what it
keeps of itself to go on from if it is opened again, and the
`ContentSource` of where its content comes from. Those two
are handed in: its host says where the record is kept, and picks the
source by what was opened, so a review of files is never handed git, and
the review reads what it was opened on from it. `ThreadHandover`
makes a thread's screenshots files the agent may open, and a
`RoundFormatter`, chosen once for the kind of review, writes a round as it
is sent.
"""

import asyncio
from collections.abc import Awaitable
from contextlib import AbstractContextManager
from typing import assert_never

import structlog
from pydantic import BaseModel

from claude_review.domain.checks import CheckReport
from claude_review.domain.code_names import CodePlace, NameFound, NamesFound, NamesTouched
from claude_review.domain.exceptions import ReviewEndedError, UnknownFileError
from claude_review.domain.findings import FindingChoice, FindingsShown
from claude_review.domain.interfaces import Clock, PageChannel
from claude_review.domain.kept_review import KeptReview
from claude_review.domain.line_history import FileBlame, LinesHistory
from claude_review.domain.models import (
    AgentEvent,
    AgentWork,
    Anchor,
    CommentSeverity,
    FilePath,
    FileWindow,
    HeldInPanel,
    LineAnchor,
    LineSide,
    LineSpan,
    NamedFile,
    OpenedFileOfTake,
    PanelCancel,
    PanelEntry,
    PanelMessage,
    ProgressStep,
    RoundInPanel,
    RoundSubmission,
    SaidInPanel,
    StoryCancelled,
    StoryRequested,
    Thread,
    ThreadAsHanded,
    ThreadDraft,
    ThreadQuestion,
    TurnAuthor,
    VersionKey,
    VersionOnOffer,
)
from claude_review.domain.page_events import (
    DiffRetaken,
    FileShown,
    PanelEntryChanged,
    RoundBegan,
    StoryAskingChanged,
    StoryTold,
    ThreadAnswered,
    ThreadRaised,
    ThreadsHandedOver,
    TreeMoved,
)
from claude_review.domain.rules import LanguageStanding, RuleChoice, RuleId
from claude_review.domain.story import Step, Story, StoryAsking, StoryHeld
from claude_review.services.anchor_service import AnchorService, LineAnchorHandler, StoryAnchorHandler, TakeUnread
from claude_review.services.exit_report import exit_report
from claude_review.services.image_service import ImageService, StoredImage
from claude_review.services.place_words import place_in_words
from claude_review.services.review.agent_inbox import AgentInbox, Silence
from claude_review.services.review.answerer import ANSWERER_LEASE_SECONDS, Answerer
from claude_review.services.review.browser_presence import (
    FIRST_PAGE_DEADLINE_SECONDS,
    RELOAD_GRACE_SECONDS,
    BrowserPresence,
)
from claude_review.services.review.content_sources import ContentSource, DiffView, Retaken
from claude_review.services.review.conversation import Conversation
from claude_review.services.review.reader_threads import ReaderThreads
from claude_review.services.review.review_checks import ReviewChecks
from claude_review.services.review.review_findings import ReviewFindings
from claude_review.services.review.review_lifetime import EndReason, ReviewLifetime
from claude_review.services.review.review_record import ReviewRecord
from claude_review.services.review.review_story import ReviewStory
from claude_review.services.review.round_tracker import RoundTracker
from claude_review.services.review.standing import CatchUp, ReviewStanding
from claude_review.services.review.thread_handover import ThreadHandover
from claude_review.services.round_formatter import RoundFormatter

log = structlog.get_logger()


class TakenAgain(BaseModel):
    """The diff taken again, as the agent is told it: the take, and the checks it left to run again."""

    retaken: Retaken
    # By name, each check a file changed under since it ran, or that nobody can say none did
    checks_out_of_date: list[str]


class Review:
    """One review: its content, its rounds, its conversation, and the two sides it passes between."""

    def __init__(
        self,
        source: ContentSource,
        *,
        page: PageChannel,
        clock: Clock,
        images: ImageService,
        record: ReviewRecord,
    ) -> None:
        # What it was opened on, read from the source made from it: handed once, it cannot be another's
        opening = source.opening
        self._title = opening.title
        self._where = opening.where
        self._identity = opening.identity_digest
        self._opened_against = opening.opened_against
        self._page = page
        self._images = images
        self._presence = BrowserPresence(
            reload_grace=RELOAD_GRACE_SECONDS, first_page_deadline=FIRST_PAGE_DEADLINE_SECONDS
        )
        self._lifetime = ReviewLifetime(page)
        self._rounds = RoundTracker()
        self._answerer = Answerer(page, clock, lease_seconds=ANSWERER_LEASE_SECONDS)
        self._conversation = Conversation(clock)
        self._threads = ReaderThreads()
        self._handover = ThreadHandover(images)
        self._source = source
        self._story = ReviewStory(clock, takes=source, takes_a_story=source.is_a_change)
        self._inbox = AgentInbox(self._lifetime, standing=self._story)
        self._checks = ReviewChecks(source, clock, page)
        self._findings = ReviewFindings(source, page, self._lifetime, settings=record.settings)
        self._record = record
        # Chosen once: a review of a conversation quotes what each comment is
        # on, since the agent will not have the conversation in front of it
        self._formatter = RoundFormatter.for_mode(opening.mode)

    @property
    def lifetime(self) -> ReviewLifetime:
        """Whether the review is still running: what whoever hosts it runs its parts until."""
        return self._lifetime

    def standing(self) -> ReviewStanding:
        """What the review is and where it has got to, in one piece."""
        return ReviewStanding(
            title=self._title,
            where=self._where,
            identity=self._identity,
            opened_against=self._opened_against,
            round=self._rounds.current,
            answerer_attached=self._answerer.attached,
            agent=self._answerer.status,
            takes_a_story=self._story.takes_a_story,
            story_asking=self._story.asking,
            checks=self._checks.held,
        )

    def catch_up(self) -> CatchUp:
        """What an agent arriving late is told: an index of the review, nothing handed over."""
        return CatchUp(
            standing=self.standing(),
            file_count=len(self._source.content.files),
            threads=self._threads.held,
            panel=[entry for held in self._conversation.held if (entry := self._as_an_agent_reads(held)) is not None],
            rounds_taken=self._conversation.rounds_taken,
        )

    def conversation_held(self) -> list[HeldInPanel]:
        """What the panel holds, oldest first: what a page opening draws, whatever its draft holds."""
        return self._conversation.held

    def answers_to(self, identity: str) -> bool:
        """Whether a page naming this identity reads this review, rather than one that ran on its port before."""
        return identity == self._identity

    def page_open(self) -> AbstractContextManager[None]:
        """Count a page as open on the review for as long as this lasts."""
        return self._presence.page_open()

    def page_reached_round(self, number: int) -> None:
        """Take the round a page says it had got to, never going back."""
        self._rounds.catch_up(number)

    def page_holds(self, threads: list[ThreadDraft], unreadable_ids: list[str], *, unnamed_count: int) -> None:
        """Take the threads a page says it holds, the ids of those it could not say, and how many had not even an id."""
        self._threads.hold(threads, unreadable_ids, unnamed_count=unnamed_count)

    def threads_held(self) -> list[ThreadDraft]:
        """The threads the review holds: as a page last said them, and the agent's own however a page left them."""
        return self._threads.held

    def threads_handed(self) -> dict[str, ThreadAsHanded]:
        """What the agent has of each thread it raised or was handed, by thread."""
        return self._threads.handed_over()

    def agent_called(self) -> None:
        """Note that the agent is still there: every call it makes renews its lease."""
        self._answerer.heard()

    def report_work(
        self, *, message_id: str | None, text: str, files: list[FilePath], steps: list[ProgressStep]
    ) -> None:
        """Say what the agent is doing, replacing whatever was showing; nothing said ends it.

        The files are any the agent names, the diff holding them or not: it
        works on files it is about to make, and the page says of each that
        neither the change nor its base holds that it is not in the diff yet.
        """
        named = self._named(files)
        self._answerer.report_work(message_id=message_id, text=text, files=named, steps=steps)

    def report_status(self, *, model: str | None, context: str | None) -> None:
        """Take what the agent says about itself."""
        self._answerer.report_status(model=model, context=context)

    async def report_check(self, report: CheckReport) -> None:
        """Take a check the agent ran, in the round being written, in place of any reported under its name.

        Raises:
            NoRepositoryError: if the review's content did not come from a repository: no tree for it to run on.
        """
        paths_in_base = frozenset(failure.path for failure in report.failures if self._source.base_holds(failure.path))
        await self._checks.report(report, round_number=self._rounds.current, paths_in_base=paths_in_base)

    async def keep_image(self, content: bytes) -> StoredImage:
        """Keep an image the reader is about to send."""
        stored = await self._images.keep(content)
        log.info("image_kept", image_id=stored.image_id, size=stored.size)
        return stored

    def kept_image(self, image_id: str) -> StoredImage:
        """An image this review keeps."""
        return self._images.kept(image_id)

    async def discard_image(self, image_id: str) -> None:
        """Drop an image the reader took off before sending it."""
        await self._images.discard(image_id)
        log.info("image_discarded", image_id=image_id)

    async def discard_unsent_images(self) -> None:
        """Once the review has ended, drop every image the reader pasted and never sent: nobody will send it now."""
        await self._images.discard_unsent()

    async def view(self, base: VersionKey | None, *, ignore_whitespace: bool) -> DiffView:
        """The diff against a base the review offers, its own when None."""
        return await self._source.view(base, ignore_whitespace=ignore_whitespace)

    async def offer(self) -> list[VersionOnOffer]:
        """The bases the diff can be read against."""
        return await self._source.offer()

    async def file_window(self, path: str, start: int, end: int) -> FileWindow:
        """Lines a hunk left out, so the reader can widen its context."""
        return await self._source.file_window(path, start, end)

    async def blob_lines(self, blob: str) -> list[str]:
        """Every line of any file's content the repository keeps, by its full id: a side of a diff's file."""
        return await self._source.blob_lines(blob)

    async def name_at(self, place: CodePlace) -> NameFound:
        """The name at a place the reader points at, and every place it stands in the take on screen."""
        return await self._source.name_at(place)

    async def names_touched(self, base: VersionKey | None, *, ignore_whitespace: bool) -> NamesTouched:
        """The names the change touched in each file of the diff `view` reads alike, and which take that is."""
        return await self._source.names_touched(base, ignore_whitespace=ignore_whitespace)

    async def names_found(self, text: str, base: VersionKey | None, *, ignore_whitespace: bool) -> NamesFound:
        """The names outlining files of the take that hold a text, those `names_touched` reads alike left out."""
        return await self._source.names_found(text, base, ignore_whitespace=ignore_whitespace)

    async def make_names_ready(self) -> None:
        """Begin outlining every file of the take on screen, for the searches the reader is about to type."""
        await self._source.make_names_ready()

    async def file_of_take(self, path: str) -> OpenedFileOfTake:
        """A file of the take on screen as the reader opens it: whole, or saying why none of its lines are read."""
        return await self._source.file_of_take(path)

    async def blame(self, path: str) -> FileBlame:
        """Who changed each line of a file of the change last, as the review's base holds it."""
        return await self._source.blame(path)

    async def line_history(self, path: str, lines: LineSpan) -> LinesHistory:
        """How some lines of a file of the change came to be, as the review's base holds them, newest change first."""
        return await self._source.line_history(path, lines)

    async def findings_shown(self) -> FindingsShown:
        """The findings on the lines the latest take added, as far as their reading has got, as the reader chose
        each rule's findings do."""
        return await self._findings.shown()

    async def rules(self) -> list[LanguageStanding]:
        """Every rule the review's detectors run, by the language it is written for, with what its findings do for the
        reader now."""
        return await self._findings.rules()

    async def choose_rule(self, rule: RuleId, choice: RuleChoice) -> list[LanguageStanding]:
        """Keep what the reader chose a rule's findings do in every review, and show the pages the findings again.

        Raises:
            UnknownRuleError: if none of the review's detectors runs the rule.
        """
        return await self._findings.choose(rule, choice)

    async def choose_finding(self, fingerprint: str, choice: FindingChoice) -> None:
        """Keep whether the reader chose to send a finding with their next round, and show the pages the findings
        again.

        Raises:
            UnknownFindingError: if the take on screen holds no such finding.
            FindingSentError: if a round sent it already.
        """
        await self._findings.choose_finding(fingerprint, choice)
        await self._keep()

    async def call_finding_not_useful(self, fingerprint: str, *, not_useful: bool) -> None:
        """Keep that the reader called a finding not useful, or took that back, and show the pages the findings again.

        Raises:
            UnknownFindingError: if the take on screen holds no such finding.
        """
        await self._findings.call_not_useful(fingerprint, not_useful=not_useful)
        await self._keep()

    async def follow(self, anchors: list[Anchor]) -> list[Anchor]:
        """Where each anchor is in the content and the story as they now stand, or that what it was on is gone."""
        found = await self._anchors_reading(anchors)
        return [found.follow(anchor) for anchor in anchors]

    async def open(self) -> None:
        """Note what the review opens on, before any page or agent can reach it, and ask for its story if wanted.

        A review opened again before its reader finished it goes on as it was
        kept: in its round, with its story followed onto the code as it now
        stands, wanted as it was. One opened for the first time wants its story
        where the reader has every review's story written as it opens, as their
        settings say now.
        """
        kept = await self._record.opening()
        self._rounds.catch_up(kept.round)
        await self._source.open(self._rounds)
        self._findings.go_on_from(kept.findings)
        self._findings.look_at(self._source.content)
        self._tell_asking(
            await self._story.open(
                kept.story, self._source.content, round_number=self._rounds.current, wanted=kept.story_wanted
            )
        )
        # Kept from its opening on: opened again, a review is never taken for one opened for the first time
        await self._keep()

    def work_under_way(self) -> AgentWork | None:
        """What the agent says it is doing now, if anything: a page opening, or coming back, learns it here."""
        return self._answerer.work

    async def next_event(self, *, within: float, caller_left: Awaitable[None]) -> AgentEvent | Silence:
        """The next thing the reader handed over, for the agent asking.

        Waiting is what says most plainly that an agent is there, which is
        what makes rounds worth offering in the review. A story asked for is
        handed over once nothing the reader said waits, and says what went
        stale of the story held as the agent takes it: the last retake before
        then is what it is told of.
        """
        with self._answerer.waiting():
            taken = await self._inbox.take(within=within, caller_left=caller_left)
            # Told the pages with no await since the story was claimed: the reader's stopping finds the
            # request either still waiting or noted as taken, never between
            if isinstance(taken, StoryRequested):
                self._tell_asking(self._story.asking)
                log.info("story_request_taken")
            elif isinstance(taken, PanelMessage | RoundSubmission):
                # The reader's turn the panel holds, now with the agent: the same id for a message and a round
                for held in self._conversation.taken(taken.message_id):
                    self._tell_held(held)
            return taken

    def ask(self, question_id: str, thread: ThreadDraft) -> None:
        """Take a question asked in one thread, for the agent to pick up.

        Raises:
            QuestionNotInThreadError: if the question names nothing the reader said in the thread.
            AnchorLinesNotShownError: if the thread names lines it does not quote.
            HandedWordsChangedError: if the thread changes what the agent has of it.
        """
        asked = thread.part_asked(question_id)
        self._check_threads([thread])
        [handed] = self._hand_over([thread])
        # Handed over with the thread already; named again, they are the same
        # files. Like every image in the thread, one this review does not keep
        # is left out: after a restart a screenshot is gone however recently it
        # was pasted, and nothing here can tell the two apart.
        images = self._handover.kept_images(asked.images)
        self._inbox.hand_in(ThreadQuestion(question_id=question_id, body=asked.body, images=images, thread=handed))
        log.info("thread_question", thread_id=thread.thread_id, where=place_in_words(handed.anchor))

    def take_message(self, *, message_id: str, body: str, threads: list[ThreadDraft], image_ids: list[str]) -> None:
        """Take what the reader typed in the panel, for the agent to pick up.

        Raises:
            ImagesNotKeptError: if it names an image this review does not keep.
            AnchorLinesNotShownError: if a thread it points at names lines it does not quote.
            HandedWordsChangedError: if a thread it points at changes what the agent has of it.
        """
        self._check_threads(threads)
        # Pasted a moment ago, so an image this review does not keep is a fault
        # to report, not a screenshot to leave out quietly. Checked before any
        # is handed over, so a refused message leaves none of them kept for good.
        self._images.require(image_ids)
        handed = self._images.hand_over(image_ids).paths
        self._answerer.message_arrived()
        self._inbox.hand_in(
            PanelMessage(
                message_id=message_id,
                body=body,
                threads=self._hand_over(threads),
                images=handed,
            )
        )
        self._tell_held(
            self._conversation.reader_said(
                message_id=message_id, body=body, images=image_ids, threads=[thread.thread_id for thread in threads]
            )
        )
        log.info("panel_message", message_id=message_id, threads=len(threads), images=len(handed))

    def take_back(self, message_id: str) -> None:
        """Take back a message the agent has not answered yet: a request it picks up, not a kill.

        Raises:
            NotReadersMessageError: if it names a round, or the agent's words; nothing is handed to the agent then.
            MessageAnsweredError: if the agent has answered it; nothing is handed to the agent then.
        """
        self._tell_held(self._conversation.taken_back(message_id))
        self._inbox.hand_in(PanelCancel(message_id=message_id))
        self._answerer.end_work_for(message_id)
        log.info("panel_cancelled", message_id=message_id)

    def agent_says(self, *, message_id: str | None, body: str, files: list[FilePath]) -> None:
        """Tell the pages what the agent says in the panel: an answer to a message or a round, or the agent first.

        The files are any the agent names, as the work it reports names them.
        """
        for held in self._conversation.agent_said(message_id=message_id, body=body, files=self._named(files)):
            self._tell_held(held)
        self._answerer.end_work_for(message_id)
        log.info("panel_answer", message_id=message_id, unprompted=message_id is None)

    def answer_thread(self, *, thread_id: str, question_id: str | None, body: str) -> None:
        """Tell the pages the answer to a question asked in a thread.

        Raises:
            UnknownThreadError: if the review never heard of the thread: no page would show the answer.
        """
        self._threads.require(thread_id)
        self._page.tell(ThreadAnswered(thread_id=thread_id, question_id=question_id, body=body))
        log.info("thread_reply", thread_id=thread_id, question_id=question_id)

    def show(self, file: FilePath) -> None:
        """Take the reader to a file, which they asked to be taken to.

        Raises:
            UnknownFileError: if the review holds no such file: the page would take them nowhere.
        """
        if file not in self._source.content.paths:
            msg = f"{file} is not in this review"
            raise UnknownFileError(msg)
        self._page.tell(FileShown(file=file))
        log.info("file_shown", file=file)

    async def raise_thread(self, anchor: LineAnchor, *, body: str, severity: CommentSeverity) -> str:
        """Put the agent's own thread on the lines the anchor names, and say its id.

        The anchor is checked against the content on screen and quoted from
        it, because the quote is what lets the thread find its code again: a
        new line is quoted from its file as the take holds it whole.

        Raises:
            UnknownAnchorFileError, AnchorLinesNotShownError, AnchorTooLongError:
                if the anchor names lines the content does not show.
        """
        quoted = (await self._anchors_reading([anchor])).quote(anchor)
        thread_id = self._threads.raise_id()
        has = self._threads.raised(
            ThreadDraft(
                thread_id=thread_id,
                anchor=quoted,
                severity=severity,
                body=body,
                images=[],
                turns=[],
                raised_by=TurnAuthor.AUTHOR,
                resolved=False,
            ),
            round_number=self._rounds.current,
        )
        self._page.tell(ThreadRaised(thread_id=thread_id, anchor=quoted, body=body, severity=severity))
        # What the agent has of it is told as of every thread it has, so every page holds it alike
        self._page.tell(ThreadsHandedOver(handed={thread_id: has}))
        log.info("thread_raised", thread_id=thread_id, where=place_in_words(quoted))
        return thread_id

    def read_thread(self, thread_id: str) -> Thread:
        """Hand over one thread the page holds, in full: read, its images are the agent's to open from now on.

        Raises:
            UnknownThreadError: if the page holds no such thread.
        """
        [read] = self._hand_over([self._threads.find(thread_id)])
        return read

    async def submit(self, *, threads: list[ThreadDraft], body: str | None, ends: bool) -> RoundSubmission:
        """Send what has been written as a round, and either end the review or carry on to the next round.

        The reader's choices for the findings that go with it are read first;
        from the check that the review is still open on, nothing is awaited
        until the round is sent, so a second round sent at once finds the
        review ended or the next round begun.

        Raises:
            ReviewEndedError: if the review has already ended.
            AnchorLinesNotShownError: if a thread names lines it does not quote.
            HandedWordsChangedError: if a thread changes what the agent has of it.
        """
        chosen = await self._findings.chosen()
        if self._lifetime.has_ended:
            msg = "Review already submitted"
            raise ReviewEndedError(msg)
        self._check_threads(threads)

        number = self._rounds.current
        findings = self._findings.send(number, chosen)
        result = self._formatter.format(
            self._hand_over(threads),
            body,
            findings=findings,
            round_number=number,
            anchors=self._anchors_of_the_diff,
        )
        # The reader's turn in the panel, whose id the agent's answer names, as an answer names a message
        sent = self._conversation.round_sent(
            number=number,
            summary=(body or "").strip(),
            threads=[thread.thread_id for thread in threads],
            finding_count=len(findings),
        )
        self._tell_held(sent)
        submission = RoundSubmission(
            number=number, message_id=sent.said_id, markdown=result.markdown, comment_count=result.comment_count
        )
        self._rounds.sent(submission)
        self._inbox.hand_in(submission)

        if ends:
            self._lifetime.end(EndReason.FINISHED)
        else:
            self._page.tell(RoundBegan(number=self._rounds.begin_next()))

        log.info("review_submitted", comment_count=result.comment_count, round=number, ended=ends)
        await self._keep()
        return submission

    async def tell_story(self, story: Story[Step]) -> StoryHeld:
        """Take the story the agent tells of the change, whole, in place of any it told before.

        Told of the review's own diff as it stands when the story arrives,
        whatever base a page reads, and kept with the round it arrived in
        and the take it was told of. Every page open is told there is one,
        and reads it from here; then that it ended the reader's asking for
        one, asked for or not, stopped or not.

        Raises:
            NoRepositoryError: if the review is of no change: files read once, or a conversation.
            StoryRefusedError: if anything is wrong with the story, carrying all of it.
        """
        held = await self._story.tell(story, self._source.content, round_number=self._rounds.current)
        # The asking ended as the story came to be held, with no await since: a stop no agent took would hand
        # the next one a story to stop writing
        self._inbox.withdraw(StoryCancelled())
        self._page.tell(StoryTold())
        self._page.tell(StoryAskingChanged(asking=self._story.asking))
        log.info(
            "story_told",
            chapters=len(held.story.chapters),
            left_out=len(held.story.left_out),
            round=held.round,
            take=held.take,
        )
        await self._keep()
        return held

    async def ask_for_story(self) -> None:
        """Take the reader's asking for a story of the change, for an agent to pick up, and tell the pages it is asked.

        Asked once however often it is said: while a story is awaited, or
        the one held is current, nothing changes. Over a story a round moved
        the code on under, it asks for that story told again. With no agent
        there the request waits for the first that asks, once nothing the
        reader said is left for it.

        Raises:
            NoRepositoryError: if the review is of no change: files read once, or a conversation.
        """
        self._tell_asking(self._story.ask())
        await self._keep()

    async def stop_story(self) -> None:
        """Stop the story the reader asked for, and tell the pages it is stopped; with none awaited, nothing changes.

        A request no agent took is taken back, and no agent hears of it or
        of its stopping. One an agent took cannot be: the agent is handed
        the word to stop, and decides what to do about it.
        """
        self._story_stopped(self._story.stop())
        await self._keep()

    def story_held(self) -> StoryHeld | None:
        """The story the review holds, on the take of its change on screen: None while nobody has told one."""
        return self._story.held

    async def retake(self) -> TakenAgain:
        """Take the diff again, after the work a round asked for, follow the story told onto it, and tell the pages.

        The source takes one retake at a time and reads the round from the
        review's rounds once its turn comes, so a round sent while git works
        is not its round. Followed before the pages are told, so a page that
        reads the diff and then the story reads both of one take.

        Raises:
            NoRepositoryError: if the review's content did not come from a repository.
        """
        retaken = await self._source.retake(self._rounds)
        self._tell_asking(await self._story.follow(self._source.content, round_number=retaken.round))
        self._page.tell(DiffRetaken(file_count=retaken.file_count, changes=retaken.changes))
        # Read in the background: the agent goes on without waiting for the parsing
        self._findings.look_at(self._source.content)
        # Now, not as the watch last heard the tree: the agent retakes the moment it stops editing
        await self._checks.measure()
        await self._keep()
        return TakenAgain(retaken=retaken, checks_out_of_date=self._checks.names_out_of_date)

    def end(self) -> None:
        """End a review that was kept open for rounds."""
        self._lifetime.end(EndReason.FINISHED)

    async def end_once_its_reader_is_gone(self) -> None:
        """End the review once its page is closed rather than reloaded, or none opened it in time.

        Ended for everyone, an agent waiting included, with the reason the
        presence gives: held as a future, so that it can be read once the wait
        is over.
        """
        gone = asyncio.ensure_future(self._presence.until_gone())
        if await self._lifetime.before_the_end(gone):
            self._lifetime.end(gone.result())

    async def tell_when_the_tree_moves(self) -> None:
        """Tell the pages how far the tree stands from the diff each time it changes, from the first page on.

        Said, never acted on: the reader decides when to take the diff again.
        """
        if await self._lifetime.before_the_end(self._presence.until_first_page()):
            # For a check reported before anything watched the tree
            await self._checks.measure()
            async for moved in self._source.tree_moves(self._lifetime):
                self._page.tell(TreeMoved(moved_count=moved))
                await self._checks.measure()

    def exit_report(self) -> str:
        """What the review hands back as it ends: its rounds, and whatever the agent never took."""
        return exit_report(self._rounds.last_sent, self._inbox.drain())

    def _tell_asking(self, asking: StoryAsking | None) -> None:
        """Tell the pages how the asking for a story now stands, where it changed."""
        if asking is not None:
            self._page.tell(StoryAskingChanged(asking=asking))
            log.info("story_asking_changed", taken=asking.taken_at is not None, stopped=asking.stopped)

    def _tell_held(self, held: HeldInPanel | None) -> None:
        """Tell the pages something in the panel as it is now held, where anything there changed."""
        if held is not None:
            self._page.tell(PanelEntryChanged(entry=held))

    def _story_stopped(self, stopped: StoryAsking | None) -> None:
        """Tell the pages a story awaited was stopped, and the agent too where it had taken the request already.

        A request no agent took goes to none once stopped. One an agent took
        cannot be taken back: the agent is handed the word to stop, and
        decides what to do about it.
        """
        if stopped is None:
            return
        if stopped.taken_at is not None:
            self._inbox.hand_in(StoryCancelled())
        self._page.tell(StoryAskingChanged(asking=stopped))
        log.info("story_stopped")

    async def _keep(self) -> None:
        """Keep what the review would go on from if it were opened again now: its round, its story, and what the reader
        chose for its findings and the rounds that sent them.

        Nothing once its reader finished it: it is forgotten as its serving
        ends, and a record written after would bring it back. However else
        it ended, what a request still under way changes is kept.
        """
        if self._lifetime.reason is not EndReason.FINISHED:
            await self._record.keep(
                KeptReview(
                    round=self._rounds.current,
                    story=self._story.kept,
                    story_wanted=self._story.wanted,
                    findings=self._findings.kept,
                )
            )

    def _check_threads(self, threads: list[ThreadDraft]) -> None:
        """Refuse threads the agent cannot be handed as they are, before any of them is handed over with its images.

        Raises:
            AnchorLinesNotShownError: if one names lines it does not quote.
            HandedWordsChangedError: if one changes what the agent has of it.
        """
        anchors = self._anchors_of_the_diff
        for thread in threads:
            anchors.check_quote(thread.anchor)
        self._threads.check_handed(threads)

    @property
    def _anchors_of_the_diff(self) -> AnchorService:
        """Every kind of anchor, read against the diff alone and the story told: nothing awaited, for a round."""
        # A round quotes lines only of a conversation, which has no take to read
        return AnchorService(
            lines=LineAnchorHandler(self._source.content.files, TakeUnread()), story=self._story_anchors
        )

    async def _anchors_reading(self, anchors: list[Anchor]) -> AnchorService:
        """Every kind of anchor, read against the take on screen and the story told, each file named read at once."""
        named = frozenset(
            anchor.file for anchor in anchors if isinstance(anchor, LineAnchor) and anchor.side is LineSide.NEW
        )
        return AnchorService(lines=await self._source.line_anchors(named), story=self._story_anchors)

    @property
    def _story_anchors(self) -> StoryAnchorHandler:
        """Anchors on the story's words, read against the story told: none while nobody has told one."""
        held = self._story.held
        return StoryAnchorHandler(None if held is None else held.story)

    def _hand_over(self, threads: list[ThreadDraft]) -> list[Thread]:
        """Threads as the agent is handed them, each one it may answer in from now on.

        The pages are told at once what the agent now has of each, words and
        all, which are not the reader's to rewrite, and what a page takes in
        place of its own where the agent was handed an older copy. A round of no
        threads hands nothing over, and tells nothing.
        """
        handed = {
            thread.thread_id: self._threads.handed(thread, round_number=self._rounds.current) for thread in threads
        }
        if handed:
            self._page.tell(ThreadsHandedOver(handed=handed))
        return [self._handover.thread(thread) for thread in threads]

    def _as_an_agent_reads(self, held: HeldInPanel) -> PanelEntry | None:
        """Words said in the panel, their screenshots as the files the agent was handed them as; a round, nothing.

        A round reached the agent as a round, and its threads are in the catch-up's own list.
        """
        match held:
            case SaidInPanel():
                kept = [self._images.find(image_id) for image_id in held.images]
                return PanelEntry(
                    message_id=held.message_id,
                    author=held.author,
                    body=held.body,
                    at=held.at,
                    images=[stored.path for stored in kept if stored is not None],
                )
            case RoundInPanel():
                return None
            case _:
                assert_never(held)

    def _named(self, paths: list[FilePath]) -> list[NamedFile]:
        """The files the agent names, each saying whether the review's base holds it."""
        return [NamedFile(path=path, held_by_base=self._source.base_holds(path)) for path in paths]
