"""Functional requirement tests for a model the review makes from another: it says everything the other said.

A piece of a file, a step as it is told, an anchor moved, a message taken
back, a refused field named anew: each is made from a model the review
already holds, and says all of it again but what was replaced. One that
left a field out would still be a model, and nobody would see what it no
longer says — a piece of a file that became a link, not saying so.
"""

import pytest
from pydantic import BaseModel, ConfigDict

from claude_review.domain.checks import CheckFailure, CheckReport, CheckStatus
from claude_review.domain.code_names import DefinitionKind, NameDefined
from claude_review.domain.line_history import Commit, LinesChangeWritten
from claude_review.domain.models import (
    ChapterBlock,
    ChapterText,
    CommentSeverity,
    DiffFile,
    DiffLayout,
    FileStatus,
    GuideState,
    LineSide,
    LineSpan,
    LineStanding,
    NamedFile,
    OverviewBlock,
    OverviewText,
    ReaderSettings,
    RoundEnd,
    RoundInPanel,
    SaidAsHanded,
    SaidInPanel,
    StoryWriting,
    Theme,
    ThreadAsHanded,
    ThreadDraft,
    TurnAuthor,
    TurnDraft,
    Unshown,
)
from claude_review.domain.story import CodeMovedOn, Chapter, KeptStory, LeftOut, Step, StepNow, StoryAsking
from claude_review.presentation.schemas.records import GuideChange, SettingsChange
from claude_review.services.code_names.found import FoundSoFar
from claude_review.domain.findings import FindingChoice, FindingKept, FindingsReading, TakeFindings
from claude_review.domain.rules import Rule, RuleChoice, RuleLanguage, RuleSource, SourceRules
from claude_review.services.findings.builtin.syntax_rule import RuleHit, RuleWords
from claude_review.services.findings.take_detection import Declared
from claude_review.presentation.schemas.refusal import FieldRefusal
from tests.helpers import line_anchor, story_anchor
from tests.stories import canvas_story, hunk


class MadeFrom(BaseModel):
    """A model made from another: which it is, and the fields its making writes anew, or adds."""

    model_config = ConfigDict(frozen=True)

    what: str
    source: BaseModel
    made: BaseModel
    replaced: set[str]


# A file with everything a file may say of itself: moved, its mode changed, and why its lines are not shown
FILE = DiffFile(
    path="src/moved.py",
    old_path="src/service.py",
    status=FileStatus.RENAMED,
    hunks=[hunk(10, 10, " -+ ")],
    unshown=Unshown.BINARY,
    old_mode="100644",
    new_mode="100755",
    old_blob="2f0c7ea",
    new_blob="b2a5f3c",
)
OTHER_ROWS = [hunk(3, 3, "+")]
# An anchor on what the review holds, and the same one with its lines gone: making one writes how it stands
# anew, and which of the two it is made from shows it
QUOTE = ["def walk():", "    run()"]
ANCHOR = line_anchor("src/moved.py", 11, 12, side=LineSide.OLD, quote=QUOTE)
OUTDATED_ANCHOR = line_anchor("src/moved.py", 11, 12, side=LineSide.OLD, quote=QUOTE, standing=LineStanding.LINES_GONE)
# An anchor on what a chapter of the story says of itself, and the same one marked outdated
CHAPTER_DOUBT = ChapterBlock(chapter="ch-1", text=ChapterText.DOUBT)
STORY_ANCHOR = story_anchor(CHAPTER_DOUBT, quote=["Whether a cancelled reply still closes it."])
OUTDATED_STORY_ANCHOR = story_anchor(CHAPTER_DOUBT, quote=STORY_ANCHOR.quote, outdated=True)
SAID = SaidInPanel(
    said_id="message-1",
    message_id="message-1",
    author=TurnAuthor.READER,
    body="Is the store closed on every path?",
    at=1_760_000_000_000,
    images=["image-1"],
    threads=["thread-1"],
    files=[NamedFile(path="src/moved.py", held_by_base=True)],
    taken_back_at=None,
    taken_at=None,
)
# When the message above is taken back, forty seconds after it was said
TAKEN_BACK_AT = 1_760_000_040_000
# What the agent has of a thread nothing was said in after its opening, and the thread handed it again with a reply,
# settled
HANDED = ThreadAsHanded(
    severity=CommentSeverity.QUESTION,
    opening=SaidAsHanded(author=TurnAuthor.READER, body="Is the store closed?", images=["image-1"]),
    turns=[],
    round=1,
    resolved=False,
)
HANDED_AGAIN = ThreadDraft(
    thread_id="thread-1",
    anchor=ANCHOR,
    severity=CommentSeverity.QUESTION,
    body="Is the store closed?",
    images=["image-1"],
    turns=[TurnDraft(turn_id="turn-1", author=TurnAuthor.READER, body="On every path?", images=[], round=1)],
    raised_by=TurnAuthor.READER,
    resolved=True,
)
STEP = Step(file="src/moved.py", lines=LineSpan(first=11, last=12), reason="The store closes before the reply is sent.")
CHAPTER = Chapter[Step](
    id="ch-1",
    title="The store closes",
    why="Both changes are about when the store closes.",
    doubt="Whether a cancelled reply still closes it.",
    steps=[STEP],
)
STORY = canvas_story()
# How a reader reads, with nothing left as a new reader gets it, and how far they were shown around
SETTINGS = ReaderSettings(
    theme=Theme.DARK,
    diff_layout=DiffLayout.SPLIT,
    ignore_whitespace=True,
    blame_every_file=True,
    sound_on_replies=True,
    story_writing=StoryWriting.AS_THE_REVIEW_OPENS,
    rule_choices={"builtin/python/pass-through": RuleChoice.OFF},
)
GUIDE = GuideState(seen_release="1.5.0", story_introduced=True, feedback_introduced=True)
# A field the review refused, named under the part of the request it came in
FIELD = FieldRefusal(loc=("body", "chapters", 0, "title"), msg="says nothing")
LEFT_OUT = LeftOut(piece=FILE, changed_lines=2)
TOLD_STEP = STEP.told(FILE)
TOLD_CHAPTER = CHAPTER.told([TOLD_STEP])
TOLD_STORY = STORY.told([TOLD_CHAPTER], [LEFT_OUT])
# Each followed onto a later take: the step moved down, showing other rows, and marked; nothing left out there
FOLLOWED_STEP = TOLD_STEP.followed(
    StepNow(
        lines=LineSpan(first=14, last=15), side=LineSide.NEW, piece=FILE.showing(OTHER_ROWS), changed_since_told=True
    )
)
FOLLOWED_CHAPTER = TOLD_CHAPTER.followed([FOLLOWED_STEP])
# A story asked for and not yet taken, and one an agent took: stopping one writes only that it was stopped,
# and which of the two it is made from shows that when it was taken is still said
ASKED_AT = 1_760_000_000_000
TAKEN_AT = 1_760_000_004_000
ASKING = StoryAsking(asked_at=ASKED_AT, taken_at=None, stopped=False)
TAKEN_ASKING = StoryAsking(asked_at=ASKED_AT, taken_at=TAKEN_AT, stopped=False)
# A round sent and waiting in the agent's inbox, which an agent takes a few seconds later
ROUND_SENT = RoundInPanel(
    said_id="round-1",
    number=2,
    summary="Names first.",
    at=ASKED_AT,
    threads=[],
    finding_count=2,
    taken_at=None,
    ended=None,
)
# A story kept as it was told, in the first round, and a round's work that moved the code on under it
KEPT_STORY = KeptStory(told=TOLD_STORY, told_on="a tree written down", round=1, moved_on=None)
# A check held, with everything a report may say: a summary, and a place it failed, with why
CHECK_HELD = CheckReport(
    name="pytest",
    status=CheckStatus.FAILED,
    summary="1 failed",
    failures=[CheckFailure(path="tests/test_a.py", line=3, what="test_rename", why="AssertionError")],
).stamped(round_number=2, at=TAKEN_AT, tree="a-tree", paths_in_base=frozenset({"tests/test_a.py"}))
MOVED_ON = CodeMovedOn(round=2, left_out=None)
# Names the tree's filter found, more than it lists, and the take they were found in
FOUND = FoundSoFar(
    names=[NameDefined(name="read_all", defined_as=DefinitionKind.FUNCTION, path="src/read.py", line=3, column=4)],
    more=2,
    complete=False,
)
TAKE_FOUND_IN = 4
# What a built-in rule found in a content, the same at a path, and as a finding of the take
HIT = RuleHit(
    rule="builtin/python/nested-function",
    line=2,
    column=8,
    words="inner",
    message="`inner` is defined inside another function",
)
DETECTION = HIT.at("src/outer.py")
PYTHON = RuleLanguage(id="python", name="Python")
NESTED = Rule(
    id="builtin/python/nested-function",
    language=PYTHON,
    title="Function inside a function",
    catches="A helper defined in the body of another function",
    by_default=RuleChoice.SEND,
)
BUILTIN_RULES_RUN = SourceRules(source=RuleSource(id="builtin", name="Built in"), rules=[NESTED])
FOUND_IN_TAKE = TakeFindings(
    take=2,
    reading=FindingsReading.READ,
    findings=[Declared(detection=DETECTION, rule=NESTED).found("0a1b2c3d4e5f6a7b-0")],
    failed=["fake"],
)
# What the review keeps of a finding, with everything it may keep: chosen, called not useful, sent
FINDING_KEPT = FindingKept(choice=FindingChoice.SEND, not_useful=True, sent_in_round=1)
# A commit that changed some lines, as git wrote what it did to them, and the same read into hunks
LINES_CHANGE_WRITTEN = LinesChangeWritten(
    commit=Commit(sha="0a1b2c3d", author="Test", at=ASKED_AT, summary="rework the middle"),
    body="The middle read two ways.",
    diff="diff --git a/src/app.py b/src/app.py\n",
)
MADE = [
    MadeFrom(what="a piece of a file", source=FILE, made=FILE.showing(OTHER_ROWS), replaced={"hunks"}),
    MadeFrom(
        what="a file too large to show", source=FILE, made=FILE.unshown_for(Unshown.TOO_LARGE), replaced={"unshown"}
    ),
    MadeFrom(
        what="an anchor quoting its lines",
        source=OUTDATED_ANCHOR,
        made=OUTDATED_ANCHOR.quoting(["def run():"]),
        replaced={"quote", "standing"},
    ),
    MadeFrom(
        what="an anchor found again",
        source=OUTDATED_ANCHOR,
        made=OUTDATED_ANCHOR.current_at(14, 15),
        replaced={"start_line", "end_line", "standing"},
    ),
    MadeFrom(what="an anchor that lost its lines", source=ANCHOR, made=ANCHOR.lost_its_lines(), replaced={"standing"}),
    MadeFrom(what="an anchor that lost its file", source=ANCHOR, made=ANCHOR.lost_its_file(), replaced={"standing"}),
    MadeFrom(
        what="an anchor quoting the story's words",
        source=OUTDATED_STORY_ANCHOR,
        made=OUTDATED_STORY_ANCHOR.quoting("Whether the store closes."),
        replaced={"quote", "outdated"},
    ),
    MadeFrom(
        what="an anchor on the story's words found again",
        source=OUTDATED_STORY_ANCHOR,
        made=OUTDATED_STORY_ANCHOR.current_at(OverviewBlock(text=OverviewText.DOUBT)),
        replaced={"block", "outdated"},
    ),
    MadeFrom(
        what="an anchor on the story's words lost", source=STORY_ANCHOR, made=STORY_ANCHOR.lost(), replaced={"outdated"}
    ),
    MadeFrom(what="a message taken back", source=SAID, made=SAID.withdrawn(TAKEN_BACK_AT), replaced={"taken_back_at"}),
    MadeFrom(
        what="what the agent has of a thread, handed it again",
        source=HANDED,
        made=HANDED.grown_by(HANDED_AGAIN),
        replaced={"turns", "resolved"},
    ),
    MadeFrom(
        what="a refused field named as it was sent", source=FIELD, made=FIELD.without_request_part(), replaced={"loc"}
    ),
    MadeFrom(
        what="a reader's settings with one choice changed",
        source=SETTINGS,
        made=SettingsChange(theme=Theme.LIGHT).applied_to(SETTINGS),
        replaced={"theme"},
    ),
    MadeFrom(
        what="a reader's settings with what a rule's findings do chosen",
        source=SETTINGS,
        made=SETTINGS.with_rule_chosen("builtin/python/nested-function", RuleChoice.SHOW),
        replaced={"rule_choices"},
    ),
    MadeFrom(
        what="what a reader was shown, with a later release",
        source=GUIDE,
        made=GuideChange(seen_release="1.6.0").applied_to(GUIDE),
        replaced={"seen_release"},
    ),
    MadeFrom(
        what="what a reader was shown, with Story to be introduced again",
        source=GUIDE,
        made=GuideChange(story_introduced=False).applied_to(GUIDE),
        replaced={"story_introduced"},
    ),
    MadeFrom(
        what="what a reader was shown, with Send feedback to be introduced again",
        source=GUIDE,
        made=GuideChange(feedback_introduced=False).applied_to(GUIDE),
        replaced={"feedback_introduced"},
    ),
    MadeFrom(what="a step told", source=STEP, made=TOLD_STEP, replaced={"piece"}),
    MadeFrom(
        what="a step followed",
        source=TOLD_STEP,
        made=FOLLOWED_STEP,
        replaced={"piece", "now"},
    ),
    MadeFrom(what="a chapter told", source=CHAPTER, made=TOLD_CHAPTER, replaced={"steps"}),
    MadeFrom(what="a chapter followed", source=TOLD_CHAPTER, made=FOLLOWED_CHAPTER, replaced={"steps"}),
    MadeFrom(what="a story told", source=STORY, made=TOLD_STORY, replaced={"chapters", "left_out"}),
    MadeFrom(
        what="a story followed",
        source=TOLD_STORY,
        made=TOLD_STORY.followed([FOLLOWED_CHAPTER], []),
        replaced={"chapters", "left_out"},
    ),
    MadeFrom(
        what="a story's asking taken by an agent", source=ASKING, made=ASKING.taken(TAKEN_AT), replaced={"taken_at"}
    ),
    MadeFrom(
        what="a story's asking stopped by the reader",
        source=TAKEN_ASKING,
        made=TAKEN_ASKING.stopped_by_the_reader(),
        replaced={"stopped"},
    ),
    MadeFrom(
        what="a round taken by an agent", source=ROUND_SENT, made=ROUND_SENT.taken(TAKEN_AT), replaced={"taken_at"}
    ),
    MadeFrom(
        what="a round the agent answered",
        source=ROUND_SENT,
        made=ROUND_SENT.ended_as(RoundEnd.ANSWERED),
        replaced={"ended"},
    ),
    MadeFrom(what="a message taken by an agent", source=SAID, made=SAID.taken(TAKEN_AT), replaced={"taken_at"}),
    MadeFrom(
        what="a story kept, as a later take found its code",
        source=KEPT_STORY,
        made=KEPT_STORY.as_found(MOVED_ON),
        replaced={"moved_on"},
    ),
    MadeFrom(
        what="a check measured against the working tree",
        source=CHECK_HELD,
        made=CHECK_HELD.measured({"a-tree": ["tests/test_a.py"]}),
        replaced={"changed_since"},
    ),
    MadeFrom(what="the names found, of a take", source=FOUND, made=FOUND.in_take(TAKE_FOUND_IN), replaced={"take"}),
    MadeFrom(what="a rule's hit, found in a file", source=HIT, made=DETECTION, replaced={"path"}),
    MadeFrom(
        what="a detection, as a finding of the take",
        source=DETECTION,
        made=Declared(detection=DETECTION, rule=NESTED).found("0a1b2c3d4e5f6a7b-0"),
        replaced={"fingerprint", "rule"},
    ),
    MadeFrom(
        what="the findings of a take, as a reader is shown them",
        source=FOUND_IN_TAKE,
        made=FOUND_IN_TAKE.shown({}, {}),
        replaced={"findings"},
    ),
    MadeFrom(
        what="a finding kept, as the reader chose whether it goes",
        source=FINDING_KEPT,
        made=FINDING_KEPT.chosen(FindingChoice.KEEP_BACK),
        replaced={"choice"},
    ),
    MadeFrom(
        what="a finding kept, as the reader called it not useful or took that back",
        source=FINDING_KEPT,
        made=FINDING_KEPT.called(not_useful=False),
        replaced={"not_useful"},
    ),
    MadeFrom(
        what="a finding kept, as sent with a round",
        source=FINDING_KEPT,
        made=FINDING_KEPT.sent_with(2),
        replaced={"sent_in_round"},
    ),
    MadeFrom(
        what="a finding, as a page is shown it by what the review keeps of it",
        source=FINDING_KEPT,
        made=FINDING_KEPT.shown(FOUND_IN_TAKE.findings[0], rule_sends=True),
        replaced={"finding", "choice", "goes", "rule_sends"},
    ),
    MadeFrom(
        what="a built-in rule, as written for a language",
        source=RuleWords(
            name="nested-function",
            title="Function inside a function",
            catches="A helper defined in the body of another function",
            by_default=RuleChoice.SHOW,
        ),
        made=RuleWords(
            name="nested-function",
            title="Function inside a function",
            catches="A helper defined in the body of another function",
            by_default=RuleChoice.SHOW,
        ).rule_for(PYTHON),
        replaced={"name", "id", "language"},
    ),
    MadeFrom(
        what="a source's rules for a language, as a reader's choices make them stand",
        source=BUILTIN_RULES_RUN,
        made=BUILTIN_RULES_RUN.standing_in(PYTHON, {}),
        replaced={"rules"},
    ),
    MadeFrom(
        what="a change of lines, its diff read",
        source=LINES_CHANGE_WRITTEN,
        made=LINES_CHANGE_WRITTEN.read(OTHER_ROWS),
        replaced={"diff", "hunks"},
    ),
]
EACH_MADE = pytest.mark.parametrize("model", MADE, ids=[model.what for model in MADE])


@EACH_MADE
def test_a_model_made_from_another_says_everything_the_other_said_but_what_was_replaced(model: MadeFrom) -> None:
    assert model.made.model_dump(exclude=model.replaced) == model.source.model_dump(exclude=model.replaced)


@EACH_MADE
def test_a_model_made_from_another_is_given_every_field_it_has(model: MadeFrom) -> None:
    """None is left to a default: a field the model gains later fails here until whoever makes one hands it on."""
    assert model.made.model_fields_set == set(type(model.made).model_fields)
