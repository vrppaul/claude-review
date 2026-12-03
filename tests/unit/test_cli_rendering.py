"""How a review under way reads to an agent catching up on it: an index first, a thread in full when named."""

from pathlib import Path

import pytest

from claude_review.cli.rendering import GIST_LENGTH, render_catch_up, render_thread
from claude_review.domain import models
from claude_review.domain.checks import CheckStatus
from claude_review.domain.models import CommentSeverity, LineStanding, Turn, TurnAuthor
from claude_review.presentation.schemas.agent import AgentStatus, CatchUpResponse, PanelEntry, RoundTaken
from claude_review.presentation.schemas.checks import Check
from claude_review.presentation.schemas.threads import Thread, ThreadSummary
from tests.helpers import line_anchor, thread

SAID_AT = 1
# What somebody says who pastes a screenshot and types nothing, or no more than a line break
NOTHING_TYPED = ["", " \n"]

# A thread as the server holds it, so this reads what the agent is handed
DISCUSSED = thread(
    line_anchor("src/routes.py", 118, 130, quote=["    return event"]),
    "Does a round overtake a question?\nAnd if it does, what then?",
    thread_id="comment-4",
    severity=CommentSeverity.QUESTION,
    turns=[Turn(author=TurnAuthor.AUTHOR, body="It cannot: one queue.", round=2, images=[])],
)
SETTLED = thread(line_anchor("src/app.py", 3), "Rename it", thread_id="comment-5", resolved=True)
GONE = thread(line_anchor("src/old.py", 9, standing=LineStanding.LINES_GONE), "This moved", thread_id="comment-6")
RAISED = thread(line_anchor("src/app.py", 7), "Kept on purpose", thread_id="raised-1", raised_by=TurnAuthor.AUTHOR)

ASKED_TO_RUN_THE_TESTS = PanelEntry(
    message_id="panel-1", author=TurnAuthor.READER, body="Run the tests", at=SAID_AT, images=[]
)


def _summary(thread: models.Thread) -> ThreadSummary:
    """A thread as the catch-up lists it."""
    return ThreadSummary.from_thread(Thread.from_domain(thread))


SEEN = CatchUpResponse(
    title="claude-review: uncommitted changes",
    round=3,
    file_count=7,
    answerer_attached=True,
    agent=AgentStatus(model="opus-5", context="45% of 1M", at=SAID_AT),
    threads=[_summary(DISCUSSED)],
    panel=[ASKED_TO_RUN_THE_TESTS],
    rounds_taken=[],
    checks=[],
)

# A check the code has not moved on from, and one nobody can say it has not: git could not read its tree
TESTS_CURRENT = Check(
    name="pytest",
    status=CheckStatus.PASSED,
    summary="412 passed",
    failures=[],
    round=3,
    at=SAID_AT,
    changed_since=[],
    out_of_date=False,
)
LINT_OUT_OF_DATE = Check(
    name="ruff",
    status=CheckStatus.FAILED,
    summary="1 error",
    failures=[],
    round=3,
    at=SAID_AT,
    changed_since=None,
    out_of_date=True,
)


def _line_of(printed: str, thread_id: str) -> str:
    [found] = [line for line in printed.splitlines() if line.startswith(thread_id)]
    return found


def test_catching_up_costs_a_line_a_thread() -> None:
    """An index is what makes catching up cheaper than being handed the review."""
    printed = render_catch_up(SEEN)

    assert "round 3 · 7 files" in printed
    assert "src/routes.py:118-130" in _line_of(printed, "comment-4")
    assert "question" in _line_of(printed, "comment-4")
    # The first line of the comment, and not the second
    assert "Does a round overtake a question?" in printed
    assert "And if it does" not in printed


def test_only_threads_still_to_settle_count_as_open() -> None:
    """Settled and outdated threads are history; the count says what is left to do."""
    threads = [_summary(each) for each in (DISCUSSED, SETTLED, GONE)]

    printed = render_catch_up(SEEN.model_copy(update={"threads": threads}))

    assert "3 threads, 1 open" in printed


def test_each_round_taken_and_unanswered_is_listed_by_the_id_it_is_answered_under() -> None:
    """A round another agent took and never answered waits on whoever catches up: `say --message` with its id."""
    taken = RoundTaken(number=2, message_id="round-7f3a", summary="Names first.\nThen the tests.")

    printed = render_catch_up(SEEN.model_copy(update={"rounds_taken": [taken]}))

    assert "round 2  round-7f3a" in printed
    assert "Names first." in printed
    assert "Then the tests." not in printed


def test_one_of_anything_is_counted_as_one() -> None:
    printed = render_catch_up(SEEN.model_copy(update={"file_count": 1}))

    assert printed.splitlines()[0].endswith("round 3 · 1 file")
    assert "1 thread, 1 open" in printed
    assert "panel: 1 message" in printed
    assert "1 turn" in _line_of(printed, "comment-4")


def test_what_is_not_ordinary_about_a_thread_is_marked_on_its_line() -> None:
    """Settled, outdated, raised by the agent: each changes what a thread asks of it."""
    threads = [_summary(each) for each in (SETTLED, GONE, RAISED)]

    printed = render_catch_up(SEEN.model_copy(update={"threads": threads}))

    assert "resolved" in _line_of(printed, "comment-5")
    assert "outdated" in _line_of(printed, "comment-6")
    assert "yours" in _line_of(printed, "raised-1")


def test_a_long_comment_is_cut_to_one_line_of_the_index() -> None:
    long = thread(line_anchor("src/app.py", 1), "word " * GIST_LENGTH, thread_id="comment-7")

    printed = render_catch_up(SEEN.model_copy(update={"threads": [_summary(long)]}))
    [gist] = [line.strip() for line in printed.splitlines() if line.strip().startswith("word")]

    assert len(gist) == GIST_LENGTH
    assert gist.endswith("…")


def test_a_thread_asked_for_by_name_comes_in_full() -> None:
    """The index is for choosing what to read; this is the reading."""
    printed = render_thread(Thread.from_domain(DISCUSSED))

    assert printed.startswith("comment-4  src/routes.py:118-130  question")
    assert "And if it does, what then?" in printed
    assert "you: It cannot: one queue." in printed
    assert "lines:     return event" in printed


def test_the_checks_reported_are_a_line_saying_how_each_ended_and_which_to_run_again() -> None:
    printed = render_catch_up(SEEN.model_copy(update={"checks": [TESTS_CURRENT, LINT_OUT_OF_DATE]}))

    assert "checks: pytest passed · ruff failed, out of date" in printed.splitlines()


def test_a_review_nobody_answers_says_so() -> None:
    """Because it changes what the agent should do next, or whether it can."""
    printed = render_catch_up(SEEN.model_copy(update={"answerer_attached": False}))

    assert "nobody answering" in printed


@pytest.mark.parametrize("body", NOTHING_TYPED)
def test_an_image_said_in_the_panel_is_listed_as_a_file_to_open(body: str) -> None:
    """The words alone would leave "look at this" pointing at nothing."""
    image = Path("/tmp/tmp0a1b.claude-review/images/0a1b.png")
    said = ASKED_TO_RUN_THE_TESTS.model_copy(update={"body": body, "images": [image]})

    printed = render_catch_up(SEEN.model_copy(update={"panel": [said]}))

    assert "reader: (image)" in printed
    assert f"image: {image}" in printed


@pytest.mark.parametrize("body", NOTHING_TYPED)
def test_an_image_in_a_thread_read_in_full_is_listed_as_a_file_to_open(body: str) -> None:
    """Reading a thread in full hands its images over; without their paths, nothing could open them."""
    opened_with = Path("/tmp/tmp0a1b.claude-review/images/0a1b.png")
    answered_with = Path("/tmp/tmp0a1b.claude-review/images/2c3d.png")
    pictured = thread(
        line_anchor("src/app.py", 3),
        "This renders wrong",
        images=[opened_with],
        turns=[Turn(author=TurnAuthor.READER, body=body, round=1, images=[answered_with])],
    )

    printed = render_thread(Thread.from_domain(pictured))

    assert f"image: {opened_with}" in printed
    assert "reader: (image)" in printed
    assert f"image: {answered_with}" in printed
