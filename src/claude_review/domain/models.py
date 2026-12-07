"""Domain models for claude-review."""

from enum import StrEnum, auto
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator

from claude_review.domain.exceptions import QuestionNotInThreadError
from claude_review.domain.rules import RuleChoice, RuleId


class ReviewMode(StrEnum):
    """What kind of content is being reviewed.

    DIFF  — git changes: two-column line numbers, add/delete styling.
    FILES — plain text files (plans, docs): single line numbers, no diff decoration.
    TRANSCRIPT — conversation messages: each message is a reviewable block.
    """

    DIFF = auto()
    FILES = auto()
    TRANSCRIPT = auto()


class LineType(StrEnum):
    """Type of a diff line."""

    CONTEXT = auto()
    ADD = auto()
    DELETE = auto()


class LineSide(StrEnum):
    """Which version of the file a line belongs to.

    OLD — the version before the change; such a line is not in the working
    tree, so its number only makes sense against the original file.
    NEW — the version after the change. Files and transcript modes have no
    "before", so every line there is NEW.
    """

    OLD = auto()
    NEW = auto()


class FileStatus(StrEnum):
    """Status of a file in the diff."""

    MODIFIED = auto()
    ADDED = auto()
    DELETED = auto()
    RENAMED = auto()


# The number of a file's first line: every line the review names is counted from it
FIRST_LINE = 1


def runs_backwards(first_line: int, last_line: int) -> bool:
    """Whether lines named from one to another end before they start: lines no file has."""
    return last_line < first_line


class LineSpan(BaseModel):
    """Lines of a file as somebody names them, the first and the last both among them.

    Whether a file could have such lines — numbered from its first, running
    forwards — is for whoever is handed them to ask.
    """

    model_config = ConfigDict(frozen=True)

    first: int
    last: int

    def holds_any(self, lines: frozenset[int]) -> bool:
        """Whether any of these lines is among the span's."""
        # Whichever is fewer is walked: the span's own lines, or those given
        if self.last - self.first < len(lines):
            return not lines.isdisjoint(range(self.first, self.last + 1))
        return any(self.first <= line <= self.last for line in lines)


def says_nothing(text: str) -> bool:
    """Whether a text says nothing: it is empty, or blanks alone."""
    return not text.strip()


class DiffLine(BaseModel):
    """A single line in a diff hunk."""

    kind: LineType
    old_number: int | None = None
    new_number: int | None = None
    content: str


# The header of a hunk git wrote none for: one the review put together
# itself, where no header is drawn
NO_HUNK_HEADER = ""


class DiffHunk(BaseModel):
    """A contiguous block of changes in a file."""

    header: str
    # The number of each side's first line in the hunk. A side with no lines
    # in it starts where its first line would be: the line after the one
    # before the hunk, the first for a file with none.
    old_start: int
    new_start: int
    lines: list[DiffLine]


class LinesTouched(BaseModel):
    """The lines a change touched in a file: those it added, numbered on the new side, and removed, on the old."""

    model_config = ConfigDict(frozen=True)

    added: frozenset[int]
    removed: frozenset[int]

    def touched(self, new_spans: list[LineSpan], old_spans: list[LineSpan]) -> bool:
        """Whether the change touched something that stands on these spans now and stood on those before it."""
        return any(span.holds_any(self.added) for span in new_spans) or any(
            span.holds_any(self.removed) for span in old_spans
        )


class Unshown(StrEnum):
    """Why a file shows none of its lines: one whose content changed, or one of the take the reader opens.

    BINARY — its content is not text.
    TOO_LARGE — it is larger than the review reads line by line
    (`LARGEST_FILE_SHOWN_BYTES`), on either side where it changed: whether it
    is text is never asked.
    """

    BINARY = auto()
    TOO_LARGE = auto()


class DiffFile(BaseModel):
    """A file that has been changed.

    A file can change without producing hunks: binary content has no lines to
    show, nor has a file too large to read, and a permission change touches no
    line at all. The extra fields let the UI say which of those happened
    instead of showing an empty panel.
    """

    path: str
    # Where the file was before it moved; None unless it was renamed
    old_path: str | None = None
    status: FileStatus
    hunks: list[DiffHunk]
    # Why none of its lines are shown though its content changed; None when they are
    unshown: Unshown | None = None
    # The file's mode before and after, when it changed: its permissions, or
    # its type, as when a file became a link (git's mode 120000)
    old_mode: str | None = None
    new_mode: str | None = None
    # The id of what the file holds on each side, as the object store keeps it: what a side is read whole by; a
    # submodule's is the commit it stands at. None on a side the file is not on, on both of a file moved or whose
    # mode changed with its content the same, which git names no id for, and in a review of no repository
    old_blob: str | None = None
    new_blob: str | None = None

    @property
    def commentable(self) -> bool:
        """Whether a thread may hang on the file: whether its path is one a thread may name."""
        return thread_may_name(self.path)

    def showing(self, hunks: list[DiffHunk]) -> DiffFile:
        """The file showing these rows in place of its own: a piece of it, read as the file is.

        Everything else said of the file is said of the piece: where it was,
        that its mode changed, that some of it is not shown, what it holds.
        """
        return DiffFile(
            path=self.path,
            old_path=self.old_path,
            status=self.status,
            hunks=hunks,
            unshown=self.unshown,
            old_mode=self.old_mode,
            new_mode=self.new_mode,
            old_blob=self.old_blob,
            new_blob=self.new_blob,
        )

    def lines_touched(self) -> LinesTouched:
        """The lines the change touched in the file, read off its hunks: added on the new side, removed on the old."""
        lines = [line for hunk in self.hunks for line in hunk.lines]
        return LinesTouched(
            added=frozenset(
                line.new_number for line in lines if line.kind is LineType.ADD and line.new_number is not None
            ),
            removed=frozenset(
                line.old_number for line in lines if line.kind is LineType.DELETE and line.old_number is not None
            ),
        )

    @property
    def path_before(self) -> str:
        """Where the file stood before the change: where it moved from, if it moved."""
        return self.old_path or self.path

    def unshown_for(self, reason: Unshown) -> DiffFile:
        """The file, with another reason why none of its lines are shown."""
        return DiffFile(
            path=self.path,
            old_path=self.old_path,
            status=self.status,
            hunks=self.hunks,
            unshown=reason,
            old_mode=self.old_mode,
            new_mode=self.new_mode,
            old_blob=self.old_blob,
            new_blob=self.new_blob,
        )


def path_before_in(files: list[DiffFile], path: str) -> str:
    """Where a file stood before the change: where it moved from, if these files of a diff say it moved."""
    return next((file.path_before for file in files if file.path == path), path)


class FileOfTake(BaseModel):
    """A text file of the take on screen, read whole: what a reader opens of it, and a new-side thread is read in."""

    path: str
    # Every line a context line on the new side, numbered as the diff numbers it
    hunk: DiffHunk

    @property
    def commentable(self) -> bool:
        """Whether a thread may hang on the file: whether its path is one a thread may name."""
        return thread_may_name(self.path)


class UnshownFileOfTake(BaseModel):
    """A file of the take on screen the review reads no lines of, and why: what a reader opens of such a file."""

    path: str
    unshown: Unshown

    @property
    def commentable(self) -> bool:
        """Whether its path is one a thread may name, as is said of every file drawn."""
        return thread_may_name(self.path)


# What a reader opens of a file of the take: its lines, or why it shows none
type OpenedFileOfTake = FileOfTake | UnshownFileOfTake


class FileWindow(BaseModel):
    """A run of lines of a file of the take, from the line it starts at, and how many lines the file has."""

    start: int
    lines: list[str]
    total: int


class CommentSeverity(StrEnum):
    """How the reader means a comment to be taken.

    NOTE — an observation; act on it if you agree.
    QUESTION — asking, not asserting; answer before changing anything.
    BLOCKER — this has to change before the work is done.
    """

    NOTE = auto()
    QUESTION = auto()
    BLOCKER = auto()


class TurnAuthor(StrEnum):
    """Who wrote a turn in a thread.

    READER — the person reviewing.
    AUTHOR — whoever wrote the change and answers for it.
    """

    READER = auto()
    AUTHOR = auto()


class AnchorKind(StrEnum):
    """What a thread can hang on.

    LINE — lines of one side of a file of the take.
    STORY — a block of the words of the story told of the change.
    """

    LINE = auto()
    STORY = auto()


# The longest id a request may name — a thread, a question, a message, an
# image, a base — and the longest a story's chapter may go by
MAX_ID_LENGTH = 200

# What an id may hold: letters, digits, dots, dashes and underscores, and
# nothing else, so that it stays one word wherever it is written
SAFE_ID = r"^[A-Za-z0-9._-]+$"

# A chapter of a story, by the id a thread on it names it by
ChapterId = Annotated[str, Field(min_length=1, max_length=MAX_ID_LENGTH, pattern=SAFE_ID)]

# The rule a chapter's id is held to, for an id the review reads in a story rather than in an anchor
CHAPTER_IDS: TypeAdapter[ChapterId] = TypeAdapter(ChapterId)
# That rule in words, as a story refused for an id says it and the help of `story` does too
CHAPTER_ID_RULE = (
    f"A chapter's id is letters, digits, dots, dashes and underscores, {MAX_ID_LENGTH} at most:"
    " a thread on what the chapter says names it by its id"
)


# What a file path a thread may name, or the agent may say, holds: no control
# character. A newline in one would let a filename write its own heading in
# the review — a whole fabricated section, blocker and all, in what the agent
# reads — and a tab or an escape has no place in a heading or a chip either.
# Git quotes such names and the parser faithfully decodes them, so the diff
# still shows such a file; it only takes no thread (`thread_may_name`).
SAFE_PATH = r"^[^\x00-\x1f\x7f]+$"

# The longest path a file system here hands out
MAX_PATH_LENGTH = 4096

# A content's id as git writes it in full, in SHA-1 or SHA-256: never a revision, a path or anything else git
# would find a content by
BLOB_ID = r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$"

# A file as the review names it: one line, never markup
FilePath = Annotated[str, Field(min_length=1, max_length=MAX_PATH_LENGTH, pattern=SAFE_PATH)]

# The rule a file path is held to, for a path the review is handed rather than sent
FILE_PATHS: TypeAdapter[FilePath] = TypeAdapter(FilePath)


def thread_may_name(path: str) -> bool:
    """Whether a thread may hang on a file of this path: whether the path is one a thread may name.

    Git hands out names no thread can carry — a tab, a newline, an escape
    in them — and such a file is still shown, but only to be read: one
    thread on it would have its whole round refused.
    """
    try:
        FILE_PATHS.validate_python(path)
    except ValidationError:
        return False
    return True


# A moment, in milliseconds since the epoch: the one unit the review says
# every time in, so the browser reads them all the same way
EpochMillis = Annotated[int, Field(ge=0)]

# The most lines an anchor keeps of what it was written against
MAX_QUOTE_LINES = 200

# The most lines one read of the lines a hunk left out hands back
MAX_WINDOW_LINES = 2000

# The largest file whose lines the diff shows. Nobody reads a longer one line
# by line — it is a log, a bundle, a dump — and one 50 MB log, read whole,
# took a review half a minute and more than a gigabyte to show. A lock file is
# well under it, and its few changed lines still show.
LARGEST_FILE_SHOWN_BYTES = 4 * 1024 * 1024


class AnchorBase(BaseModel):
    """What every kind of anchor has, whatever it hangs on.

    Where it hangs goes stale as the work moves things; what it said when it
    was made is what finds its place again, and what says what the thread was
    about once that place is gone.
    """

    quote: list[str] = Field(max_length=MAX_QUOTE_LINES)


def check_line_span(start_line: int, end_line: int) -> None:
    """Refuse lines that run backwards, wherever an anchor is read.

    Raises:
        ValueError: if the span ends before it starts.
    """
    if runs_backwards(start_line, end_line):
        msg = "start_line must be <= end_line"
        raise ValueError(msg)


class LineStanding(StrEnum):
    """How a line anchor stands in what the review holds.

    The review holds its file where the diff holds it, or, on the new side,
    where the take holds it as text.

    ON_ITS_LINES — its lines stand where it says.
    LINES_GONE — the review holds its file, and its lines are not found there.
    FILE_GONE — the review holds no such file: not in the diff, nor, on the new side, as text in the take.
    """

    ON_ITS_LINES = auto()
    LINES_GONE = auto()
    FILE_GONE = auto()


class LineAnchor(AnchorBase):
    """Lines of one side of a file of the take: the old side as the diff holds it, the new as the file does."""

    kind: Literal[AnchorKind.LINE] = AnchorKind.LINE
    file: FilePath
    # Line numbers mean something only with their side: a hunk replacing a line has an old 42 and a new 42
    side: LineSide
    start_line: int = Field(ge=FIRST_LINE)
    end_line: int = Field(ge=FIRST_LINE)
    standing: LineStanding

    @model_validator(mode="after")
    def start_before_end(self) -> Self:
        check_line_span(self.start_line, self.end_line)
        return self

    @property
    def outdated(self) -> bool:
        """Whether what it was made on is gone from what the review holds, its lines or its whole file."""
        return self.standing is not LineStanding.ON_ITS_LINES

    def quoting(self, quote: list[str]) -> LineAnchor:
        """The anchor quoting these lines, read off what the review holds at its place: it is on its lines."""
        return LineAnchor(
            kind=self.kind,
            file=self.file,
            side=self.side,
            start_line=self.start_line,
            end_line=self.end_line,
            quote=quote,
            standing=LineStanding.ON_ITS_LINES,
        )

    def current_at(self, start_line: int, end_line: int) -> LineAnchor:
        """The anchor on these lines of what the review holds now: it is on its lines."""
        return LineAnchor(
            kind=self.kind,
            file=self.file,
            side=self.side,
            start_line=start_line,
            end_line=end_line,
            quote=self.quote,
            standing=LineStanding.ON_ITS_LINES,
        )

    def lost_its_lines(self) -> LineAnchor:
        """The anchor where it was, its lines not found in the file the review holds."""
        return LineAnchor(
            kind=self.kind,
            file=self.file,
            side=self.side,
            start_line=self.start_line,
            end_line=self.end_line,
            quote=self.quote,
            standing=LineStanding.LINES_GONE,
        )

    def lost_its_file(self) -> LineAnchor:
        """The anchor where it was, on a file the review does not hold on its side."""
        return LineAnchor(
            kind=self.kind,
            file=self.file,
            side=self.side,
            start_line=self.start_line,
            end_line=self.end_line,
            quote=self.quote,
            standing=LineStanding.FILE_GONE,
        )


class StoryBlockKind(StrEnum):
    """Which of the story's blocks of words a thread hangs on.

    OVERVIEW — one of the overview's three lines.
    ITEM — one thing a list of the overview holds.
    CHAPTER — what a chapter says of itself under its title.
    REASON — why a step's piece of the change is the way it is.
    """

    OVERVIEW = auto()
    ITEM = auto()
    CHAPTER = auto()
    REASON = auto()


class OverviewText(StrEnum):
    """The overview's three lines: what was asked, what was done, and what to doubt."""

    TASK = auto()
    DONE = auto()
    DOUBT = auto()


class OverviewList(StrEnum):
    """The overview's lists: decisions taken, ways turned down, and what was left for later."""

    DECISIONS = auto()
    TURNED_DOWN = auto()
    LATER = auto()


class ChapterText(StrEnum):
    """What a chapter says of itself under its title: why its changes belong together, and where to doubt them."""

    WHY = auto()
    DOUBT = auto()


# Where the first item of an overview's list stands: items are counted from it, as a list's places are
FIRST_ITEM = 0


class StoryPlace(BaseModel):
    """A block of a story's words, by its place in the story: made once, never changed, and a key a table is read by."""

    model_config = ConfigDict(frozen=True)


class OverviewBlock(StoryPlace):
    """One of the overview's three lines, by its name."""

    at: Literal[StoryBlockKind.OVERVIEW] = StoryBlockKind.OVERVIEW
    text: OverviewText


class ItemBlock(StoryPlace):
    """One thing a list of the overview holds, by where it stands in the list."""

    at: Literal[StoryBlockKind.ITEM] = StoryBlockKind.ITEM
    list: OverviewList
    item: int = Field(ge=FIRST_ITEM)


class ChapterBlock(StoryPlace):
    """What a chapter says of itself, the chapter by its id."""

    at: Literal[StoryBlockKind.CHAPTER] = StoryBlockKind.CHAPTER
    chapter: ChapterId
    text: ChapterText


class ReasonBlock(StoryPlace):
    """A step's reason, the step by its file and the first line it was told on: no two steps of a story share both."""

    at: Literal[StoryBlockKind.REASON] = StoryBlockKind.REASON
    file: FilePath
    # The first of the lines the step was told on, which a round's work moving its code never changes
    first_line: int = Field(ge=FIRST_LINE)


# A block of the story's words, told apart by `at`
type StoryBlock = Annotated[OverviewBlock | ItemBlock | ChapterBlock | ReasonBlock, Field(discriminator="at")]

# The most texts a story anchor quotes: a block's words are one text
STORY_QUOTE_TEXTS = 1


class StoryAnchor(AnchorBase):
    """A block of the words of the story told of the change.

    It quotes the block's words as they were when the thread was written: a
    story is replaced whole when it is told again, and the thread follows
    the words to wherever the new story says them.
    """

    kind: Literal[AnchorKind.STORY] = AnchorKind.STORY
    block: StoryBlock
    # The block's words, as one text; none while the review has not quoted them yet
    quote: list[str] = Field(max_length=STORY_QUOTE_TEXTS)
    # No block of the story the review holds says the words it quotes
    outdated: bool

    def quoting(self, words: str) -> StoryAnchor:
        """The anchor quoting the block's words, read off the story the review holds: it is not outdated."""
        return StoryAnchor(kind=self.kind, block=self.block, quote=[words], outdated=False)

    def current_at(self, block: StoryBlock) -> StoryAnchor:
        """The anchor on the block of the story the review holds now that says what it quotes: it is not outdated."""
        return StoryAnchor(kind=self.kind, block=block, quote=self.quote, outdated=False)

    def lost(self) -> StoryAnchor:
        """The anchor where it was, marked outdated: the story the review holds says what it quotes nowhere."""
        return StoryAnchor(kind=self.kind, block=self.block, quote=self.quote, outdated=True)


# Everything a thread can hang on, told apart by `kind`; `AnchorService`
# answers for each kind
type Anchor = Annotated[LineAnchor | StoryAnchor, Field(discriminator="kind")]

# The round every review opens on; rounds are counted from it
FIRST_ROUND = 1
# The take a review is made with, from what its opening read: every take
# after it is counted on from here. A review of a repository takes its diff
# again as it opens, so the first take its page reads is the one after.
FIRST_TAKE = 1


class Turn(BaseModel):
    """One thing said in a thread after the comment that opened it."""

    author: TurnAuthor
    body: str
    round: int = Field(ge=FIRST_ROUND)
    # Screenshots pasted with it, as files whoever answers can open
    images: list[Path]


class Thread(BaseModel):
    """A thread hanging on something the reader reads, and everything said in it.

    The comment that opened it stays in `body`, and everything said
    afterwards is a turn. Keeping the opening apart is not ceremony: it is
    what the anchor, the severity and the whole thread are about, and a
    review with nothing discussed is still only bodies.

    It carries the quoted lines as well as what was said, because the agent
    that answers may be reading it without the file in front of it.
    """

    thread_id: str
    anchor: Anchor
    severity: CommentSeverity
    body: str
    # Screenshots pasted with the comment that opened the thread
    images: list[Path]
    turns: list[Turn]
    # Who opened it. The author may point at a line too — "here I did it
    # differently from what you asked" belongs on the line, not in a
    # paragraph elsewhere. The reader then works with it as with their own,
    # but it is not theirs and is never drawn as if it were.
    raised_by: TurnAuthor
    # Settled, by the reader who opened it. Travels with the review, because
    # an agent reading a settled thread should not act on it again.
    resolved: bool


class SaidInDraft(BaseModel):
    """Something said in a thread the reader's page holds: words, and screenshots by the ids they are kept under."""

    body: str
    images: list[str]


class TurnDraft(SaidInDraft):
    """One turn of a thread, as the reader's page holds it."""

    # The id the page gave it, which is what a question asked in it names
    turn_id: str
    author: TurnAuthor
    round: int = Field(ge=FIRST_ROUND)


class ThreadDraft(SaidInDraft):
    """A thread as the reader's page holds it: unsent work, its screenshots not yet handed to anybody.

    Handed to the agent it becomes a `Thread`, its screenshots files the
    agent may open.
    """

    thread_id: str
    anchor: Anchor
    severity: CommentSeverity
    turns: list[TurnDraft]
    raised_by: TurnAuthor
    resolved: bool

    def part_asked(self, question_id: str) -> SaidInDraft:
        """What a question asks: the comment that opened the thread, or a turn the reader wrote in it.

        Raises:
            QuestionNotInThreadError: if it names neither.
        """
        if question_id == self.thread_id:
            return self
        for turn in self.turns:
            if turn.turn_id == question_id and turn.author == TurnAuthor.READER:
                return turn
        msg = f"{question_id} is not something the reader said in {self.thread_id}"
        raise QuestionNotInThreadError(msg)


class SaidAsHanded(BaseModel):
    """What opened a thread, as the agent has it: who said it, its words, and its screenshots by their ids."""

    model_config = ConfigDict(frozen=True)

    author: TurnAuthor
    body: str
    images: list[str]


class ThreadAsHanded(BaseModel):
    """What the agent has of a thread: how it was meant, what opened it, and each turn it was handed, in order.

    The agent reads a thread as it is handed it, and what it has stays so:
    the reader says more after it, and rewrites none of it. Whether the
    thread is settled is what the agent was told last: the reader may settle
    it, or open it again, after the agent had it, and that goes to it too.
    """

    model_config = ConfigDict(frozen=True)

    severity: CommentSeverity
    opening: SaidAsHanded
    turns: list[TurnDraft]
    # The round the agent first had the thread in, handed or raising it; it never moves
    round: int = Field(ge=FIRST_ROUND)
    # Whether the thread was settled when the agent was last handed it
    resolved: bool

    def kept_in(self, thread: ThreadDraft) -> bool:
        """Whether a thread the page holds still says everything the agent has of it, as the agent has it."""
        now = {turn.turn_id: turn for turn in thread.turns}
        opening = SaidAsHanded(author=thread.raised_by, body=thread.body, images=thread.images)
        return (
            thread.severity == self.severity
            and opening == self.opening
            and all(now.get(turn.turn_id) == turn for turn in self.turns)
        )

    def grown_by(self, thread: ThreadDraft) -> ThreadAsHanded:
        """What the agent has once handed the thread again: what it had, as it had it, each turn said since, and
        whether it is settled now."""
        had = {turn.turn_id for turn in self.turns}
        return ThreadAsHanded(
            severity=self.severity,
            opening=self.opening,
            turns=[*self.turns, *(turn for turn in thread.turns if turn.turn_id not in had)],
            round=self.round,
            resolved=thread.resolved,
        )


class ReviewResult(BaseModel):
    """Formatted review output."""

    markdown: str
    comment_count: int


class ThreadQuestion(BaseModel):
    """Something the reader asked in one thread, with the whole thread around it."""

    # Which question in that thread. A thread can have more than one waiting
    # at a time, and an answer has to say which it belongs to.
    question_id: str
    # What is asked: the reader's last word in the thread, or the comment
    # that opened it
    body: str
    images: list[Path]
    # Everything said in the thread so far, the question included, so an
    # answer to the third question is not written as if it were the first
    thread: Thread


class PanelMessage(BaseModel):
    """Something the reader typed in the agent panel.

    A thread is about the lines it hangs on; this is about everything else — the plan,
    the tests, a file nobody commented on. It may still point at threads,
    and then it carries them, so the agent is not left guessing which lines
    "that one" meant.
    """

    message_id: str
    body: str
    threads: list[Thread]
    # Images the reader pasted, as files the agent can open
    images: list[Path]


class AgentStatus(BaseModel):
    """What the agent has said about itself.

    Nothing here can be measured from this side — the agent lives in another
    process — so every field starts empty and stays empty until it reports.
    A zero would read as a measurement, and it would be a lie.
    """

    model: str | None = None
    context: str | None = None
    # When it last reported, so the panel can say how old the numbers are
    # rather than presenting them as current
    at: EpochMillis | None = None


# The longest one branch of the work may be said in: a line, not a report
MAX_STEP_LENGTH = 200

# One branch of the work, as it is said
StepText = Annotated[str, Field(min_length=1, max_length=MAX_STEP_LENGTH)]


class ProgressStep(BaseModel):
    """One branch of the work: something being done, or something done."""

    text: StepText
    done: bool


class NamedFile(BaseModel):
    """A file the agent names, and whether the review's base holds it: what a page needs to take the reader there.

    Said of the base, never of a take: the base is pinned as the review
    opens, so the fact holds for as long as the review, as everything told
    to a page must. Where the change neither holds the file nor renamed it,
    the take holds it as the base does, and it is read alone.
    """

    model_config = ConfigDict(frozen=True)

    path: FilePath
    held_by_base: bool


class AgentWork(BaseModel):
    """What the agent is doing right now, whole: it replaces whatever was showing.

    The review alone decides when it ends — an empty report, the answer to
    the message it was for, that message taken back, or a new panel message
    — and says so, so every review on screen, and every one opened later,
    shows the same. A question in a thread does not end it: the agent may be
    working through a round, and answers the question beside it.
    """

    # Which message the work is for; None for work on the agent's own
    # account — a round being worked through, reviewers still reading
    message_id: str | None
    text: str
    files: list[NamedFile]
    steps: list[ProgressStep]
    # When it was reported, so a review reloaded later says how long it has gone on
    at: EpochMillis


class PanelCancel(BaseModel):
    """The reader withdrawing a panel message before it was answered.

    A request, not a kill: it goes onto the same queue as everything else,
    and whoever is working decides what to do about it.
    """

    message_id: str


class PanelKind(StrEnum):
    """What the panel holds.

    SAID — words: a message of the reader's, or the agent's.
    ROUND — a round the reader sent.
    """

    SAID = auto()
    ROUND = auto()


class SaidInPanel(BaseModel):
    """Words said in the panel, as the review holds them.

    A page keeps what it saw of the conversation in its draft; a page opened
    in another browser, or before anything was said, saw none of it, and the
    agent may be a different process by then and remembers nothing. The
    review heard both halves go past, so it is the one that can say what was
    already discussed — to a page as it was said, and to an agent in short.
    """

    model_config = ConfigDict(frozen=True)

    kind: Literal[PanelKind.SAID] = PanelKind.SAID
    # What every page knows it by: a message's own id, or the one the review
    # gave the agent's words, so a page that heard them draws them once
    said_id: str
    # The message it is, or the one the agent answers; None when the agent spoke first
    message_id: str | None
    author: TurnAuthor
    body: str
    at: EpochMillis
    # Screenshots pasted with a message, by the ids the review keeps them under
    images: list[str]
    # The threads a message points at, or a round carried, by their ids
    threads: list[str]
    # Files the agent's words name, a chip each
    files: list[NamedFile]
    # When the reader took the message back before it was answered; None while it stands
    taken_back_at: EpochMillis | None
    # When an agent took the reader's message from its inbox; None while it waits there, and for the agent's words
    taken_at: EpochMillis | None

    def withdrawn(self, at: EpochMillis) -> SaidInPanel:
        """The same thing said, marked as taken back by the reader at that moment."""
        return SaidInPanel(
            kind=self.kind,
            said_id=self.said_id,
            message_id=self.message_id,
            author=self.author,
            body=self.body,
            at=self.at,
            images=self.images,
            threads=self.threads,
            files=self.files,
            taken_back_at=at,
            taken_at=self.taken_at,
        )

    def taken(self, at: EpochMillis) -> SaidInPanel:
        """The reader's message, marked as taken by an agent at that moment."""
        return SaidInPanel(
            kind=self.kind,
            said_id=self.said_id,
            message_id=self.message_id,
            author=self.author,
            body=self.body,
            at=self.at,
            images=self.images,
            threads=self.threads,
            files=self.files,
            taken_back_at=self.taken_back_at,
            taken_at=at,
        )


class RoundEnd(StrEnum):
    """How a round's time with the agent ended.

    ANSWERED — the agent answered it under its id, as a message is answered.
    PASSED_OVER — the agent took a later round without answering it: an
    agent waits again only once it is done with what it was on.
    """

    ANSWERED = auto()
    PASSED_OVER = auto()


class RoundInPanel(BaseModel):
    """A round the reader sent, as the panel holds it: their turn, which the agent answers as it answers a message.

    The agent's answer names it by its id; until one does, or the agent takes
    a later round, the round is the agent's to work through.
    """

    model_config = ConfigDict(frozen=True)

    kind: Literal[PanelKind.ROUND] = PanelKind.ROUND
    said_id: str
    number: int = Field(ge=FIRST_ROUND)
    summary: str
    at: EpochMillis
    # The threads that went with it, by their ids
    threads: list[str]
    # How many of the rules' findings went with it
    finding_count: int = Field(ge=0)
    # When an agent took it from its inbox; None while it waits there
    taken_at: EpochMillis | None
    # How its time with the agent ended; None while the agent has it
    ended: RoundEnd | None

    def taken(self, at: EpochMillis) -> RoundInPanel:
        """The round, marked as taken by an agent at that moment."""
        return RoundInPanel(
            kind=self.kind,
            said_id=self.said_id,
            number=self.number,
            summary=self.summary,
            at=self.at,
            threads=self.threads,
            finding_count=self.finding_count,
            taken_at=at,
            ended=self.ended,
        )

    def ended_as(self, end: RoundEnd) -> RoundInPanel:
        """The round, its time with the agent ended so."""
        return RoundInPanel(
            kind=self.kind,
            said_id=self.said_id,
            number=self.number,
            summary=self.summary,
            at=self.at,
            threads=self.threads,
            finding_count=self.finding_count,
            taken_at=self.taken_at,
            ended=end,
        )


# Everything the panel holds, of either kind
type HeldInPanel = Annotated[SaidInPanel | RoundInPanel, Field(discriminator="kind")]


class PanelEntry(BaseModel):
    """One thing said in the panel, as an agent catching up reads it: its screenshots as files to open."""

    message_id: str | None
    author: TurnAuthor
    body: str
    at: EpochMillis
    # Screenshots the reader pasted; the agent says words only
    images: list[Path]


class RoundSubmission(BaseModel):
    """One round of a review, on its way to whoever answers it.

    A round is everything written since the last one was sent. The review
    does not end with it: the agent answers, changes what it changed, and
    the diff is retaken under the same threads.
    """

    number: int = Field(ge=FIRST_ROUND)
    # What the panel holds the round under, which the agent's answer names, as an answer names a message
    message_id: str
    markdown: str
    comment_count: int


class StaleStep(BaseModel):
    """A step of the story told whose code a round changed after it was told: its chapter, its file, its lines now."""

    model_config = ConfigDict(frozen=True)

    # The chapter that tells it, by its id
    chapter: str
    file: str
    # None where its code is not found in the change as it stands: no lines of it are the step's
    lines: LineSpan | None


class StoryWentStale(BaseModel):
    """What of the story the agent told a round moved the code on under, for it to tell the story again."""

    model_config = ConfigDict(frozen=True)

    # The round of the take that first found it so
    round: int = Field(ge=FIRST_ROUND)
    # The steps whose code changed since they were told
    steps: list[StaleStep]
    # How many lines the change added or removed that no step tells now
    left_out: int


class StoryRequested(BaseModel):
    """A story of the change asked for, as an agent is handed it.

    The story asked for is of the change the review holds, whole, so there
    is nothing to name. Where a story was told and a round moved the code on
    under it, the request says what went stale, as it stands when an agent
    takes the request: it is made only then.
    """

    model_config = ConfigDict(frozen=True)

    # None where no story is held: a first story
    stale: StoryWentStale | None


class StoryCancelled(BaseModel):
    """The reader stopping a story an agent had already taken the request for.

    A request, not a kill, as a panel message taken back is: whoever is
    writing the story decides what to do about it.
    """

    model_config = ConfigDict(frozen=True)


# Everything the reader hands over for the agent to pick up, in one queue so
# they are answered in the order they were sent
type SaidToTheAgent = ThreadQuestion | RoundSubmission | PanelMessage | PanelCancel | StoryCancelled
# Everything an agent's wait can be handed: what was said, and a story the
# review wants, which nobody says and which waits in no queue
type AgentEvent = SaidToTheAgent | StoryRequested


class ChangedSinceRound(BaseModel):
    """Which files changed since a round began, so they are read again rather than all of them."""

    model_config = ConfigDict(frozen=True)

    round: int = Field(ge=FIRST_ROUND)
    paths: list[str]


class PathState(BaseModel):
    """One path where the working tree differs from HEAD, as the disk has it now.

    Git says only that a path differs, and that stays true through every
    later edit of it; its size and modification time say when its content
    changed again, and whether it may be run when its mode did — which
    changes neither.
    """

    model_config = ConfigDict(frozen=True)

    path: str
    # None when nothing is on the disk at the path: it was deleted
    modified_ns: int | None
    size: int | None
    # Whether its owner may run it: of a file's mode, the one bit git keeps
    executable: bool | None


# The working tree as one taking of the diff left it
type TreeState = frozenset[PathState]


class FilesRead(BaseModel):
    """What a tree holds at the paths asked: each file read, by path, and those larger than the review reads, unread."""

    model_config = ConfigDict(frozen=True)

    contents: dict[str, bytes]
    # Larger than `LARGEST_FILE_SHOWN_BYTES`: nobody reads such a file line by line
    too_large: frozenset[str]


class BlobsAt(BaseModel):
    """What a tree holds at the paths asked, none of it read: the id of each file's content in the object store, by
    path, and those larger than the review reads, with none."""

    model_config = ConfigDict(frozen=True)

    # One content has one id, however many trees and paths hold it
    object_ids: dict[str, str]
    # Larger than `LARGEST_FILE_SHOWN_BYTES`: nobody reads such a file line by line
    too_large: frozenset[str]

    @property
    def paths(self) -> frozenset[str]:
        """The path of every file, read or too large to be."""
        return frozenset(self.object_ids) | self.too_large


class TreeSnapshot(BaseModel):
    """The working tree as one taking of the diff saw it.

    The work under review is uncommitted, so between two rounds there may be
    no commit at all — nothing to go back to unless a mark is left. Every
    time the diff is taken, the tree it showed is written as a git object
    and remembered here, which is what lets a later round be asked what has
    changed since.
    """

    round: int = Field(ge=FIRST_ROUND)
    tree: str
    at: EpochMillis


class GitRef(BaseModel):
    """A branch or a tag, and when whatever it points at was committed."""

    name: str
    at: EpochMillis


# The ref every repository with a commit has: against it, the uncommitted changes
HEAD = "HEAD"


class CheckoutKind(StrEnum):
    """What a repository's working tree has checked out: a branch, or a commit on none."""

    BRANCH = auto()
    COMMIT = auto()


class OnBranch(BaseModel):
    """A branch checked out, by its name: the branch the change is made on."""

    model_config = ConfigDict(frozen=True)

    at: Literal[CheckoutKind.BRANCH] = CheckoutKind.BRANCH
    branch: str


class OnCommit(BaseModel):
    """A commit checked out on no branch, by its id as short as git writes it and still names it alone."""

    model_config = ConfigDict(frozen=True)

    at: Literal[CheckoutKind.COMMIT] = CheckoutKind.COMMIT
    commit: str


# What a working tree has checked out, told apart by `at`
type Checkout = Annotated[OnBranch | OnCommit, Field(discriminator="at")]


class RepositoryAt(BaseModel):
    """Where a change under review is: the repository, by its name, and what its working tree has checked out."""

    model_config = ConfigDict(frozen=True)

    name: str
    checkout: Checkout


class InRepository(BaseModel):
    """A review of a change in a repository: where it is, which the header says in place of the tool's name."""

    model_config = ConfigDict(frozen=True)

    kind: Literal[ReviewMode.DIFF] = ReviewMode.DIFF
    repository: RepositoryAt


class OfFiles(BaseModel):
    """A review of files read once, each whole: in no repository, and called by their names."""

    model_config = ConfigDict(frozen=True)

    kind: Literal[ReviewMode.FILES] = ReviewMode.FILES


class OfConversation(BaseModel):
    """A review of a conversation Claude Code kept: in no repository, and called by its session."""

    model_config = ConfigDict(frozen=True)

    kind: Literal[ReviewMode.TRANSCRIPT] = ReviewMode.TRANSCRIPT


# Where the change under review is, one kind to each kind of review: so no review of files is in a
# repository, and no diff in none
type WhereTheChangeIs = Annotated[InRepository | OfFiles | OfConversation, Field(discriminator="kind")]


class ReviewKey(BaseModel):
    """The review's own base: what it was opened against, and the diff it keeps."""

    model_config = ConfigDict(frozen=True)


class RoundKey(BaseModel):
    """The tree one of the review's rounds began at."""

    model_config = ConfigDict(frozen=True)

    round: int = Field(ge=FIRST_ROUND)


class RefKey(BaseModel):
    """A branch or a tag the repository had all along."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1)


# What the working tree can be compared against: the review's own base, a
# round's, or a ref's
type VersionKey = ReviewKey | RoundKey | RefKey


class VersionOnOffer(BaseModel):
    """One base the working tree can be compared against, and what the reader would see against it."""

    model_config = ConfigDict(frozen=True)

    key: VersionKey
    # When it was made: a round when it began, a ref when it was committed
    at: EpochMillis | None
    # How many files differ from it, when git will say
    changed: int | None


class Theme(StrEnum):
    """How the review is coloured: as the system says, or always light or dark."""

    SYSTEM = auto()
    LIGHT = auto()
    DARK = auto()


class DiffLayout(StrEnum):
    """Whether a diff reads down one column or across two."""

    UNIFIED = auto()
    SPLIT = auto()


class StoryWriting(StrEnum):
    """When a review's story is written: each story spends the agent's tokens, so it is the reader who says.

    Asked first each time Story is pressed; at once when it is pressed; or
    as each review opens, so the story is ready by the time it is read.
    """

    ASK_FIRST = auto()
    WITHOUT_ASKING = auto()
    AS_THE_REVIEW_OPENS = auto()


class ReaderSettings(BaseModel):
    """How this reader reads a review, the same in every review on the machine.

    Each field holds what a reader who has never chosen gets.
    """

    theme: Theme = Theme.SYSTEM
    diff_layout: DiffLayout = DiffLayout.UNIFIED
    # Leave out changes that only alter whitespace
    ignore_whitespace: bool = False
    # Say beside every changed file's lines who changed each last, not only beside those the reader asks it of
    blame_every_file: bool = False
    # A tick when an answer arrives while the review is in a background tab
    sound_on_replies: bool = False
    story_writing: StoryWriting = StoryWriting.ASK_FIRST
    # What the findings of each rule the reader chose for do; a rule they never chose for does as it says itself. Each
    # is kept by the id the rule had when chosen, read as any text: a rule renamed or gone since leaves a choice nothing
    # reads, where one held to today's form of an id would leave the whole file unread
    rule_choices: dict[str, RuleChoice] = Field(default_factory=dict)

    def with_rule_chosen(self, rule: RuleId, choice: RuleChoice) -> ReaderSettings:
        """The settings with what a rule's findings do chosen anew, and every other choice as it was."""
        return ReaderSettings(
            theme=self.theme,
            diff_layout=self.diff_layout,
            ignore_whitespace=self.ignore_whitespace,
            blame_every_file=self.blame_every_file,
            sound_on_replies=self.sound_on_replies,
            story_writing=self.story_writing,
            rule_choices={**self.rule_choices, rule: choice},
        )


class GuideState(BaseModel):
    """What the review remembers of having shown this reader around."""

    # The release whose news the reader was last shown
    seen_release: str | None = None
    # Whether Story has been introduced to the reader: by its release news, at the switch, or by their trying it
    story_introduced: bool = False
    # Whether Send feedback has been introduced to the reader: under Help, or by their opening it
    feedback_introduced: bool = False
