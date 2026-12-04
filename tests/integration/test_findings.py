"""Functional requirement tests for the findings a review serves: what its detectors found on the lines a take added.

The review reads each take in the background, from the tree git wrote it
down as: the page asks for the findings, and is pushed them whole each
time they change. These run on git, over the review's own detectors.
"""

from pathlib import Path

from claude_review.presentation.schemas.pushes import FindingsPush
from tests.helpers import (
    ReviewFactory,
    git,
    next_push,
    open_session,
    page_client,
    repository_opening,
    until_the_findings_are_read,
    write_files,
)

OUTER = "src/outer.py"
# A helper nested before the change, which it leaves alone, and one the change adds
KEPT_NESTED = "def kept():\n    def old():\n        pass\n"
ADDED_NESTED = "\n\ndef outer():\n    def inner():\n        pass\n"
ADDED_LATER = "\n\ndef later():\n    def again():\n        pass\n"
NESTED_FUNCTION = "builtin/nested-function"
RETAKE_ROUTE = "/api/retake"
RULES_ROUTE = "/api/rules"
FINDINGS_ROUTE = "/api/findings"


async def test_the_findings_are_served_of_the_lines_the_take_on_screen_added(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED})
    git(tmp_git_repo, "add", ".")
    git(tmp_git_repo, "commit", "-m", "kept")
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED + ADDED_NESTED})

    with page_client(reviews.app(await repository_opening(tmp_git_repo))) as review_page:
        served = until_the_findings_are_read(review_page)
        take = review_page.get("/api/diff").json()["take"]

    assert (served["take"], served["failed"]) == (take, [])
    assert [
        (found["path"], found["line"], found["column"], found["words"], found["rule"], found["message"])
        for found in served["findings"]
    ] == [(OUTER, 7, 8, "inner", NESTED_FUNCTION, "`inner` is defined inside another function")]


async def test_a_retake_pushes_that_its_take_is_being_read_and_then_its_findings(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED + ADDED_NESTED})

    with page_client(reviews.app(await repository_opening(tmp_git_repo))) as review_page:
        until_the_findings_are_read(review_page)
        with open_session(review_page) as socket:
            write_files(tmp_git_repo, {OUTER: KEPT_NESTED + ADDED_NESTED + ADDED_LATER})
            review_page.post(RETAKE_ROUTE, json={})
            detecting = next_push(socket, FindingsPush).findings
            read = next_push(socket, FindingsPush).findings
        take = review_page.get("/api/diff").json()["take"]

    assert [(detecting.take, detecting.reading), (read.take, read.reading)] == [(take, "detecting"), (take, "read")]
    assert [found.line for found in read.findings] == [2, 7, 12]


async def test_the_rules_are_served_by_their_named_sources_each_with_what_its_findings_do_until_the_reader_chooses(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    with page_client(reviews.app(await repository_opening(tmp_git_repo))) as review_page:
        served = review_page.get(RULES_ROUTE).json()

    assert [
        (source["id"], source["name"], [(rule["id"], rule["choice"]) for rule in source["rules"]])
        for source in served["sources"]
    ] == [("builtin", "Built in", [(NESTED_FUNCTION, "send")])]


async def test_a_rule_the_reader_chooses_for_is_kept_and_its_findings_are_shown_as_chosen(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED + ADDED_NESTED})

    with page_client(reviews.app(await repository_opening(tmp_git_repo))) as review_page:
        until_the_findings_are_read(review_page)
        review_page.put(RULES_ROUTE, json={"rule": NESTED_FUNCTION, "choice": "show"})
        rules = review_page.get(RULES_ROUTE).json()
        findings = review_page.get(FINDINGS_ROUTE).json()

    assert (
        [rule["choice"] for rule in rules["sources"][0]["rules"]],
        [found["sends"] for found in findings["findings"]],
    ) == (
        ["show"],
        [False, False],
    )
