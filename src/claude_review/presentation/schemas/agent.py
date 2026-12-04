"""What passes between the review and its agent: what the reader handed over, and what the agent says back."""

from enum import StrEnum, auto
from pathlib import Path
from typing import Annotated, Literal, Self, assert_never

from pydantic import AfterValidator, Field, StrictBool

from claude_review.domain import models
from claude_review.domain.models import EpochMillis, FilePath, StepText, TurnAuthor
from claude_review.presentation.schemas.base import (
    MAX_FILES_NAMED,
    MAX_TEXT_LENGTH,
    LinesWritten,
    SafeId,
    SaidWords,
    Schema,
    made_or_none,
)
from claude_review.presentation.schemas.checks import Check
from claude_review.presentation.schemas.threads import SaysSomething, Thread, ThreadDraft, ThreadSummary

# The most threads one panel message may point at
MAX_THREADS_IN_MESSAGE = 50

# The longest what is being done may be said in. It is a state that replaces
# itself, not a log, so a line or two is all it ever needs.
MAX_PROGRESS_LENGTH = 500

# What the work is being said as, which may be nothing: the work is over
ProgressText = Annotated[str, Field(max_length=MAX_PROGRESS_LENGTH)]

# The most branches the work is shown as at once
MAX_PROGRESS_STEPS = 20

# How a refusal lists the names a list repeats
NAMES_SEPARATOR = ", "

# The longest the agent may say which model it is, or how full its context is
MAX_STATUS_LENGTH = 200
StatusText = Annotated[str, Field(max_length=MAX_STATUS_LENGTH)]


class AgentStatus(Schema):
    """What the agent has said about itself: nothing until it reports, never a zero standing in for it."""

    model: str | None
    context: str | None
    # When it last reported, so the panel can say how old the numbers are
    at: EpochMillis | None

    @classmethod
    def from_domain(cls, status: models.AgentStatus) -> Self:
        return cls(model=status.model, context=status.context, at=status.at)


class ProgressStep(Schema):
    """One branch of the work: something being done, or something done."""

    text: StepText
    done: StrictBool

    @classmethod
    def from_domain(cls, step: models.ProgressStep) -> Self:
        return cls(text=step.text, done=step.done)

    def to_domain(self) -> models.ProgressStep:
        return models.ProgressStep(text=self.text, done=self.done)


def _refuse_repeats(names: list[str]) -> None:
    """Refuse a list that names anything more than once, naming what it repeats.

    Raises:
        ValueError: if a name comes again after its first time.
    """
    repeated = dict.fromkeys(name for position, name in enumerate(names) if name in names[:position])
    if repeated:
        msg = f"names {NAMES_SEPARATOR.join(repeated)} more than once"
        raise ValueError(msg)


def _each_file_once(files: list[str]) -> list[str]:
    _refuse_repeats(files)
    return files


def _each_branch_once(steps: list[ProgressStep]) -> list[ProgressStep]:
    _refuse_repeats([step.text for step in steps])
    return steps


# Files hung off what the agent says, a chip each the reader can jump by. Each
# once: the page tells the chips apart by their paths, and a second chip for a
# file says nothing the first did not.
NamedPaths = Annotated[list[FilePath], Field(max_length=MAX_FILES_NAMED), AfterValidator(_each_file_once)]

# What the work has branched into, each branch once: the reader tells them
# apart by what they say, and so does the page
WorkBranches = Annotated[list[ProgressStep], Field(max_length=MAX_PROGRESS_STEPS), AfterValidator(_each_branch_once)]


class NamedFile(Schema):
    """A file the agent named, and whether the review's base holds it: where the change does not, it is read alone."""

    path: FilePath
    held_by_base: StrictBool

    @classmethod
    def from_domain(cls, named: models.NamedFile) -> Self:
        return cls(path=named.path, held_by_base=named.held_by_base)


class AgentWork(Schema):
    """What the agent is doing right now, whole: it replaces whatever was showing."""

    # Which message the work is for; None for work on the agent's own account
    message_id: str | None
    text: str
    files: list[NamedFile]
    steps: list[ProgressStep]
    # When it was reported, so a review reloaded later says how long it has gone on
    at: EpochMillis

    @classmethod
    def from_domain(cls, work: models.AgentWork) -> Self:
        return cls(
            message_id=work.message_id,
            text=work.text,
            files=[NamedFile.from_domain(named) for named in work.files],
            steps=[ProgressStep.from_domain(step) for step in work.steps],
            at=work.at,
        )


class ThreadQuestion(Schema):
    """Something the reader asked in one thread, with the whole thread around it."""

    # Which question in that thread: an answer has to say which it belongs to
    question_id: str
    # What is asked: the reader's last word in the thread, or the comment that opened it
    body: str
    images: list[Path]
    thread: Thread

    @classmethod
    def from_domain(cls, question: models.ThreadQuestion) -> Self:
        return cls(
            question_id=question.question_id,
            body=question.body,
            images=question.images,
            thread=Thread.from_domain(question.thread),
        )


class PanelMessage(Schema):
    """Something the reader typed in the agent panel, with the threads it points at."""

    message_id: str
    body: str
    threads: list[Thread]
    images: list[Path]

    @classmethod
    def from_domain(cls, message: models.PanelMessage) -> Self:
        return cls(
            message_id=message.message_id,
            body=message.body,
            threads=[Thread.from_domain(thread) for thread in message.threads],
            images=message.images,
        )


class PanelCancel(Schema):
    """The reader withdrawing a panel message before it was answered."""

    message_id: str

    @classmethod
    def from_domain(cls, cancel: models.PanelCancel) -> Self:
        return cls(message_id=cancel.message_id)


class PanelEntry(Schema):
    """One thing said in the panel, as an agent catching up reads it: its screenshots as files to open."""

    message_id: str | None
    author: TurnAuthor
    body: str
    at: EpochMillis
    images: list[Path]

    @classmethod
    def from_domain(cls, entry: models.PanelEntry) -> Self:
        return cls(message_id=entry.message_id, author=entry.author, body=entry.body, at=entry.at, images=entry.images)


class SaidInPanel(Schema):
    """Words said in the panel, as a page draws them: the reader's message, or the agent's words."""

    kind: Literal[models.PanelKind.SAID] = models.PanelKind.SAID
    # What every page knows it by: a message's own id, or the one the agent's words were pushed under
    said_id: str
    # The message it is, or the one the agent answers; None when the agent spoke first
    message_id: str | None
    author: TurnAuthor
    body: str
    at: EpochMillis
    # Screenshots pasted with a message, by the ids GET /api/images/{image_id} serves them under
    images: list[str]
    # The threads a message points at, by their ids
    threads: list[str]
    # Files the agent's words name, a chip each
    files: list[NamedFile]
    # When the reader took the message back before it was answered; null while it stands
    taken_back_at: EpochMillis | None
    # When an agent took the reader's message from its inbox; null while it waits there, and for the agent's words
    taken_at: EpochMillis | None

    @classmethod
    def from_domain(cls, said: models.SaidInPanel) -> Self:
        return cls(
            kind=said.kind,
            said_id=said.said_id,
            message_id=said.message_id,
            author=said.author,
            body=said.body,
            at=said.at,
            images=said.images,
            threads=said.threads,
            files=[NamedFile.from_domain(named) for named in said.files],
            taken_back_at=said.taken_back_at,
            taken_at=said.taken_at,
        )


class RoundInPanel(Schema):
    """A round the reader sent, as a page draws it: their turn, which the agent answers as it answers a message."""

    kind: Literal[models.PanelKind.ROUND] = models.PanelKind.ROUND
    said_id: str
    number: int
    summary: str
    at: EpochMillis
    # The threads that went with it, by their ids
    threads: list[str]
    # How many of the rules' findings went with it
    finding_count: int
    # When an agent took it from its inbox; null while it waits there
    taken_at: EpochMillis | None
    # How its time with the agent ended; null while the agent has it
    ended: models.RoundEnd | None

    @classmethod
    def from_domain(cls, sent: models.RoundInPanel) -> Self:
        return cls(
            kind=sent.kind,
            said_id=sent.said_id,
            number=sent.number,
            summary=sent.summary,
            at=sent.at,
            threads=sent.threads,
            finding_count=sent.finding_count,
            taken_at=sent.taken_at,
            ended=sent.ended,
        )


# Everything the panel holds, told apart by `kind`
type HeldInPanel = Annotated[SaidInPanel | RoundInPanel, Field(discriminator="kind")]


def held_from_domain(held: models.HeldInPanel) -> HeldInPanel:
    """The schema of what the panel holds, whichever kind it is."""
    match held:
        case models.SaidInPanel():
            return SaidInPanel.from_domain(held)
        case models.RoundInPanel():
            return RoundInPanel.from_domain(held)
        case _:
            assert_never(held)


class ConversationResponse(Schema):
    """Response for GET /api/conversation — what the panel holds, for a page opening to draw.

    Everything the review heard, oldest first: what was said before any page
    was open, and what a page in another browser saw. Read once, as the page
    opens; from then on each change to it is pushed under the same ids.
    """

    said: list[HeldInPanel]


class RoundSubmission(Schema):
    """One round of a review, on its way to whoever answers it."""

    number: int
    # What the panel holds the round under: `say --message` with it answers the round there
    message_id: str
    markdown: str
    comment_count: int

    @classmethod
    def from_domain(cls, submission: models.RoundSubmission) -> Self:
        return cls(
            number=submission.number,
            message_id=submission.message_id,
            markdown=submission.markdown,
            comment_count=submission.comment_count,
        )


class RoundTaken(Schema):
    """A round an agent took and left unanswered, as an agent catching up reads it: `say --message <id>` answers it."""

    number: int
    message_id: str
    summary: str

    @classmethod
    def from_domain(cls, sent: models.RoundInPanel) -> Self:
        return cls(number=sent.number, message_id=sent.said_id, summary=sent.summary)


class CatchUpResponse(Schema):
    """Response for GET /api/catch-up — the review as it stands.

    An index, not the contents: one line's worth per thread, and the panel
    in short. Whoever wants a thread in full reads that thread.
    """

    title: str
    round: int
    file_count: int
    answerer_attached: StrictBool
    agent: AgentStatus
    threads: list[ThreadSummary]
    panel: list[PanelEntry]
    # The rounds an agent took and has not answered, oldest first: `wait` hands them out no more
    rounds_taken: list[RoundTaken]
    # The checks the agent reported, each as it now stands against the working tree
    checks: list[Check]


class MessageRequest(SaysSomething):
    """Request body for POST /api/message — the reader typing in the panel.

    Words, screenshots or both, like anything else said: a screenshot can be
    the whole question.
    """

    message_id: SafeId
    body: str = Field(max_length=MAX_TEXT_LENGTH)
    threads: list[ThreadDraft] = Field(max_length=MAX_THREADS_IN_MESSAGE)


class ImageResponse(Schema):
    """Response for POST /api/images — what the image is kept under."""

    image_id: str


class SayRequest(Schema):
    """Request body for POST /api/say — the agent speaking in the panel.

    Usually an answer, and then it names what it answers. It may also be the
    agent speaking first — having finished something, or having found
    something worth saying — and then there is nothing to name.
    """

    message_id: SafeId | None = None
    body: SaidWords
    # Files worth opening at what was said. They travel as chips under the
    # turn, so the reader jumps rather than searches.
    files: NamedPaths = Field(default_factory=list)


class ProgressRequest(Schema):
    """Request body for POST /api/progress — what is being done right now.

    It replaces whatever was showing rather than adding to it: this is the
    state of the work, not a log of it. Sent empty, it says the work is over
    and the line goes away.
    """

    message_id: SafeId | None = None
    text: ProgressText = ""
    files: NamedPaths = Field(default_factory=list)
    # What the work has branched into: subagents, checks, files being
    # rewritten. Sent whole every time, because this is a state and not a log.
    steps: WorkBranches = Field(default_factory=list)


class ShowRequest(Schema):
    """Request body for POST /api/show — bring a file into view.

    The one thing here that moves the reader's screen, so it is only ever
    sent when they asked to be taken somewhere.
    """

    file: FilePath


class CancelRequest(Schema):
    """Request body for POST /api/cancel — the reader taking it back."""

    message_id: SafeId


class StatusRequest(Schema):
    """Request body for POST /api/status — what only the agent knows.

    Both are free text on purpose: how an agent measures its own context is
    its business, and this side only repeats it with a time beside it.
    """

    model: StatusText | None = None
    context: StatusText | None = None


class ReplyRequest(Schema):
    """Request body for POST /api/reply — the answer coming back."""

    thread_id: SafeId
    body: SaidWords
    # Which question is being answered. Omitted, the answer goes to the
    # oldest question in that thread still waiting for one.
    question_id: SafeId | None = None


class EventKind(StrEnum):
    """What POST /api/events can answer, as the `type` the agent's loop reads.

    QUESTION — a question asked in one thread.
    ROUND — a round of the review, sent.
    MESSAGE — something typed in the agent panel.
    CANCEL — a panel message taken back.
    STORY_REQUEST — the reader asks for a story of the change.
    STORY_CANCEL — the reader stopped the story they asked for.
    TIMEOUT — nothing was handed over in the time asked for.
    CLOSED — the review is over, and nothing handed over is left.
    """

    QUESTION = auto()
    ROUND = auto()
    MESSAGE = auto()
    CANCEL = auto()
    STORY_REQUEST = auto()
    STORY_CANCEL = auto()
    TIMEOUT = auto()
    CLOSED = auto()


class QuestionEvent(Schema):
    type: Literal[EventKind.QUESTION] = EventKind.QUESTION
    question: ThreadQuestion


class RoundEvent(Schema):
    type: Literal[EventKind.ROUND] = EventKind.ROUND
    round: RoundSubmission


class MessageEvent(Schema):
    type: Literal[EventKind.MESSAGE] = EventKind.MESSAGE
    message: PanelMessage


class CancelEvent(Schema):
    type: Literal[EventKind.CANCEL] = EventKind.CANCEL
    cancel: PanelCancel


class StaleStep(Schema):
    """A step of the story told whose code a round changed after it was told: its chapter, its file, its lines now."""

    chapter: str
    file: str
    # Written as the agent writes a step's lines: "104-131"; null where its code is not found in the change
    lines: LinesWritten | None

    @classmethod
    def from_domain(cls, step: models.StaleStep) -> Self:
        return cls(chapter=step.chapter, file=step.file, lines=step.lines)


class StoryWentStale(Schema):
    """What of the story the agent told a round moved the code on under."""

    # The round of the take that first found it so
    round: int
    steps: list[StaleStep]
    # How many lines the change added or removed that no step tells now
    left_out: int

    @classmethod
    def from_domain(cls, stale: models.StoryWentStale) -> Self:
        return cls(
            round=stale.round,
            steps=[StaleStep.from_domain(step) for step in stale.steps],
            left_out=stale.left_out,
        )


class StoryRequestEvent(Schema):
    type: Literal[EventKind.STORY_REQUEST] = EventKind.STORY_REQUEST
    # What went stale of the story told before, to tell it again; None for a first story
    stale: StoryWentStale | None

    @classmethod
    def from_domain(cls, requested: models.StoryRequested) -> Self:
        return cls(type=EventKind.STORY_REQUEST, stale=made_or_none(StoryWentStale.from_domain, requested.stale))


class StoryCancelEvent(Schema):
    type: Literal[EventKind.STORY_CANCEL] = EventKind.STORY_CANCEL


class TimeoutEvent(Schema):
    type: Literal[EventKind.TIMEOUT] = EventKind.TIMEOUT


class ClosedEvent(Schema):
    type: Literal[EventKind.CLOSED] = EventKind.CLOSED


# Response for POST /api/events, the long poll an answerer waits on: one kind
# of event, carrying only what that kind is
type EventResponse = Annotated[
    QuestionEvent
    | RoundEvent
    | MessageEvent
    | CancelEvent
    | StoryRequestEvent
    | StoryCancelEvent
    | TimeoutEvent
    | ClosedEvent,
    Field(discriminator="type"),
]
