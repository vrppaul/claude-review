"""Functional requirement tests for the findings a review serves: what its detectors found on the lines a take added.

The review reads each take in the background, from the tree git wrote it
down as: the page asks for the findings, and is pushed them whole each
time they change. These run on git, over the review's own detectors.
"""

from pathlib import Path

from claude_review.domain.models import FIRST_ROUND
from claude_review.presentation.schemas.pushes import FindingsPush
from tests.helpers import (
    ReviewFactory,
    git,
    next_push,
    one_line_file,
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
NESTED_FUNCTION = "builtin/python/nested-function"
SHORT_NAME = "builtin/python/short-name"
RETAKE_ROUTE = "/api/retake"
RULES_ROUTE = "/api/rules"
FINDINGS_ROUTE = "/api/findings"
SUBMIT_ROUTE = "/api/submit"
CONVERSATION_ROUTE = "/api/conversation"
FINDINGS_HEADING = "### Found by the rules on added lines"
# The reader's choice that a function inside a function goes with their round by itself: no rule does until chosen
SENT_BY_ITSELF = {"rule": NESTED_FUNCTION, "choice": "send"}
# The rule broken where the change added `inner`, as a round sends it last
SENT_NESTED = (
    "### Found by the rules on added lines\n\n"
    "#### Function inside a function — `builtin/python/nested-function`\n\n"
    "A helper defined in the body of another function\n\n"
    "- `src/outer.py`:7 — `inner` is defined inside another function\n"
)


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
        (
            found["path"],
            found["line"],
            found["column"],
            found["words"],
            found["rule"],
            found["language"],
            found["message"],
        )
        for found in served["findings"]
    ] == [(OUTER, 7, 8, "inner", NESTED_FUNCTION, "Python", "`inner` is defined inside another function")]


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


async def test_the_rules_are_served_by_language_in_the_order_of_their_names_then_by_source_each_with_its_choice(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    """What each rule's findings do until the reader chooses."""
    with page_client(reviews.app(await repository_opening(tmp_git_repo))) as review_page:
        served = review_page.get(RULES_ROUTE).json()

    assert [
        (
            language["id"],
            language["name"],
            [
                (source["id"], source["name"], [(rule["id"], rule["choice"]) for rule in source["rules"]])
                for source in language["sources"]
            ],
        )
        for language in served["languages"]
    ] == [
        (
            "script",
            "JavaScript and TypeScript",
            [
                (
                    "builtin",
                    "Built in",
                    [
                        ("builtin/script/nested-function", "show"),
                        ("builtin/script/short-name", "show"),
                        ("builtin/script/pass-through", "off"),
                        ("builtin/script/null-guard", "off"),
                    ],
                )
            ],
        ),
        (
            "python",
            "Python",
            [
                (
                    "builtin",
                    "Built in",
                    [
                        (NESTED_FUNCTION, "show"),
                        (SHORT_NAME, "show"),
                        ("builtin/python/pass-through", "off"),
                        ("builtin/python/none-guard", "off"),
                    ],
                )
            ],
        ),
    ]


async def test_a_rule_the_reader_chooses_for_is_kept_and_its_findings_are_shown_as_chosen(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED + ADDED_NESTED})

    with page_client(reviews.app(await repository_opening(tmp_git_repo))) as review_page:
        until_the_findings_are_read(review_page)
        review_page.put(RULES_ROUTE, json=SENT_BY_ITSELF)
        rules = review_page.get(RULES_ROUTE).json()
        findings = review_page.get(FINDINGS_ROUTE).json()

    assert (
        [
            (rule["id"], rule["choice"])
            for language in rules["languages"]
            for source in language["sources"]
            for rule in source["rules"]
        ],
        [found["goes"] for found in findings["findings"]],
    ) == (
        [
            ("builtin/script/nested-function", "show"),
            ("builtin/script/short-name", "show"),
            ("builtin/script/pass-through", "off"),
            ("builtin/script/null-guard", "off"),
            (NESTED_FUNCTION, "send"),
            (SHORT_NAME, "show"),
            ("builtin/python/pass-through", "off"),
            ("builtin/python/none-guard", "off"),
        ],
        [True, True],
    )


async def test_a_round_sends_the_findings_of_a_rule_the_reader_has_send_by_itself_after_what_they_wrote(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    """Each rule broken is said once, with what it catches, then every place it was broken."""
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED})
    git(tmp_git_repo, "add", ".")
    git(tmp_git_repo, "commit", "-m", "kept")
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED + ADDED_NESTED})

    with page_client(reviews.app(await repository_opening(tmp_git_repo))) as review_page:
        until_the_findings_are_read(review_page)
        review_page.put(RULES_ROUTE, json=SENT_BY_ITSELF)
        sent = review_page.post(SUBMIT_ROUTE, json={"threads": [], "body": "Have a look.", "end": False}).json()

    assert sent["markdown"] == f"## Code Review Comments\n\nHave a look.\n\n{SENT_NESTED}"


async def test_a_finding_the_reader_chose_to_send_goes_with_the_round_and_the_round_in_the_panel_counts_it(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    """No rule sends its findings until the reader chooses; one finding chosen goes all the same."""
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED})
    git(tmp_git_repo, "add", ".")
    git(tmp_git_repo, "commit", "-m", "kept")
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED + ADDED_NESTED})

    with page_client(reviews.app(await repository_opening(tmp_git_repo))) as review_page:
        [inner] = until_the_findings_are_read(review_page)["findings"]
        review_page.put(f"{FINDINGS_ROUTE}/{inner['fingerprint']}/goes", json={"goes": True})
        sent = review_page.post(SUBMIT_ROUTE, json={"threads": [], "body": "Have a look.", "end": False}).json()
        [round_in_panel] = review_page.get(CONVERSATION_ROUTE).json()["said"]

    assert (sent["markdown"], round_in_panel["finding_count"]) == (
        f"## Code Review Comments\n\nHave a look.\n\n{SENT_NESTED}",
        1,
    )


async def test_a_finding_called_not_useful_is_pushed_so_and_goes_with_no_round(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED})
    git(tmp_git_repo, "add", ".")
    git(tmp_git_repo, "commit", "-m", "kept")
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED + ADDED_NESTED})

    with page_client(reviews.app(await repository_opening(tmp_git_repo))) as review_page:
        [inner] = until_the_findings_are_read(review_page)["findings"]
        review_page.put(RULES_ROUTE, json=SENT_BY_ITSELF)
        with open_session(review_page) as socket:
            review_page.put(f"{FINDINGS_ROUTE}/{inner['fingerprint']}/not-useful", json={"not_useful": True})
            [pushed] = next_push(socket, FindingsPush).findings.findings
        sent = review_page.post(SUBMIT_ROUTE, json={"threads": [], "body": "Have a look.", "end": False}).json()

    assert ((pushed.not_useful, pushed.goes), FINDINGS_HEADING in sent["markdown"]) == ((True, False), False)


async def test_a_review_opened_again_before_it_is_finished_keeps_what_the_reader_chose_for_a_finding(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED})
    git(tmp_git_repo, "add", ".")
    git(tmp_git_repo, "commit", "-m", "kept")
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED + ADDED_NESTED})
    opening = await repository_opening(tmp_git_repo)
    with page_client(reviews.app(opening)) as before:
        [inner] = until_the_findings_are_read(before)["findings"]
        before.put(f"{FINDINGS_ROUTE}/{inner['fingerprint']}/goes", json={"goes": True})
        before.put(f"{FINDINGS_ROUTE}/{inner['fingerprint']}/not-useful", json={"not_useful": True})

    with page_client(reviews.app(opening)) as again:
        [kept] = until_the_findings_are_read(again)["findings"]

    assert (kept["not_useful"], kept["goes"]) == (True, False)


async def test_a_round_sends_none_of_the_findings_of_a_rule_the_reader_turned_off_in_another_review(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    """The reader's choices are theirs in every review they have open: a round reads them as it is sent."""
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED + ADDED_NESTED})

    with (
        page_client(reviews.app(await repository_opening(tmp_git_repo))) as review_page,
        page_client(reviews.app_of_change([one_line_file()])) as other_review,
    ):
        until_the_findings_are_read(review_page)
        review_page.put(RULES_ROUTE, json=SENT_BY_ITSELF)
        other_review.put(RULES_ROUTE, json={"rule": NESTED_FUNCTION, "choice": "off"})
        sent = review_page.post(SUBMIT_ROUTE, json={"threads": [], "body": "Have a look.", "end": False}).json()

    assert sent["markdown"] == "## Code Review Comments\n\nHave a look.\n"


async def test_a_review_opened_again_before_it_is_finished_sends_none_of_the_findings_its_rounds_sent(
    tmp_git_repo: Path, reviews: ReviewFactory
) -> None:
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED})
    git(tmp_git_repo, "add", ".")
    git(tmp_git_repo, "commit", "-m", "kept")
    write_files(tmp_git_repo, {OUTER: KEPT_NESTED + ADDED_NESTED})
    opening = await repository_opening(tmp_git_repo)
    with page_client(reviews.app(opening)) as before:
        until_the_findings_are_read(before)
        before.put(RULES_ROUTE, json=SENT_BY_ITSELF)
        before.post(SUBMIT_ROUTE, json={"threads": [], "body": "Have a look.", "end": False})

    with page_client(reviews.app(opening)) as again:
        findings = until_the_findings_are_read(again)
        sent = again.post(SUBMIT_ROUTE, json={"threads": [], "body": "Once more.", "end": False}).json()

    assert (FINDINGS_HEADING in sent["markdown"], [found["sent_in_round"] for found in findings["findings"]]) == (
        False,
        [FIRST_ROUND],
    )
