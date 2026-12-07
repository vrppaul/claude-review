"""The reader's settings and how far they have been shown around, kept for every review.

Every review runs on a port of its own, and a browser keeps one store per
port, so a choice kept there was gone in the next repository's review. The
server keeps them in the reader's own files instead.
"""

from contextlib import AbstractAsyncContextManager
from http import HTTPStatus
from pathlib import Path

import pytest
from httpx2 import AsyncClient

from claude_review.hosting.workspace import ReaderFiles
from tests.helpers import ReviewFactory, http_client

# The settings file as a release before stories wrote it, for a reader who chose the dark theme: no model
# of this release writes one without the choice
KEPT_BEFORE_STORIES = (
    '{"theme": "dark", "diff_layout": "unified", "ignore_whitespace": false, "sound_on_replies": false}'
)
# The settings file as a release before rules were written for a language wrote it, for a reader who chose the dark
# theme and to send one rule's findings by themselves, by an id of a form no rule has now
KEPT_BEFORE_RULES_BY_LANGUAGE = '{"theme": "dark", "rule_choices": {"builtin/nested-function": "send"}}'
# How far a release before stories had shown the reader around: no model of this release writes one without
# whether Story was introduced
SHOWN_AROUND_BEFORE_STORIES = '{"seen_release": "1.5.0"}'


@pytest.fixture
def reader_files(tmp_path: Path) -> ReaderFiles:
    """A reader no review on this machine has kept anything about."""
    return ReaderFiles(settings=tmp_path / "config" / "settings.json", guide=tmp_path / "state" / "guide.json")


def _client(reviews: ReviewFactory) -> AbstractAsyncContextManager[AsyncClient]:
    """A review of nothing in particular: what it remembers is the reader's, not its own."""
    return http_client(reviews.app_of_change([]))


async def test_a_reader_who_never_chose_gets_the_defaults_and_is_told_so(reviews: ReviewFactory) -> None:
    async with _client(reviews) as client:
        seen = (await client.get("/api/settings")).json()

    assert seen == {
        "record": {
            "theme": "system",
            "diff_layout": "unified",
            "ignore_whitespace": False,
            "blame_every_file": False,
            "sound_on_replies": False,
            "story_writing": "ask_first",
        },
        "stored": False,
    }


async def test_settings_kept_before_stories_were_a_choice_are_read_with_each_story_asked_first(
    reviews: ReviewFactory, reader_files: ReaderFiles
) -> None:
    """A story spends the agent's tokens: a release that brings the choice writes one unasked for nobody."""
    reader_files.settings.parent.mkdir(parents=True)
    reader_files.settings.write_text(KEPT_BEFORE_STORIES)

    async with _client(reviews) as client:
        seen = (await client.get("/api/settings")).json()

    assert (seen["record"]["theme"], seen["record"]["story_writing"], seen["stored"]) == ("dark", "ask_first", True)


async def test_settings_holding_the_choice_of_a_rule_since_renamed_are_read_with_every_other_choice(
    reviews: ReviewFactory, reader_files: ReaderFiles
) -> None:
    reader_files.settings.parent.mkdir(parents=True)
    reader_files.settings.write_text(KEPT_BEFORE_RULES_BY_LANGUAGE)

    async with _client(reviews) as client:
        seen = (await client.get("/api/settings")).json()

    assert (seen["record"]["theme"], seen["stored"]) == ("dark", True)


async def test_a_choice_made_in_one_review_is_there_in_the_next(reviews: ReviewFactory) -> None:
    async with _client(reviews) as client:
        await client.put("/api/settings", json={"theme": "dark"})
    async with _client(reviews) as another_review:
        seen = (await another_review.get("/api/settings")).json()

    assert seen["record"]["theme"] == "dark"
    assert seen["stored"] is True


async def test_a_choice_the_review_does_not_know_is_refused(reviews: ReviewFactory, reader_files: ReaderFiles) -> None:
    async with _client(reviews) as client:
        unknown = await client.put("/api/settings", json={"font": "large"})
        wrong = await client.put("/api/settings", json={"theme": "sepia"})

    assert (unknown.status_code, wrong.status_code) == (422, 422)
    assert not reader_files.settings.exists()


async def test_the_release_a_reader_was_shown_is_remembered(reviews: ReviewFactory) -> None:
    async with _client(reviews) as client:
        before = (await client.get("/api/guide")).json()
        await client.put("/api/guide", json={"seen_release": "1.5.0"})
        after = (await client.get("/api/guide")).json()

    assert before == {
        "record": {"seen_release": None, "story_introduced": False, "feedback_introduced": False},
        "stored": False,
    }
    assert after == {
        "record": {"seen_release": "1.5.0", "story_introduced": False, "feedback_introduced": False},
        "stored": True,
    }


async def test_a_reader_shown_around_before_stories_is_introduced_to_story_and_keeps_their_release(
    reviews: ReviewFactory, reader_files: ReaderFiles
) -> None:
    reader_files.guide.parent.mkdir(parents=True)
    reader_files.guide.write_text(SHOWN_AROUND_BEFORE_STORIES)

    async with _client(reviews) as client:
        before = (await client.get("/api/guide")).json()
        await client.put("/api/guide", json={"story_introduced": True})
        after = (await client.get("/api/guide")).json()

    assert before["record"] == {"seen_release": "1.5.0", "story_introduced": False, "feedback_introduced": False}
    assert after["record"] == {"seen_release": "1.5.0", "story_introduced": True, "feedback_introduced": False}


async def test_settings_and_what_was_shown_are_kept_apart(reviews: ReviewFactory, reader_files: ReaderFiles) -> None:
    """Configuration is often kept in git; a release number changing there would be noise."""
    async with _client(reviews) as client:
        await client.put("/api/guide", json={"seen_release": "1.5.0"})

    assert reader_files.guide.exists()
    assert not reader_files.settings.exists()


async def test_a_choice_sent_as_null_is_a_choice_not_sent(reviews: ReviewFactory) -> None:
    async with _client(reviews) as client:
        await client.put("/api/settings", json={"theme": "dark"})
        response = await client.put("/api/settings", json={"theme": None, "diff_layout": "split"})

    assert response.status_code == HTTPStatus.OK
    assert (response.json()["theme"], response.json()["diff_layout"]) == ("dark", "split")
