"""Functional requirement tests for who changed the lines a change stands among, and how a run of them came to be.

Read from git at the review's base: the lines a removed line and a kept one stand on, numbered as the diff's old
side numbers them.
"""

from http import HTTPStatus
from pathlib import Path

from httpx2 import AsyncClient

from tests.helpers import ReviewFactory, git, http_client, repository_opening, write_files

BLAME_ROUTE = "/api/blame"
LINE_HISTORY_ROUTE = "/api/line-history"

# A file its first commit wrote whole, a second commit rewrote the middle of, and the change under review touches
# at its end
BLAMED_FILE = "src/app.py"
FIRST_SUMMARY = "write the app"
SECOND_SUMMARY = "rework the middle"
SECOND_BODY = "The middle read two ways."
SECOND_MESSAGE = (
    f"{SECOND_SUMMARY}\n\n{SECOND_BODY}\n\nCo-Authored-By: A Helper <helper@example.com>\nSigned-off-by: Test <t@t>\n"
)
FIRST_WRITTEN = "one\ntwo\nthree\nfour\nfive\n"
SECOND_WRITTEN = "one\ntwo\nTHREE\nFOUR\nfive\n"
UNDER_REVIEW = "one\ntwo\nTHREE\nFOUR\nfive, changed\n"


async def _review_of_a_file_written_twice(repository: Path, reviews: ReviewFactory) -> AsyncClient:
    """A client of a review of the change at the end of a file two commits wrote: the first whole, the second its
    middle."""
    write_files(repository, {BLAMED_FILE: FIRST_WRITTEN})
    git(repository, "add", ".")
    git(repository, "commit", "-m", FIRST_SUMMARY)
    write_files(repository, {BLAMED_FILE: SECOND_WRITTEN})
    git(repository, "commit", "-am", SECOND_MESSAGE)
    write_files(repository, {BLAMED_FILE: UNDER_REVIEW})
    return http_client(reviews.app(await repository_opening(repository)))


async def test_a_files_lines_are_blamed_in_runs_by_the_commit_that_changed_them_last_at_the_base(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    async with await _review_of_a_file_written_twice(tmp_git_repo, reviews) as client:
        response = await client.get(BLAME_ROUTE, params={"path": BLAMED_FILE})

    assert [(run["first"], run["last"], run["commit"]["summary"]) for run in response.json()["runs"]] == [
        (1, 2, FIRST_SUMMARY),
        (3, 4, SECOND_SUMMARY),
        (5, 5, FIRST_SUMMARY),
    ]


async def test_the_history_of_lines_lists_each_commit_newest_first_with_what_it_did_to_them_and_no_trailers(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    async with await _review_of_a_file_written_twice(tmp_git_repo, reviews) as client:
        response = await client.get(LINE_HISTORY_ROUTE, params={"path": BLAMED_FILE, "first": 3, "last": 4})

    changes = response.json()["changes"]
    assert [(change["commit"]["summary"], change["body"]) for change in changes] == [
        (SECOND_SUMMARY, SECOND_BODY),
        (FIRST_SUMMARY, ""),
    ]
    assert [(line["kind"], line["content"]) for hunk in changes[0]["hunks"] for line in hunk["lines"]] == [
        ("delete", "three"),
        ("delete", "four"),
        ("add", "THREE"),
        ("add", "FOUR"),
    ]


async def test_a_file_the_base_lacks_has_no_one_who_changed_its_lines(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    write_files(tmp_git_repo, {"src/new.py": "written by the change\n"})

    async with http_client(reviews.app(await repository_opening(tmp_git_repo))) as client:
        response = await client.get(BLAME_ROUTE, params={"path": "src/new.py"})

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json() == {"detail": "the review's base holds no file at src/new.py"}


async def test_a_moved_files_lines_are_blamed_where_the_base_holds_it(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    write_files(tmp_git_repo, {"before.py": FIRST_WRITTEN})
    git(tmp_git_repo, "add", ".")
    git(tmp_git_repo, "commit", "-m", FIRST_SUMMARY)
    git(tmp_git_repo, "mv", "before.py", "after.py")
    write_files(tmp_git_repo, {"after.py": SECOND_WRITTEN})

    async with http_client(reviews.app(await repository_opening(tmp_git_repo))) as client:
        response = await client.get(BLAME_ROUTE, params={"path": "after.py"})

    assert [(run["first"], run["last"], run["commit"]["summary"]) for run in response.json()["runs"]] == [
        (1, 5, FIRST_SUMMARY)
    ]


async def test_the_history_of_lines_stops_at_thirty_changes_and_says_how_many_older_ones_there_are(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    for written in range(33):
        write_files(tmp_git_repo, {BLAMED_FILE: f"written {written} times\n"})
        git(tmp_git_repo, "add", ".")
        git(tmp_git_repo, "commit", "-m", f"write it again, {written}")

    async with http_client(reviews.app(await repository_opening(tmp_git_repo))) as client:
        response = await client.get(LINE_HISTORY_ROUTE, params={"path": BLAMED_FILE, "first": 1, "last": 1})

    history = response.json()
    assert (len(history["changes"]), history["older"]) == (30, 3)
    assert history["changes"][0]["commit"]["summary"] == "write it again, 32"


async def test_the_history_of_lines_past_the_files_end_is_refused(tmp_git_repo: Path, reviews: ReviewFactory) -> None:
    async with await _review_of_a_file_written_twice(tmp_git_repo, reviews) as client:
        response = await client.get(LINE_HISTORY_ROUTE, params={"path": BLAMED_FILE, "first": 6, "last": 6})

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert response.json() == {"detail": "src/app.py has 5 lines, not 6-6"}
