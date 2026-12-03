"""A review put together for this machine: its parts made, joined up, and given the app that serves it."""

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict

from claude_review.domain.interfaces import Clock, Detector
from claude_review.domain.kept_review import KeptReview
from claude_review.domain.models import GuideState, ReaderSettings
from claude_review.hosting.workspace import ReaderFiles, ReviewWorkspace
from claude_review.presentation.app import create_app
from claude_review.presentation.broadcast import PAGE_BACKLOG, BrowserBroadcast
from claude_review.repositories.image_store import DirectoryImageStore
from claude_review.repositories.json_record_store import JsonRecordStore
from claude_review.services.code_names.outlines import NamesParsing
from claude_review.services.findings.builtin.detector import BuiltinDetector
from claude_review.services.image_service import REVIEW_IMAGE_QUOTA, ImageService
from claude_review.services.reader_record_service import ReaderRecords, ReaderRecordService
from claude_review.services.review.content_sources import CodeRead, content_source
from claude_review.services.review.review import Review
from claude_review.services.review.review_record import ReviewRecord
from claude_review.services.review_opening import ReviewOpening


class HostedReview(BaseModel):
    """A review and the app that serves it."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    review: Review
    app: FastAPI


def host_review(
    opening: ReviewOpening,
    *,
    code: CodeRead,
    workspace: ReviewWorkspace,
    reader_files: ReaderFiles,
    clock: Clock,
) -> HostedReview:
    """Put a review together on what it opens on, reading code through what it is given (`CodeRead`).

    Whoever hosts it says how the repository is read — the command line
    through git, writing the trees the review is read against into the
    workspace rather than into the repository under review — and its images
    are kept in the workspace too. What was opened picks where the content
    comes from (`content_source`): the repository, for a change, and nothing
    but what was read, for files or a conversation. One broadcast is made
    with it and handed to both: to the review, as the channel it tells its
    pages through, and to the app, which serves those pages. So are the
    reader's settings: the app reads and changes them, and the review reads
    as it opens whether its story is written then, and keeps and reads what
    the reader chose each rule's findings do. What the review keeps of
    itself is kept in the workspace too. Whoever hosts it says how it parses
    the names outlining files, and where it keeps them; the review's
    detectors parse in the same processes.
    """
    broadcast = BrowserBroadcast(backlog=PAGE_BACKLOG, identity=opening.identity_digest)
    records = _reader_records(reader_files)
    review = Review(
        content_source(opening, code=code, detectors=_review_detectors(code.parsing), clock=clock),
        page=broadcast,
        clock=clock,
        images=ImageService(DirectoryImageStore(workspace.images), REVIEW_IMAGE_QUOTA),
        record=ReviewRecord(JsonRecordStore(workspace.record, KeptReview), settings=records.settings),
    )
    return HostedReview(review=review, app=create_app(review, broadcast, records))


def _review_detectors(parsing: NamesParsing) -> list[Detector]:
    """What reads each take of a review's change for findings: a detector added is one more here."""
    return [BuiltinDetector(parsing.executor)]


def _reader_records(reader_files: ReaderFiles) -> ReaderRecords:
    """What the review remembers about its reader, each record kept in its own file."""
    return ReaderRecords(
        settings=ReaderRecordService(JsonRecordStore(reader_files.settings, ReaderSettings), ReaderSettings),
        guide=ReaderRecordService(JsonRecordStore(reader_files.guide, GuideState), GuideState),
    )
