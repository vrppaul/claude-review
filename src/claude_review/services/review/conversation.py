"""What has been said in the agent panel, both halves, kept so whoever arrives later can catch up.

The reader's page remembers the conversation it saw across a reload; a page
opened in another browser, or before anything was said, saw none of it, and
the agent may be a different process by then and remembers nothing. The
review saw both halves go past, so it is the one that can say what was
already discussed.
"""

import uuid
from typing import assert_never

from claude_review.domain.exceptions import MessageAnsweredError
from claude_review.domain.interfaces import Clock
from claude_review.domain.models import (
    EpochMillis,
    HeldInPanel,
    NamedFile,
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

    def agent_said(self, *, message_id: str | None, body: str, files: list[NamedFile]) -> SaidInPanel:
        """Keep what the agent said, under an id of the review's, as every page is to know it."""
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
        return said

    def round_sent(self, *, number: int, summary: str, threads: list[str]) -> RoundInPanel:
        """Keep a round the reader sent as their turn, between what was said before and after it."""
        sent = RoundInPanel(
            said_id=f"{ROUND_SENT_PREFIX}{uuid.uuid4().hex}",
            number=number,
            summary=summary,
            at=self._clock.now(),
            threads=threads,
            taken_at=None,
        )
        self._held.append(sent)
        return sent

    def taken(self, said_id: str) -> HeldInPanel | None:
        """Mark the message or round an agent took from its inbox, and when; say it as now held."""
        now = self._clock.now()
        self._held = [held.taken(now) if held.said_id == said_id else held for held in self._held]
        return self._found(said_id)

    def taken_back(self, message_id: str) -> HeldInPanel | None:
        """Mark a message the reader took back, and when; say it as now held.

        A question taken back in a thread names none here, and marks nothing.

        Raises:
            MessageAnsweredError: if the agent has answered it: a take-back crossing the answer on its way would
                strike out what was answered.
        """
        if any(_answers(held, message_id) for held in self._held):
            msg = "the agent has answered it already"
            raise MessageAnsweredError(msg)
        now = self._clock.now()
        self._held = [_withdrawn(held, message_id, now) for held in self._held]
        return self._found(message_id)

    def _found(self, said_id: str) -> HeldInPanel | None:
        return next((held for held in self._held if held.said_id == said_id), None)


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
