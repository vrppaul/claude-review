"""What has been said in the agent panel, both halves, kept so whoever arrives later can catch up.

The reader's page remembers the conversation it saw across a reload; a page
opened in another browser, or before anything was said, saw none of it, and
the agent may be a different process by then and remembers nothing. The
review saw both halves go past, so it is the one that can say what was
already discussed.
"""

import uuid
from collections.abc import Callable
from typing import assert_never

from claude_review.domain.exceptions import MessageAnsweredError, NotReadersMessageError
from claude_review.domain.interfaces import Clock
from claude_review.domain.models import (
    EpochMillis,
    HeldInPanel,
    NamedFile,
    RoundEnd,
    RoundInPanel,
    SaidInPanel,
    TurnAuthor,
)

# What the ids the review gives the agent's words, and a round sent, begin
# with. Unique rather than counted: a page's draft outlives the review it was
# kept from, and the next review of the same files must not name its words as
# the last one did.
AGENT_WORDS_PREFIX = "answer-"
ROUND_SENT_PREFIX = "round-"


class Conversation:
    """The panel's conversation, in the order it was said, each part dated and known by an id every page shares."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._held: list[HeldInPanel] = []

    @property
    def held(self) -> list[HeldInPanel]:
        """Everything the panel holds so far, oldest first; a copy, so nothing outside changes what was said."""
        return list(self._held)

    @property
    def rounds_taken(self) -> list[RoundInPanel]:
        """The rounds an agent took and has not answered or passed over, oldest first: `wait` hands them out no more."""
        return [sent for sent in self._open_rounds if sent.taken_at is not None]

    @property
    def _open_rounds(self) -> list[RoundInPanel]:
        """The rounds sent whose time with the agent has not ended, in its inbox or taken, oldest first."""
        return [held for held in self._held if isinstance(held, RoundInPanel) and held.ended is None]

    def reader_said(self, *, message_id: str, body: str, images: list[str], threads: list[str]) -> SaidInPanel:
        """Keep a message the reader sent, known by the id its page gave it."""
        said = SaidInPanel(
            said_id=message_id,
            message_id=message_id,
            author=TurnAuthor.READER,
            body=body,
            at=self._clock.now(),
            images=images,
            threads=threads,
            files=[],
            taken_back_at=None,
            taken_at=None,
        )
        self._held.append(said)
        return said

    def agent_said(self, *, message_id: str | None, body: str, files: list[NamedFile]) -> list[HeldInPanel]:
        """Keep what the agent said, under an id of the review's; say what changed: the words, a round they answer."""
        said = SaidInPanel(
            said_id=f"{AGENT_WORDS_PREFIX}{uuid.uuid4().hex}",
            message_id=message_id,
            author=TurnAuthor.AUTHOR,
            body=body,
            at=self._clock.now(),
            images=[],
            threads=[],
            files=files,
            taken_back_at=None,
            taken_at=None,
        )
        self._held.append(said)
        return [said, *self._end(lambda sent: sent.said_id == message_id, RoundEnd.ANSWERED)]

    def round_sent(self, *, number: int, summary: str, threads: list[str], finding_count: int) -> RoundInPanel:
        """Keep a round the reader sent as their turn, between what was said before and after it."""
        sent = RoundInPanel(
            said_id=f"{ROUND_SENT_PREFIX}{uuid.uuid4().hex}",
            number=number,
            summary=summary,
            at=self._clock.now(),
            threads=threads,
            finding_count=finding_count,
            taken_at=None,
            ended=None,
        )
        self._held.append(sent)
        return sent

    def taken(self, said_id: str) -> list[HeldInPanel]:
        """Mark the message or round an agent took from its inbox, and when; say what changed, as now held.

        An agent waits again only once it is done with what it was on, so a
        round taken passes over every earlier round it left unanswered.
        """
        now = self._clock.now()
        self._held = [held.taken(now) if held.said_id == said_id else held for held in self._held]
        taken = self._found(said_id)
        match taken:
            case None:
                return []
            case SaidInPanel():
                return [taken]
            case RoundInPanel():
                return [taken, *self._end(lambda sent: sent.number < taken.number, RoundEnd.PASSED_OVER)]
            case _:
                assert_never(taken)

    def taken_back(self, message_id: str) -> HeldInPanel | None:
        """Mark a message the reader took back, and when; say it as now held.

        A question taken back in a thread names none here, and marks nothing.

        Raises:
            NotReadersMessageError: if it names a round, or the agent's words: only a message is taken back.
            MessageAnsweredError: if the agent has answered it: a take-back crossing the answer on its way would
                strike out what was answered.
        """
        named = self._found(message_id)
        if named is not None and not _is_readers_message(named):
            msg = "only a message of the reader's is taken back"
            raise NotReadersMessageError(msg)
        if any(_answers(held, message_id) for held in self._held):
            msg = "the agent has answered it already"
            raise MessageAnsweredError(msg)
        now = self._clock.now()
        self._held = [_withdrawn(held, message_id, now) for held in self._held]
        return self._found(message_id)

    def _found(self, said_id: str) -> HeldInPanel | None:
        return next((held for held in self._held if held.said_id == said_id), None)

    def _end(self, ending: Callable[[RoundInPanel], bool], end: RoundEnd) -> list[HeldInPanel]:
        """End so every round still open that is ending; say the rounds ended, as now held."""
        ended: dict[str, HeldInPanel] = {sent.said_id: sent.ended_as(end) for sent in self._open_rounds if ending(sent)}
        self._held = [ended.get(held.said_id, held) for held in self._held]
        return list(ended.values())


def _is_readers_message(held: HeldInPanel) -> bool:
    """Whether what the panel holds is a message of the reader's, which may be taken back."""
    match held:
        case SaidInPanel():
            return held.author == TurnAuthor.READER
        case RoundInPanel():
            return False
        case _:
            assert_never(held)


def _answers(held: HeldInPanel, said_id: str) -> bool:
    """Whether what the panel holds is the agent's answer to what is known by this id."""
    match held:
        case SaidInPanel():
            return held.author == TurnAuthor.AUTHOR and held.message_id == said_id
        case RoundInPanel():
            return False
        case _:
            assert_never(held)


def _withdrawn(held: HeldInPanel, message_id: str, at: EpochMillis) -> HeldInPanel:
    """What the panel holds, the reader's message of this id marked as taken back; a round is never taken back."""
    match held:
        case SaidInPanel() if held.said_id == message_id:
            return held.withdrawn(at)
        case SaidInPanel() | RoundInPanel():
            return held
        case _:
            assert_never(held)
