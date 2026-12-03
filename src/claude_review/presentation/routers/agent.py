"""What the agent answering the review asks of it: what to answer next, what the review holds, where to say things."""

from http import HTTPStatus
from typing import Annotated, assert_never

from fastapi import APIRouter, Depends, Query, Request

from claude_review.domain import models
from claude_review.domain.exceptions import (
    AnchorLinesNotShownError,
    AnchorTooLongError,
    NoRepositoryError,
    StoryRefusedError,
    UnknownAnchorFileError,
    UnknownFileError,
    UnknownThreadError,
)
from claude_review.presentation.asgi import HTTP_DISCONNECT
from claude_review.presentation.dependencies import ReviewDep
from claude_review.presentation.errors import Takes, refusals
from claude_review.presentation.schemas.agent import (
    AgentStatus,
    CancelEvent,
    CatchUpResponse,
    ClosedEvent,
    EventResponse,
    MessageEvent,
    PanelCancel,
    PanelEntry,
    PanelMessage,
    ProgressRequest,
    QuestionEvent,
    ReplyRequest,
    RoundEvent,
    RoundSubmission,
    SayRequest,
    ShowRequest,
    StatusRequest,
    StoryCancelEvent,
    StoryRequestEvent,
    ThreadQuestion,
    TimeoutEvent,
)
from claude_review.presentation.schemas.base import DEFAULT_WAIT_SECONDS, MAX_WAIT_SECONDS, SafeId
from claude_review.presentation.schemas.checks import Check, CheckRequest
from claude_review.presentation.schemas.content import RetakeResponse
from claude_review.presentation.schemas.story import StoryRequest, StoryTakenResponse
from claude_review.presentation.schemas.threads import (
    PointRequest,
    PointResponse,
    Thread,
    ThreadSummary,
)
from claude_review.presentation.version_labels import retaken_answer
from claude_review.services.review.agent_inbox import Silence


async def note_the_agent(review: ReviewDep) -> None:
    """Whatever the agent asks says it is still there: every call renews its lease."""
    review.agent_called()


router = APIRouter(dependencies=[Depends(note_the_agent)])


@router.post("/events", responses=refusals(takes=Takes.PARAMETERS))
async def next_event(
    http_request: Request,
    review: ReviewDep,
    wait_seconds: Annotated[float, Query(gt=0, le=MAX_WAIT_SECONDS)] = DEFAULT_WAIT_SECONDS,
) -> EventResponse:
    """Wait for the next thing the reader hands over, and take it.

    A long poll rather than a socket: the caller is a command in a shell,
    and blocking until there is something to do is exactly its shape.
    Returning "timeout" lets the caller decide whether to keep waiting.
    A POST, since what it answers with is taken: a read must change nothing.
    """
    return _envelope(await review.next_event(within=wait_seconds, caller_left=_until_the_caller_leaves(http_request)))


async def _until_the_caller_leaves(http_request: Request) -> None:
    """Return once whoever asked has gone away.

    The request has no body, so after it the only thing left to hear is the
    caller hanging up: a `wait` killed, or timed out by whatever ran it.
    """
    while (await http_request.receive())["type"] != HTTP_DISCONNECT:
        continue


def _envelope(taken: models.AgentEvent | Silence) -> EventResponse:
    """Name what was taken, so the loop can tell the kinds apart."""
    match taken:
        case models.ThreadQuestion():
            return QuestionEvent(question=ThreadQuestion.from_domain(taken))
        case models.RoundSubmission():
            return RoundEvent(round=RoundSubmission.from_domain(taken))
        case models.PanelMessage():
            return MessageEvent(message=PanelMessage.from_domain(taken))
        case models.PanelCancel():
            return CancelEvent(cancel=PanelCancel.from_domain(taken))
        case models.StoryRequested():
            return StoryRequestEvent.from_domain(taken)
        case models.StoryCancelled():
            return StoryCancelEvent()
        case Silence.CLOSED:
            return ClosedEvent()
        # Nobody reads what a caller that left is answered
        case Silence.TIMED_OUT | Silence.CALLER_LEFT:
            return TimeoutEvent()
        case _:
            assert_never(taken)


@router.get("/catch-up")
async def catch_up(review: ReviewDep) -> CatchUpResponse:
    """Say what this review holds, for an agent that has just arrived.

    An agent restarted mid-review knows nothing: `events` hands over what
    happens next, never what already happened. Everything here has passed
    through this review, so it can say what was asked, what was answered and
    what is still open — as an index, because handing over the whole review
    unasked is how a catch-up costs more than the work. A thread is read in
    full from its own route.
    """
    caught_up = review.catch_up()
    standing = caught_up.standing
    return CatchUpResponse(
        title=standing.title,
        round=standing.round,
        file_count=caught_up.file_count,
        answerer_attached=standing.answerer_attached,
        agent=AgentStatus.from_domain(standing.agent),
        threads=[ThreadSummary.from_draft(held) for held in caught_up.threads],
        panel=[PanelEntry.from_domain(entry) for entry in caught_up.panel],
        checks=[Check.from_domain(check) for check in standing.checks],
    )


@router.post("/catch-up/threads/{thread_id}", responses=refusals(UnknownThreadError, takes=Takes.PARAMETERS))
async def read_thread(thread_id: SafeId, review: ReviewDep) -> Thread:
    """Hand over one thread the review holds, in full: every turn, its lines, its images.

    Read, so handed over: its images are the agent's to open, and not the
    reader's to take off. A POST for that: a read must change nothing.
    """
    return Thread.from_domain(review.read_thread(thread_id))


@router.post("/reply", status_code=HTTPStatus.NO_CONTENT, responses=refusals(UnknownThreadError, takes=Takes.JSON_BODY))
async def reply_to_thread(request: ReplyRequest, review: ReviewDep) -> None:
    """Push an answer into a thread of a review that is still open."""
    review.answer_thread(thread_id=request.thread_id, question_id=request.question_id, body=request.body)


@router.post("/say", status_code=HTTPStatus.NO_CONTENT, responses=refusals(takes=Takes.JSON_BODY))
async def say_in_panel(request: SayRequest, review: ReviewDep) -> None:
    """Push what the agent has to say into a review still open.

    An answer names the message it answers. A message that names nothing is
    the agent speaking first, which is worth as much: work finished while
    the reader was reading is news they would otherwise have to ask for.
    """
    review.agent_says(message_id=request.message_id, body=request.body, files=request.files)


@router.post("/progress", status_code=HTTPStatus.NO_CONTENT, responses=refusals(takes=Takes.JSON_BODY))
async def report_progress(request: ProgressRequest, review: ReviewDep) -> None:
    """Say what is being done, while it is being done.

    Waiting says only that something is happening. This says what: which
    files are being touched and what is being made of them. It replaces
    whatever was showing — the state of the work, not a log of it — and an
    empty one takes the line away.
    """
    review.report_work(
        message_id=request.message_id,
        text=request.text,
        files=request.files,
        steps=[step.to_domain() for step in request.steps],
    )


@router.post("/retake", responses=refusals(NoRepositoryError, takes=Takes.NOTHING))
async def retake_after_work(review: ReviewDep) -> RetakeResponse:
    """Take the diff again, done with the work of the round taken: the pages reload it, and the round is through.

    The agent is told which files changed since the round began, so one
    that has come back to a review it left reads only those again, and
    which of its checks the change left out of date, to run again.
    """
    return retaken_answer(await review.retake_after_work())


@router.post("/show", status_code=HTTPStatus.NO_CONTENT, responses=refusals(UnknownFileError, takes=Takes.JSON_BODY))
async def show_a_file(request: ShowRequest, review: ReviewDep) -> None:
    """Take the reader to a file, and mark it for a moment when they arrive.

    The only thing here that moves somebody else's screen, so it is only
    ever sent when they asked to be taken somewhere.
    """
    review.show(request.file)


@router.post(
    "/point",
    responses=refusals(
        UnknownAnchorFileError,
        AnchorLinesNotShownError,
        AnchorTooLongError,
        takes=Takes.JSON_BODY,
    ),
)
async def raise_a_thread(request: PointRequest, review: ReviewDep) -> PointResponse:
    """Put a thread on a line, from the side that wrote the change.

    "Here I did it differently from what you asked" belongs on the line it
    is about, not in a paragraph somewhere else. What arrives is an ordinary
    thread: the reader answers it and settles it. It is drawn as the
    author's, though, its words never the reader's to rewrite or delete, and
    it is never counted as the reader's own work. A file the change did not
    touch takes one too: the place the change forgot.
    """
    raised = await review.raise_thread(request.lines.to_domain(), body=request.body, severity=request.severity)
    return PointResponse(thread_id=raised)


@router.post("/status", status_code=HTTPStatus.NO_CONTENT, responses=refusals(takes=Takes.JSON_BODY))
async def report_status(request: StatusRequest, review: ReviewDep) -> None:
    """Take what the agent says about itself, and pass it on unchanged.

    Which model, and how much of its context is spent: neither can be
    measured from here, so both are quoted with the time they were said.
    """
    review.report_status(model=request.model, context=request.context)


@router.post("/check", status_code=HTTPStatus.NO_CONTENT, responses=refusals(NoRepositoryError, takes=Takes.JSON_BODY))
async def report_a_check(request: CheckRequest, review: ReviewDep) -> None:
    """Take a check the agent ran, stamped with the tree it ran on, in place of any reported under its name.

    The reader cannot see that the tests ran, nor on which code: this says
    both. A review of files or of a conversation has no tree to stamp it
    with, and refuses it.
    """
    await review.report_check(request.to_domain())


@router.put("/story", responses=refusals(StoryRefusedError, NoRepositoryError, takes=Takes.JSON_BODY))
async def tell_the_story(request: StoryRequest, review: ReviewDep) -> StoryTakenResponse:
    """Take the story the agent tells of the change, whole, in place of any it told before.

    A PUT: the story is sent in one piece and replaced in one piece, never
    patched, since sending it again is simpler than agreeing on a part. It is
    told or refused whole, and a refusal names everything wrong with it at
    once, each fault at its field of the document.
    """
    held = await review.tell_story(request.to_domain())
    return StoryTakenResponse.summing_up(held.story, round_number=held.round)
