"""What the review's own page asks of it: its content, the threads asked about, the panel, the rounds."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse

from claude_review.domain.code_names import FIRST_COLUMN, CodePlace
from claude_review.domain.exceptions import (
    AnchorLinesNotShownError,
    BlobTooLargeError,
    FileNotInBaseError,
    FileNotInReviewError,
    FileUnreadableError,
    FindingSentError,
    HandedWordsChangedError,
    ImageAlreadySentError,
    ImageRefusedError,
    ImagesNotKeptError,
    ImageTooLargeError,
    LineRangeError,
    MessageAnsweredError,
    NoRepositoryError,
    NotReadersMessageError,
    NoWordHereError,
    QuestionNotInThreadError,
    ReviewEndedError,
    TakeNotWrittenError,
    UnknownBlobError,
    UnknownFindingError,
    UnknownImageError,
    UnknownRuleError,
    UnknownVersionError,
)
from claude_review.domain.models import BLOB_ID, FIRST_LINE, MAX_ID_LENGTH, MAX_PATH_LENGTH, LineSide, LineSpan
from claude_review.presentation.dependencies import BroadcastDep, ReleaseDep, ReviewDep
from claude_review.presentation.errors import Takes, refusals
from claude_review.presentation.schemas.agent import (
    AgentStatus,
    AgentWork,
    CancelRequest,
    ConversationResponse,
    ImageResponse,
    MessageRequest,
    held_from_domain,
)
from claude_review.presentation.schemas.base import SafeId, made_or_none
from claude_review.presentation.schemas.checks import Check
from claude_review.presentation.schemas.code_names import NameResponse, NamesFoundResponse, NamesTouchedResponse
from claude_review.presentation.schemas.content import (
    SEND_LIMITS,
    BlobLinesResponse,
    DiffFile,
    DiffResponse,
    FileOfTakeResponse,
    FileWindowResponse,
    OwnRename,
    RetakeResponse,
    ReviewResponse,
    StoryAsking,
    VersionsResponse,
    where_from_domain,
)
from claude_review.presentation.schemas.findings import (
    FindingGoesRequest,
    FindingNotUsefulRequest,
    RuleChoiceRequest,
    RulesStanding,
    TakeFindings,
)
from claude_review.presentation.schemas.line_history import BlameResponse, LineHistoryResponse
from claude_review.presentation.schemas.story import StoryHeld, StoryResponse
from claude_review.presentation.schemas.threads import (
    AskRequest,
    FollowRequest,
    FollowResponse,
    SubmitRequest,
    SubmitResponse,
    ThreadAsHanded,
    ThreadDraft,
    ThreadsResponse,
    anchor_from_domain,
)
from claude_review.presentation.version_labels import (
    changes_since_round,
    key_of,
    review_version,
    shown_base,
)
from claude_review.services.image_service import IMAGE_FORMATS, MAX_IMAGE_BYTES

router = APIRouter()


@router.get("/review")
async def get_the_review(review: ReviewDep, release: ReleaseDep, broadcast: BroadcastDep) -> ReviewResponse:
    """Say what the review is and where it stands: what a page opening, or coming back, must learn."""
    standing = review.standing()
    work = review.work_under_way()
    told = broadcast.position()
    return ReviewResponse(
        title=standing.title,
        where=where_from_domain(standing.where),
        identity=standing.identity,
        round=standing.round,
        answerer_attached=standing.answerer_attached,
        agent=AgentStatus.from_domain(standing.agent),
        work=made_or_none(AgentWork.from_domain, work),
        takes_a_story=standing.takes_a_story,
        story_asking=made_or_none(StoryAsking.from_domain, standing.story_asking),
        checks=[Check.from_domain(check) for check in standing.checks],
        limits=SEND_LIMITS,
        release=release,
        instance=told.instance,
        sequence=told.sequence,
    )


@router.get("/threads")
async def held_threads(review: ReviewDep) -> ThreadsResponse:
    """Say what threads the review holds, for a page that opens with no draft of them.

    Another browser, a private window, cleared site data: the page has none
    of the reader's threads, nor the agent's. It takes these as its own
    rather than saying it holds none — which would leave an agent arriving
    later with nothing to read — and what the agent has of each, which it
    offers no more to rewrite. Read-only: no page is told what another
    holds once it is open.
    """
    return ThreadsResponse(
        threads=[ThreadDraft.from_domain(held) for held in review.threads_held()],
        handed={thread_id: ThreadAsHanded.from_domain(has) for thread_id, has in review.threads_handed().items()},
    )


@router.get("/conversation")
async def held_conversation(review: ReviewDep) -> ConversationResponse:
    """Say what was said in the panel, for a page to draw as it opens.

    What the agent said before any page was open is pushed to nobody, and a
    page in another browser, or a private window, has no draft of what this
    one saw. Every part comes under the id a page that heard it holds it by,
    so a page with a draft draws each part once. Read-only, like the threads.
    """
    return ConversationResponse(said=[held_from_domain(held) for held in review.conversation_held()])


@router.get("/story")
async def held_story(review: ReviewDep) -> StoryResponse:
    """Say what story the review holds: the last the agent told of its change, each step with what it shows.

    None while nobody has told one, which is no refusal: a review is read
    without a story as it always was. How the reader's asking for one
    stands is read with the review's facts, which say how far the telling
    had got.
    """
    held = review.story_held()
    return StoryResponse(held=made_or_none(StoryHeld.from_domain, held))


@router.post(
    "/story/request", status_code=HTTPStatus.NO_CONTENT, responses=refusals(NoRepositoryError, takes=Takes.NOTHING)
)
async def ask_for_a_story(review: ReviewDep) -> None:
    """Take the reader's asking for a story of the change, for an agent to pick up.

    Asked once however often it is sent: two pages open on the review, or
    two presses, hand the agent one request. The reader does not wait here:
    every page is told how the asking stands, and then that a story was told.
    """
    await review.ask_for_story()


@router.post("/story/cancel", status_code=HTTPStatus.NO_CONTENT)
async def stop_the_story(review: ReviewDep) -> None:
    """Stop the story the reader asked for, taken by an agent or not.

    Nothing is refused: with no story awaited there is nothing to stop,
    and that is what the reader wanted. A story an agent sends all the
    same is still taken.
    """
    await review.stop_story()


@router.get(
    "/diff",
    responses=refusals(UnknownVersionError, NoRepositoryError, TakeNotWrittenError, takes=Takes.PARAMETERS),
)
async def get_diff(
    review: ReviewDep,
    *,
    ignore_whitespace: bool = False,
    base: Annotated[str | None, Query(max_length=MAX_ID_LENGTH)] = None,
) -> DiffResponse:
    """Serve the review's content against the base the page asks for, the review's own when it names none.

    The page is told the key of the base in force, so it asks for it again
    without building a key itself, and whether it is narrower than the
    review's own, which it goes back to by naming none. And, whatever the
    base, which files the review's own diff holds and which take of the
    review it read: a story is of the code on screen only while it says the
    same take.
    """
    view = await review.view(made_or_none(key_of, base), ignore_whitespace=ignore_whitespace)
    opened_against = review.standing().opened_against
    return DiffResponse(
        files=[DiffFile.from_domain(file) for file in view.files],
        own_paths=sorted(view.own_paths),
        own_renames=[
            OwnRename(former_path=former_path, path=path) for former_path, path in sorted(view.own_renames.items())
        ],
        base=made_or_none(lambda shown: shown_base(shown, opened_against), view.shown),
        moved=view.moved,
        take=view.take,
    )


@router.get("/versions")
async def offered_versions(review: ReviewDep) -> VersionsResponse:
    """Say what the take on screen can be compared against: nothing at all, for files or a conversation."""
    opened_against = review.standing().opened_against
    return VersionsResponse(versions=[review_version(offered, opened_against) for offered in await review.offer()])


@router.get(
    "/file-window",
    responses=refusals(
        NoRepositoryError,
        TakeNotWrittenError,
        LineRangeError,
        FileNotInReviewError,
        FileUnreadableError,
        takes=Takes.PARAMETERS,
    ),
)
async def get_file_window(
    # Any path the diff draws, a name holding a control character too: one
    # that cannot be commented on can still be read wider
    path: Annotated[str, Query(min_length=1, max_length=MAX_PATH_LENGTH)],
    start: Annotated[int, Query(ge=FIRST_LINE)],
    end: Annotated[int, Query(ge=FIRST_LINE)],
    review: ReviewDep,
) -> FileWindowResponse:
    """Serve lines a hunk left out, so the reader can widen its context."""
    window = await review.file_window(path, start, end)
    return FileWindowResponse.from_domain(window)


@router.get(
    "/blob-lines",
    responses=refusals(
        NoRepositoryError, UnknownBlobError, BlobTooLargeError, FileUnreadableError, takes=Takes.PARAMETERS
    ),
)
async def get_blob_lines(blob: Annotated[str, Query(pattern=BLOB_ID)], review: ReviewDep) -> BlobLinesResponse:
    """Serve any file's content the repository keeps whole, by its full id.

    The page asks for each side of a diff's file by the id the diff names it by, and highlights its hunks from the
    file's first line: whatever base or take the diff was read against, an id names the same lines.
    """
    return BlobLinesResponse(lines=await review.blob_lines(blob))


@router.get(
    "/name",
    responses=refusals(
        NoRepositoryError, TakeNotWrittenError, FileNotInReviewError, NoWordHereError, takes=Takes.PARAMETERS
    ),
)
async def get_name(
    # The file as the review names it: on the old side, the review finds where it stood before the change
    path: Annotated[str, Query(min_length=1, max_length=MAX_PATH_LENGTH)],
    side: LineSide,
    line: Annotated[int, Query(ge=FIRST_LINE)],
    # Counted in characters, the line's first being 0
    column: Annotated[int, Query(ge=FIRST_COLUMN)],
    review: ReviewDep,
) -> NameResponse:
    """Say what word stands at a place in the code, and every place it stands as a name in the take on screen.

    The review decides what a name is, by the language's grammar. The word
    is looked for wherever the reader points, a comment or a string too;
    no place means nothing in the code is called so.
    """
    found = await review.name_at(CodePlace(path=path, side=side, line=line, column=column))
    return NameResponse.from_domain(found)


@router.get(
    "/names-touched",
    responses=refusals(UnknownVersionError, NoRepositoryError, TakeNotWrittenError, takes=Takes.PARAMETERS),
)
async def get_names_touched(
    review: ReviewDep,
    *,
    ignore_whitespace: bool = False,
    base: Annotated[str | None, Query(max_length=MAX_ID_LENGTH)] = None,
) -> NamesTouchedResponse:
    """Say, of each file of the diff `GET /api/diff` serves asked alike, the names the change touched at its top.

    Apart from the diff, which never waits on parsing every file it holds.
    """
    touched = await review.names_touched(made_or_none(key_of, base), ignore_whitespace=ignore_whitespace)
    return NamesTouchedResponse.from_domain(touched)


@router.get(
    "/names-found",
    responses=refusals(UnknownVersionError, NoRepositoryError, TakeNotWrittenError, takes=Takes.PARAMETERS),
)
async def get_names_found(
    # What the reader typed into the tree's filter, which finds a file by its path too
    text: Annotated[str, Query(min_length=1, max_length=MAX_PATH_LENGTH)],
    review: ReviewDep,
    *,
    ignore_whitespace: bool = False,
    base: Annotated[str | None, Query(max_length=MAX_ID_LENGTH)] = None,
) -> NamesFoundResponse:
    """Say which names outlining files of the take on screen hold a text, whatever its case, outside the change.

    The names `GET /api/names-touched` says, asked alike, are left out: the tree lists them.
    """
    found = await review.names_found(text, made_or_none(key_of, base), ignore_whitespace=ignore_whitespace)
    return NamesFoundResponse.from_domain(found)


@router.post(
    "/names-found/ready",
    status_code=HTTPStatus.NO_CONTENT,
    responses=refusals(NoRepositoryError, TakeNotWrittenError, takes=Takes.NOTHING),
)
async def make_names_ready(review: ReviewDep) -> None:
    """Begin outlining every file of the take on screen, as the reader comes to the tree's filter.

    Answered once the work is begun, not done: a search asked meanwhile is outlined first.
    """
    await review.make_names_ready()


@router.get(
    "/file-of-take",
    responses=refusals(NoRepositoryError, TakeNotWrittenError, FileNotInReviewError, takes=Takes.PARAMETERS),
)
async def get_file_of_take(
    path: Annotated[str, Query(min_length=1, max_length=MAX_PATH_LENGTH)], review: ReviewDep
) -> FileOfTakeResponse:
    """Serve a file of the take on screen as its tree holds it, for the reader to open one the change left.

    Whole where the review reads its lines; one that is not text, or too large, says so and shows none.
    """
    return FileOfTakeResponse.from_domain(await review.file_of_take(path))


@router.get("/blame", responses=refusals(NoRepositoryError, FileNotInBaseError, takes=Takes.PARAMETERS))
async def get_blame(
    # The file as the diff names it: the review finds where it stood in its base
    path: Annotated[str, Query(min_length=1, max_length=MAX_PATH_LENGTH)],
    review: ReviewDep,
) -> BlameResponse:
    """Say who changed each line of a file of the change last, as the review's base holds it.

    Those are the lines a removed line and a kept one stand on, numbered as
    the diff numbers its old side.
    """
    return BlameResponse.from_domain(await review.blame(path))


@router.get(
    "/line-history",
    responses=refusals(
        NoRepositoryError, FileNotInBaseError, LineRangeError, FileUnreadableError, takes=Takes.PARAMETERS
    ),
)
async def get_line_history(
    # The file as the diff names it: the review finds where it stood in its base
    path: Annotated[str, Query(min_length=1, max_length=MAX_PATH_LENGTH)],
    # Numbered as the review's base holds the file, the diff's old side
    first: Annotated[int, Query(ge=FIRST_LINE)],
    last: Annotated[int, Query(ge=FIRST_LINE)],
    review: ReviewDep,
) -> LineHistoryResponse:
    """Say how some lines of a file of the change came to be, as the review's base holds them: each commit that
    changed them, newest first, and what it did to them."""
    return LineHistoryResponse.from_domain(await review.line_history(path, LineSpan(first=first, last=last)))


@router.get("/findings")
async def get_findings(review: ReviewDep) -> TakeFindings:
    """Say what the review's detectors found on the lines the latest take added, and how far their reading got.

    Read in the background after each take: while it is, the answer says so
    and holds nothing, and a push says when it is read. A review of files or
    of a conversation finds nothing.
    """
    return TakeFindings.from_domain(await review.findings_shown())


@router.get("/rules")
async def get_rules(review: ReviewDep) -> RulesStanding:
    """Say every rule the review's detectors run, and what each one's findings do for this reader."""
    return RulesStanding.from_domain(await review.rules())


@router.put("/rules", responses=refusals(UnknownRuleError, takes=Takes.JSON_BODY))
async def choose_rule(request: RuleChoiceRequest, review: ReviewDep) -> RulesStanding:
    """Keep what the reader chose a rule's findings do, in this review and every later one, and push the findings
    shown as it now says."""
    return RulesStanding.from_domain(await review.choose_rule(request.rule, request.choice))


@router.put(
    "/findings/{fingerprint}/goes",
    status_code=HTTPStatus.NO_CONTENT,
    responses=refusals(UnknownFindingError, FindingSentError, takes=Takes.JSON_BODY),
)
async def choose_finding(fingerprint: SafeId, request: FindingGoesRequest, review: ReviewDep) -> None:
    """Keep whether the reader chose to send a finding of the take on screen with their next round, whatever its rule
    says, and push the findings as they now stand. A finding a round sent is chosen for no more."""
    await review.choose_finding(fingerprint, request.to_domain())


@router.put(
    "/findings/{fingerprint}/not-useful",
    status_code=HTTPStatus.NO_CONTENT,
    responses=refusals(UnknownFindingError, takes=Takes.JSON_BODY),
)
async def call_finding_not_useful(fingerprint: SafeId, request: FindingNotUsefulRequest, review: ReviewDep) -> None:
    """Keep that the reader called a finding of the take on screen not useful in this review, or took that back, and
    push the findings as they now stand: one not useful goes with no round."""
    await review.call_finding_not_useful(fingerprint, not_useful=request.not_useful)


@router.post("/anchors/follow", responses=refusals(takes=Takes.JSON_BODY))
async def follow_anchors(request: FollowRequest, review: ReviewDep) -> FollowResponse:
    """Say where each anchor is in the review's content as it now stands.

    The page holds the threads and the review holds the content, so after a
    round the threads come here to be moved: one whose lines survived
    follows them; one whose lines are not found in its file, or whose file
    the review does not hold, stays where it was, says which, and keeps its
    quote. New lines are followed in their file as the take holds it whole,
    and stand as they stood where the take could not be read.
    """
    followed = await review.follow([anchor.to_domain() for anchor in request.anchors])
    return FollowResponse(anchors=[anchor_from_domain(anchor) for anchor in followed])


@router.post(
    "/ask",
    status_code=HTTPStatus.NO_CONTENT,
    responses=refusals(
        QuestionNotInThreadError, AnchorLinesNotShownError, HandedWordsChangedError, takes=Takes.JSON_BODY
    ),
)
async def ask_about_thread(request: AskRequest, review: ReviewDep) -> None:
    """Take a question asked in one thread, for whoever is answering to pick up.

    The reader does not wait here: the answer arrives later, pushed down the
    session socket, so writing the review is never blocked on a reply.
    """
    review.ask(request.question_id, request.thread.to_domain())


@router.post(
    "/message",
    status_code=HTTPStatus.NO_CONTENT,
    responses=refusals(ImagesNotKeptError, AnchorLinesNotShownError, HandedWordsChangedError, takes=Takes.JSON_BODY),
)
async def take_panel_message(request: MessageRequest, review: ReviewDep) -> None:
    """Take what the reader typed in the panel, for the agent to pick up.

    Everything typed there goes now — the panel has no "add to review",
    because a message about the plan or the tests belongs to no thread and
    has nothing to wait for.
    """
    review.take_message(
        message_id=request.message_id,
        body=request.body,
        threads=[thread.to_domain() for thread in request.threads],
        image_ids=request.images,
    )


@router.post(
    "/cancel",
    status_code=HTTPStatus.NO_CONTENT,
    responses=refusals(NotReadersMessageError, MessageAnsweredError, takes=Takes.JSON_BODY),
)
async def cancel_panel_message(request: CancelRequest, review: ReviewDep) -> None:
    """Take back a message the agent has not answered yet; one it has answered is refused.

    A request rather than a kill: it joins the queue behind whatever else is
    waiting, and the agent decides what to do about it.
    """
    review.take_back(request.message_id)


# An image as the API describes one: the image itself, as bytes, in any
# format the review keeps
IMAGE_CONTENT = {known.media_type: {"schema": {"type": "string", "format": "binary"}} for known in IMAGE_FORMATS}
# What POST /images is sent, and what GET /images/{image_id} answers with
IMAGE_BODY = {"requestBody": {"required": True, "content": IMAGE_CONTENT}}
IMAGE_REPLY = {HTTPStatus.OK: {"description": "The image, as it was pasted", "content": IMAGE_CONTENT}}


@router.post(
    "/images", responses=refusals(ImageRefusedError, ImageTooLargeError, takes=Takes.RAW_BODY), openapi_extra=IMAGE_BODY
)
async def keep_an_image(http_request: Request, review: ReviewDep) -> ImageResponse:
    """Keep an image the reader is about to send, and say what it is called.

    Taken on its own, before the message: the reader sees it attached while
    still writing, and the message then carries an id rather than the bytes.
    The body is the image itself rather than a form, so there is nothing to
    parse.
    """
    stored = await review.keep_image(await _read_capped(http_request, limit=MAX_IMAGE_BYTES))
    return ImageResponse(image_id=stored.image_id)


async def _read_capped(http_request: Request, *, limit: int) -> bytes:
    """Read a body, stopping as soon as it runs past the limit.

    Past it is enough to know it is too big, and the rest is never held.
    A browser gone mid-upload ends the read with `ClientDisconnect`, which
    the app drops as a request cut off.
    """
    received = bytearray()
    async for chunk in http_request.stream():
        received.extend(chunk)
        if len(received) > limit:
            break
    return bytes(received)


@router.get(
    "/images/{image_id}",
    response_class=FileResponse,
    responses={**IMAGE_REPLY, **refusals(UnknownImageError, takes=Takes.PARAMETERS)},
)
async def serve_an_image(image_id: SafeId, review: ReviewDep) -> FileResponse:
    """Hand back an image this review keeps, to be drawn in the panel."""
    stored = review.kept_image(image_id)
    return FileResponse(stored.path, media_type=stored.media_type)


@router.delete(
    "/images/{image_id}",
    status_code=HTTPStatus.NO_CONTENT,
    responses=refusals(UnknownImageError, ImageAlreadySentError, takes=Takes.PARAMETERS),
)
async def discard_an_image(image_id: SafeId, review: ReviewDep) -> None:
    """Drop an image the reader took off the message before sending it.

    One that went out with a message stays: the agent may still be about to
    open it, and nothing on this side knows when it has.
    """
    await review.discard_image(image_id)


@router.post(
    "/submit",
    responses=refusals(ReviewEndedError, AnchorLinesNotShownError, HandedWordsChangedError, takes=Takes.JSON_BODY),
)
async def submit_review(request: SubmitRequest, review: ReviewDep) -> SubmitResponse:
    """Send what has been written, and either end the review or carry on.

    Ending is the plain case: one send, and the agent reads the result on
    stdout. A round keeps the review open instead — the threads stay on
    screen, so an answer has somewhere to come back to.
    """
    sent = await review.submit(
        threads=[thread.to_domain() for thread in request.threads], body=request.body, ends=request.end
    )
    return SubmitResponse(
        markdown=sent.markdown, comment_count=sent.comment_count, round=sent.number, ended=request.end
    )


@router.post("/retake", responses=refusals(NoRepositoryError, takes=Takes.NOTHING))
async def retake_diff(review: ReviewDep) -> RetakeResponse:
    """Take the diff again, after the work a round asked for: the agent asks, and so does the page.

    The pages on screen are told to reload it rather than being handed the
    files: a page has its own view of the diff — which files are folded,
    whether whitespace counts — and asking it to fetch keeps that one path.
    They are also told which files moved: a file the reader had ticked off
    keeps its tick through a retake, so without this they walk past code the
    agent rewrote under them. The agent is told which of its checks the
    change left out of date, to run again.
    """
    taken = await review.retake()
    retaken = taken.retaken
    return RetakeResponse(
        file_count=retaken.file_count,
        round=retaken.round,
        changes=made_or_none(changes_since_round, retaken.changes),
        checks_out_of_date=taken.checks_out_of_date,
    )


@router.post("/end", status_code=HTTPStatus.NO_CONTENT)
async def end_review(review: ReviewDep) -> None:
    """End a review that has been kept open for rounds."""
    review.end()
