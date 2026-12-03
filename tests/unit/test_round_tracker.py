"""How a round sent stands, from the inbox to the agent having worked it through, as the review tells its pages."""

from claude_review.domain.models import RoundSubmission, RoundUnderWay
from claude_review.domain.page_events import RoundsChanged
from claude_review.services.review.round_tracker import RoundTracker
from tests.helpers import FixedClock, RecordingPage

# When the round is sent, and when an agent takes it from its inbox
SENT_AT = 1_791_000_000_000
TAKEN_AT = SENT_AT + 4_000
FIRST = RoundSubmission(number=1, markdown="## round 1", comment_count=1)
SECOND = RoundSubmission(number=2, markdown="## round 2", comment_count=1)


def test_a_round_sent_waits_for_an_agent_until_one_takes_it_and_the_pages_hear_each() -> None:
    page = RecordingPage()
    clock = FixedClock(SENT_AT)
    rounds = RoundTracker(page, clock)

    rounds.sent(FIRST)
    clock.moment = TAKEN_AT
    rounds.taken(FIRST)

    assert page.told == [
        RoundsChanged(writing=2, under_way=RoundUnderWay(number=1, sent_at=SENT_AT, taken_at=None)),
        RoundsChanged(writing=2, under_way=RoundUnderWay(number=1, sent_at=SENT_AT, taken_at=TAKEN_AT)),
    ]


def test_an_older_round_taken_leaves_the_last_one_waiting() -> None:
    """Two rounds in the inbox: the agent taking the first has not taken the one the reader sent last."""
    page = RecordingPage()
    rounds = RoundTracker(page, FixedClock(SENT_AT))
    rounds.sent(FIRST)
    rounds.sent(SECOND)

    rounds.taken(FIRST)

    assert rounds.under_way == RoundUnderWay(number=2, sent_at=SENT_AT, taken_at=None)
    assert len(page.told) == 2


def test_a_round_is_worked_through_only_once_an_agent_took_it() -> None:
    """A retake or a work line put out before the agent took the round was about something else."""
    page = RecordingPage()
    rounds = RoundTracker(page, FixedClock(SENT_AT))
    rounds.sent(FIRST)

    rounds.worked_through()
    waiting = rounds.under_way
    rounds.taken(FIRST)
    rounds.worked_through()

    assert waiting == RoundUnderWay(number=1, sent_at=SENT_AT, taken_at=None)
    assert rounds.under_way is None
    assert page.told[-1] == RoundsChanged(writing=2, under_way=None)
