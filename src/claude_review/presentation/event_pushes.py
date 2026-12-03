"""What a page reads for each thing that happens in the review: one push per page event.

The review says what happened in its own words, as a domain event; the page
reads it as a push of the API. This is the one place each event becomes
its push. The match is closed by `assert_never`, so an event added to the
review without a push here fails the type check.
"""

from typing import assert_never

from claude_review.domain.page_events import (
    AgentSaid,
    AnswererChanged,
    ChecksChanged,
    DiffRetaken,
    FileShown,
    FindingsChanged,
    PageEvent,
    ReviewEnded,
    RoundsChanged,
    StatusReported,
    StoryAskingChanged,
    StoryTold,
    ThreadAnswered,
    ThreadRaised,
    ThreadsHandedOver,
    TreeMoved,
    WorkReported,
)
from claude_review.presentation.schemas.agent import AgentStatus, AgentWork, NamedFile
from claude_review.presentation.schemas.base import made_or_none
from claude_review.presentation.schemas.checks import Check
from claude_review.presentation.schemas.content import RoundUnderWay, StoryAsking
from claude_review.presentation.schemas.findings import TakeFindings
from claude_review.presentation.schemas.pushes import (
    AnswererPush,
    ChangedPush,
    ChatPush,
    ChecksPush,
    DiffPush,
    EndedPush,
    FindingsPush,
    HandedPush,
    PointPush,
    ProgressPush,
    ReplyPush,
    RoundPush,
    ServerPush,
    ShowPush,
    StatusPush,
    StoryAskingPush,
    StoryPush,
)
from claude_review.presentation.schemas.threads import ThreadAsHanded, anchor_from_domain
from claude_review.presentation.version_labels import changes_since_round


def push_of(event: PageEvent) -> ServerPush:
    """The push a page reads for what happened."""
    match event:
        case ThreadAnswered():
            return ReplyPush(thread_id=event.thread_id, question_id=event.question_id, body=event.body)
        case ThreadsHandedOver():
            return HandedPush(
                handed={thread_id: ThreadAsHanded.from_domain(has) for thread_id, has in event.handed.items()}
            )
        case AnswererChanged():
            return AnswererPush(attached=event.attached)
        case AgentSaid():
            return ChatPush(
                said_id=event.said_id,
                message_id=event.message_id,
                body=event.body,
                files=[NamedFile.from_domain(named) for named in event.files],
            )
        case WorkReported():
            return ProgressPush(work=made_or_none(AgentWork.from_domain, event.work))
        case FileShown():
            return ShowPush(file=event.file)
        case StatusReported():
            return StatusPush(agent=AgentStatus.from_domain(event.agent))
        case ThreadRaised():
            return PointPush(
                thread_id=event.thread_id,
                anchor=anchor_from_domain(event.anchor),
                body=event.body,
                severity=event.severity,
            )
        case TreeMoved():
            return ChangedPush(moved_count=event.moved_count)
        case RoundsChanged():
            return RoundPush(number=event.writing, under_way=made_or_none(RoundUnderWay.from_domain, event.under_way))
        case DiffRetaken():
            return DiffPush(file_count=event.file_count, changes=made_or_none(changes_since_round, event.changes))
        case StoryTold():
            return StoryPush()
        case StoryAskingChanged():
            return StoryAskingPush(asking=made_or_none(StoryAsking.from_domain, event.asking))
        case ChecksChanged():
            return ChecksPush(checks=[Check.from_domain(check) for check in event.checks])
        case FindingsChanged():
            return FindingsPush(findings=TakeFindings.from_domain(event.findings))
        case ReviewEnded():
            return EndedPush(finished=event.finished)
        case _:
            assert_never(event)
