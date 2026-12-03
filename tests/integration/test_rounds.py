"""Sending a round without ending the review.

A review used to end the moment it was sent: the server wound down and the
tab died, so an answer had nowhere to come back to. A round is the same
send, except the review stays open — the agent answers, changes what it
changed, retakes the diff, and reading continues.
"""

import asyncio
from http import HTTPStatus
from pathlib import Path
from typing import override

import pytest
from fastapi.testclient import TestClient
from httpx2 import AsyncClient

from claude_review.domain.interfaces import GitError
from claude_review.domain.models import FIRST_ROUND, FilesRead, LineStanding
from claude_review.presentation.schemas.pushes import AnswererPush, DiffPush, HandedPush
from claude_review.services.review_opening import ReviewOpening
from tests.helpers import (
    CONVERSATION_ROUTE,
    DIFF_ROUTE,
    EVENTS_ROUTE,
    FIRST_THREAD_ID,
    GLANCE_AT_EVENTS,
    LOCAL_HEADERS,
    REVIEW_ROUTE,
    REVIEWED_FILE,
    REVIEWED_LINE,
    WAIT_FOR_EVENT,
    ReviewFactory,
    added_line,
    diff_file,
    git,
    http_client,
    line_json,
    next_push,
    open_session,
    page_client,
    pointed_json,
    repository_opening,
    review_has_ended,
    thread_json,
    until_an_agent_waits,
)
from tests.without_git import RepositoryHeldStill, change_held_still

A_THREAD = thread_json(line_json(REVIEWED_FILE, 1), "Still reads oddly.")


@pytest.fixture
async def opened_repository(tmp_git_repo: Path) -> ReviewOpening:
    """The repository under review, as the command line opens it; the review reads its diff again as it opens."""
    return await repository_opening(tmp_git_repo)


async def test_a_round_does_not_end_the_review(client: AsyncClient) -> None:
    response = await client.post("/api/submit", json={"threads": [A_THREAD], "end": False}, headers=LOCAL_HEADERS)

    assert response.json()["ended"] is False
    assert not await review_has_ended(client)


async def test_the_last_send_ends_the_review(client: AsyncClient) -> None:
    """The plain flow: one send, and the review is over."""
    response = await client.post("/api/submit", json={"threads": [A_THREAD], "end": True}, headers=LOCAL_HEADERS)

    assert response.json()["ended"] is True
    assert await review_has_ended(client)


async def test_a_send_has_to_say_whether_it_is_the_last(client: AsyncClient) -> None:
    """Guessed, it would end a review the reader meant to keep, or keep one they meant to end."""
    response = await client.post("/api/submit", json={"threads": [A_THREAD]}, headers=LOCAL_HEADERS)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert not await review_has_ended(client)


async def test_the_answerer_is_handed_the_round(client: AsyncClient) -> None:
    waiting = asyncio.ensure_future(client.post(EVENTS_ROUTE, params=WAIT_FOR_EVENT, headers=LOCAL_HEADERS))
    await until_an_agent_waits(client, LOCAL_HEADERS)

    await client.post("/api/submit", json={"threads": [A_THREAD], "end": False}, headers=LOCAL_HEADERS)
    event = (await waiting).json()
    [sent] = (await client.get(CONVERSATION_ROUTE, headers=LOCAL_HEADERS)).json()["said"]

    assert event["type"] == "round"
    assert event["round"]["number"] == 1
    assert "Still reads oddly." in event["round"]["markdown"]
    # What the agent's answer names, so it lands under the round in the panel
    assert event["round"]["message_id"] == sent["said_id"]


def test_every_page_hears_in_one_push_what_a_round_handed_the_agent(review_page: TestClient) -> None:
    """The comments went with the round: each is the agent's to read as it was sent, and the reader's no longer.
    One push for the round, however many it carries, so a page is never left behind by a long one; each says the
    round it went in, which the page says of it from then on."""
    another = {**A_THREAD, "thread_id": "comment-2"}

    with open_session(review_page) as socket:
        review_page.post("/api/submit", json={"threads": [A_THREAD, another], "end": False})

        handed = next_push(socket, HandedPush).handed

    assert [(thread_id, has.round) for thread_id, has in handed.items()] == [
        (FIRST_THREAD_ID, FIRST_ROUND),
        ("comment-2", FIRST_ROUND),
    ]


async def test_a_later_round_says_which_round_it_is(client: AsyncClient) -> None:
    await client.post("/api/submit", json={"threads": [A_THREAD], "end": False}, headers=LOCAL_HEADERS)
    second = await client.post("/api/submit", json={"threads": [A_THREAD], "end": False}, headers=LOCAL_HEADERS)

    assert second.json()["markdown"].startswith("## Code Review Comments — round 2")


async def test_a_thread_quoting_fewer_lines_than_it_names_is_refused(client: AsyncClient) -> None:
    """The page drew only some of those lines: an agent applying the suggestion would delete the rest unseen."""
    across_a_gap = {**line_json(REVIEWED_FILE, 1, 3), "quote": ["the first line, and no other"]}
    thread = thread_json(across_a_gap, "Replace these.")

    response = await client.post("/api/submit", json={"threads": [thread], "end": False}, headers=LOCAL_HEADERS)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert "names 3 lines but quotes 1" in response.json()["detail"]
    assert (await client.get(REVIEW_ROUTE, headers=LOCAL_HEADERS)).json()["round"] == 1


async def test_ending_the_review_closes_it(client: AsyncClient) -> None:
    response = await client.post("/api/end", json={}, headers=LOCAL_HEADERS)

    assert response.status_code == HTTPStatus.NO_CONTENT
    assert await review_has_ended(client)


async def test_a_waiting_agent_is_told_the_review_ended(client: AsyncClient) -> None:
    waiting = asyncio.ensure_future(client.post(EVENTS_ROUTE, params=WAIT_FOR_EVENT, headers=LOCAL_HEADERS))
    await until_an_agent_waits(client, LOCAL_HEADERS)

    await client.post("/api/end", json={}, headers=LOCAL_HEADERS)

    assert (await waiting).json()["type"] == "closed"


async def test_retaking_the_diff_serves_what_changed_since(tmp_git_repo: Path, reviews: ReviewFactory) -> None:
    async with http_client(reviews.app(await repository_opening(tmp_git_repo))) as client:
        (tmp_git_repo / "added.py").write_text("print('hi')\n")
        git(tmp_git_repo, "add", ".")

        retaken = await client.post("/api/retake", json={}, headers=LOCAL_HEADERS)
        diff = await client.get(DIFF_ROUTE, headers=LOCAL_HEADERS)

    assert retaken.status_code == HTTPStatus.OK
    assert retaken.json()["file_count"] == 1
    assert [served["path"] for served in diff.json()["files"]] == ["added.py"]


async def test_a_review_without_a_repository_cannot_retake_its_diff(files_client: AsyncClient) -> None:
    response = await files_client.post("/api/retake", json={}, headers=LOCAL_HEADERS)

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_the_review_learns_that_someone_is_there_to_answer(review_page: TestClient) -> None:
    """Rounds are only offered when an agent is actually waiting on them."""
    with open_session(review_page) as socket:
        before = review_page.get(REVIEW_ROUTE).json()["answerer_attached"]
        review_page.post(EVENTS_ROUTE, params=GLANCE_AT_EVENTS)

        assert next_push(socket, AnswererPush) == AnswererPush(attached=True)

    assert before is False
    # And a review opened only now learns it too
    assert review_page.get(REVIEW_ROUTE).json()["answerer_attached"] is True


def test_a_retake_tells_the_page_how_many_files_the_review_now_holds(
    tmp_git_repo: Path, reviews: ReviewFactory, opened_repository: ReviewOpening
) -> None:
    """The review's own count: a page reading a narrower base cannot count the review from its screen."""
    with page_client(reviews.app(opened_repository)) as review_page:
        (tmp_git_repo / "added.py").write_text("print('hi')\n")
        git(tmp_git_repo, "add", ".")

        with open_session(review_page) as socket:
            review_page.post("/api/retake", json={})
            told = next_push(socket, DiffPush)

    assert told.file_count == 1


def test_a_retake_is_measured_from_where_the_round_began(
    tmp_git_repo: Path, reviews: ReviewFactory, opened_repository: ReviewOpening
) -> None:
    """Twice through the loop in one round, and the count still means what it says.

    The agent may take the diff again several times while one round is being
    written. Measuring each from the take before it would leave "3 files have
    changed since round 1" opening a screen of five: the base the reader is
    offered for round 1 is where round 1 began, so the count is taken from
    there too.
    """
    (tmp_git_repo / "first.py").write_text("one\n")

    with page_client(reviews.app(opened_repository)) as review_page:
        (tmp_git_repo / "first.py").write_text("two\n")
        review_page.post("/api/retake", json={})

        with open_session(review_page) as socket:
            (tmp_git_repo / "second.py").write_text("only this one now\n")
            review_page.post("/api/retake", json={})
            told = next_push(socket, DiffPush)

    assert told.changes is not None
    assert told.changes.since_round == 1
    assert sorted(told.changes.paths) == ["first.py", "second.py"]


def test_a_review_that_keeps_nothing_says_it_cannot_tell_what_changed(
    reviews: ReviewFactory, opened_repository: ReviewOpening
) -> None:
    """Without a mark to compare against, the review must not claim nothing moved."""
    with (
        page_client(reviews.app(opened_repository, keeps_marks=False)) as review_page,
        open_session(review_page) as socket,
    ):
        review_page.post("/api/retake", json={})

        assert next_push(socket, DiffPush).changes is None


async def test_after_a_retake_each_thread_is_told_where_its_lines_went(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    """The browser holds the threads and the server holds the diff they hang on; a file the change reverted
    still holds its lines."""
    (tmp_git_repo / "a.py").write_text("def run():\n    return 1\n")
    (tmp_git_repo / "initial.txt").write_text("initial content\nadded, then reverted\n")
    on_run = {**line_json("a.py", 1), "quote": ["def run():"]}
    on_walk = {**on_run, "quote": ["def walk():"]}
    on_reverted = {**line_json("initial.txt", 1), "quote": ["initial content"]}

    async with http_client(reviews.app(await repository_opening(tmp_git_repo))) as client:
        (tmp_git_repo / "a.py").write_text("import sys\ndef run():\n    return 1\n")
        (tmp_git_repo / "initial.txt").write_text("initial content\n")
        await client.post("/api/retake", json={}, headers=LOCAL_HEADERS)
        response = await client.post(
            "/api/anchors/follow", json={"anchors": [on_run, on_walk, on_reverted]}, headers=LOCAL_HEADERS
        )

    followed, gone, reverted = response.json()["anchors"]
    assert (followed["start_line"], followed["standing"]) == (2, LineStanding.ON_ITS_LINES)
    assert (gone["start_line"], gone["standing"]) == (1, LineStanding.LINES_GONE)
    assert (reverted["start_line"], reverted["standing"]) == (1, LineStanding.ON_ITS_LINES)


async def test_a_thread_on_a_place_the_change_forgot_follows_it_once_the_change_writes_above_it(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    """The file joins the diff, whose hunk shows the lines written and not the place: the place moved all the same."""
    far_below = [f"line {number}\n" for number in range(1, 21)]
    (tmp_git_repo / "forgot.py").write_text("".join(far_below))
    git(tmp_git_repo, "add", "forgot.py")
    git(tmp_git_repo, "commit", "-m", "forgot")
    (tmp_git_repo / "a.py").write_text("x = 1\n")

    async with http_client(reviews.app(await repository_opening(tmp_git_repo))) as client:
        await client.post(
            "/api/point", json={"lines": pointed_json("forgot.py", 19), "body": "Here too.", "severity": "note"}
        )
        [raised] = (await client.get("/api/threads")).json()["threads"]
        (tmp_git_repo / "forgot.py").write_text("import os\nimport sys\n" + "".join(far_below))
        await client.post("/api/retake", json={}, headers=LOCAL_HEADERS)
        response = await client.post("/api/anchors/follow", json={"anchors": [raised["anchor"]]}, headers=LOCAL_HEADERS)

    [followed] = response.json()["anchors"]
    assert (followed["start_line"], followed["standing"]) == (21, LineStanding.ON_ITS_LINES)


class TreesUnread(RepositoryHeldStill):
    """A repository held still whose trees git will not read just now."""

    @override
    async def files_of(self, root: Path, tree: str, paths: list[str]) -> FilesRead:
        msg = "git cannot read the tree just now"
        raise GitError(msg)


async def test_threads_follow_in_the_diff_alone_when_git_will_not_read_the_take(reviews: ReviewFactory) -> None:
    """A thread is never left unmoved for git's sake, nor called gone from a file nobody read."""
    change = [diff_file(REVIEWED_FILE, [added_line(1, "import sys"), added_line(2, REVIEWED_LINE)])]
    hosted = reviews.hosted(change_held_still(change, title=""), repository=TreesUnread(change))
    on_the_line = {**line_json(REVIEWED_FILE, 1), "quote": [REVIEWED_LINE]}
    on_a_file_the_change_left_alone = {**line_json("untouched.py", 4), "quote": ["kept = True"]}

    async with http_client(hosted.app) as client:
        response = await client.post(
            "/api/anchors/follow",
            json={"anchors": [on_the_line, on_a_file_the_change_left_alone]},
            headers=LOCAL_HEADERS,
        )

    followed, left_alone = response.json()["anchors"]
    assert (followed["start_line"], followed["standing"]) == (2, LineStanding.ON_ITS_LINES)
    assert left_alone == on_a_file_the_change_left_alone
