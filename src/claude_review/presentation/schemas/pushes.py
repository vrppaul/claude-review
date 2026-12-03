"""What the review pushes down the session socket to every page open on it, told apart by `type`."""

from enum import StrEnum, auto
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, StrictBool

from claude_review.domain.models import CommentSeverity, FilePath
from claude_review.presentation.schemas.agent import AgentStatus, AgentWork, NamedFile
from claude_review.presentation.schemas.base import Schema
from claude_review.presentation.schemas.checks import Check
from claude_review.presentation.schemas.content import ChangesSince, RoundUnderWay, StoryAsking
from claude_review.presentation.schemas.findings import TakeFindings
from claude_review.presentation.schemas.threads import Anchor, ThreadAsHanded


class PushKind(StrEnum):
    """What the server pushes down the session socket, as the `type` the browser reads.

    REPLY — an answer in a thread.
    HANDED — what the agent now has of a thread, which stays as it has it.
    ANSWERER — whether anything is waiting to answer.
    CHAT — the agent speaking in the panel.
    PROGRESS — what the agent is doing right now.
    SHOW — bring a file into view.
    STATUS — what the agent said about itself.
    POINT — a thread the agent raised on a line.
    CHANGED — the working tree moved away from the diff on screen.
    ROUND — the round being written, and the one under way.
    DIFF — the diff was taken again.
    STORY — a story was told of the change.
    STORY_ASKING — how the reader's asking for a story now stands.
    CHECKS — the checks the agent ran, as they now stand.
    FINDINGS — the findings on the lines the take on screen added, as they now stand.
    ENDED — the review is over.
    """

    REPLY = auto()
    HANDED = auto()
    ANSWERER = auto()
    CHAT = auto()
    PROGRESS = auto()
    SHOW = auto()
    STATUS = auto()
    POINT = auto()
    CHANGED = auto()
    ROUND = auto()
    DIFF = auto()
    STORY = auto()
    STORY_ASKING = auto()
    CHECKS = auto()
    FINDINGS = auto()
    ENDED = auto()


class Push(Schema):
    """What every push is: said once, as it stands, and never changed."""

    model_config = ConfigDict(frozen=True)


class ReplyPush(Push):
    """An answer to one thread, and which question in it, when the answer says."""

    type: Literal[PushKind.REPLY] = PushKind.REPLY
    thread_id: str
    question_id: str | None
    body: str


class HandedPush(Push):
    """Threads were handed to the agent, or raised by it: what it now has of each, by thread, words and all."""

    type: Literal[PushKind.HANDED] = PushKind.HANDED
    handed: dict[str, ThreadAsHanded]


class AnswererPush(Push):
    type: Literal[PushKind.ANSWERER] = PushKind.ANSWERER
    attached: StrictBool


class ChatPush(Push):
    """The agent speaking in the panel: an answer to a message, or nothing answered at all."""

    type: Literal[PushKind.CHAT] = PushKind.CHAT
    # What the review holds the words under, as GET /api/conversation says them:
    # a page that read them there as it opened takes them in once
    said_id: str
    message_id: str | None
    body: str
    files: list[NamedFile]


class ProgressPush(Push):
    """What the agent is doing now, or None: the work is over and its line goes away."""

    type: Literal[PushKind.PROGRESS] = PushKind.PROGRESS
    work: AgentWork | None


class ShowPush(Push):
    type: Literal[PushKind.SHOW] = PushKind.SHOW
    file: FilePath


class StatusPush(Push):
    type: Literal[PushKind.STATUS] = PushKind.STATUS
    agent: AgentStatus


class PointPush(Push):
    """A thread the agent raised, quoted from the diff it was checked against."""

    type: Literal[PushKind.POINT] = PushKind.POINT
    thread_id: str
    anchor: Anchor
    body: str
    severity: CommentSeverity


class ChangedPush(Push):
    """How many files have moved since the diff on screen was taken. Said, never acted on."""

    type: Literal[PushKind.CHANGED] = PushKind.CHANGED
    moved_count: int


class RoundPush(Push):
    """How the rounds now stand, whole: one was sent and the next begun, or an agent took it or worked it through."""

    type: Literal[PushKind.ROUND] = PushKind.ROUND
    # The round being written
    number: int
    # The round sent last, until the agent has worked it through
    under_way: RoundUnderWay | None


class DiffPush(Push):
    """The diff was taken again: fetch it. How many files the review now holds, and which changed since the round began.

    The count is the review's own: a page reading a narrower base cannot
    count the review from what it has on screen.
    """

    type: Literal[PushKind.DIFF] = PushKind.DIFF
    file_count: int
    changes: ChangesSince | None


class StoryPush(Push):
    """A story was told of the change, in place of any before it: the page fetches it.

    That there is one, and no more. The story carries the code its steps
    show, as much as the change it tells: like a diff taken again, it is
    fetched, not pushed.
    """

    type: Literal[PushKind.STORY] = PushKind.STORY


class StoryAskingPush(Push):
    """How the reader's asking for a story now stands, whole: asked, taken, stopped, or ended by a story told.

    Pushed whole, where a story is only announced and then fetched: it is
    three values, not the code of a change.
    """

    type: Literal[PushKind.STORY_ASKING] = PushKind.STORY_ASKING
    # None once a story told ended it
    asking: StoryAsking | None


class ChecksPush(Push):
    """The checks the agent ran, every one as it now stands: one was reported, or the code moved on under one.

    Pushed whole, as the review's facts carry them: a page takes the list in place of its own.
    """

    type: Literal[PushKind.CHECKS] = PushKind.CHECKS
    checks: list[Check]


class FindingsPush(Push):
    """The findings of the take on screen, whole, as GET /api/findings says them: being read, read, or unreadable.

    After a retake it follows the diff's push, of the new take; the page draws findings only on the take they are of.
    """

    type: Literal[PushKind.FINDINGS] = PushKind.FINDINGS
    findings: TakeFindings


class EndedPush(Push):
    """The review is over, and this is the last thing told: the page lets go of it rather than reach for it again.

    `finished`: the reader sent it for good, or ended it once everything had
    gone, and the page's draft of it is done with. Otherwise it stopped under
    them — Ctrl+C, its server stopping, a fault — and the draft is kept for
    when the review is opened again.
    """

    type: Literal[PushKind.ENDED] = PushKind.ENDED
    finished: StrictBool


# What the server pushes down the session socket, told apart by `type`
type ServerPush = Annotated[
    ReplyPush
    | HandedPush
    | AnswererPush
    | ChatPush
    | ProgressPush
    | ShowPush
    | StatusPush
    | PointPush
    | ChangedPush
    | RoundPush
    | DiffPush
    | StoryPush
    | StoryAskingPush
    | ChecksPush
    | FindingsPush
    | EndedPush,
    Field(discriminator="type"),
]
