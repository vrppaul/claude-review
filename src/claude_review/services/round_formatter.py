"""A round written out for the agent: a heading, the reader's summary, then every thread.

What a thread is written against depends on what the agent has in front of
it. In a review of a diff or of files it has the files: a thread is headed
by its place, and carries the lines it was written against once they have
moved. In a review of a conversation it does not: a thread quotes what it
is on, with the lines around it. Each kind of review leads into its threads
its own way; the round around them is the same.
"""

from abc import ABC, abstractmethod
from typing import Self, assert_never, override

from claude_review.domain.findings import Finding
from claude_review.domain.models import (
    FIRST_ROUND,
    LineAnchor,
    ReviewMode,
    ReviewResult,
    StoryAnchor,
    Thread,
    says_nothing,
)
from claude_review.domain.rules import Rule
from claude_review.services.anchor_service import AnchorService
from claude_review.services.markdown_code import code_block, code_span
from claude_review.services.place_words import line_in_markdown, place_in_markdown
from claude_review.services.thread_markdown import blockquote, format_conversation, thread_tags

# What a round is headed as, by what the agent has in front of it
FILES_ROUND_TITLE = "Code Review Comments"
CONVERSATION_ROUND_TITLE = "Transcript Review"
# Markdown's marks for a round's heading, for each thread's, and for each rule's among the findings
ROUND_HEADING = "##"
THREAD_HEADING = "###"
RULE_HEADING = "####"
# What the findings a round sends are headed as, their rules named as Settings names them: on added lines
FINDINGS_TITLE = "Found by the rules on added lines"
# What sets an aside — a round's number, a thread's tags — apart from what it is said of
ASIDE = " — "
TAG_SEPARATOR = ", "
# Markdown's mark for words set apart, as a thread's tags are when no heading carries them
EMPHASIS = "_"
# Markdown's mark for an item of a list, as each place a rule was broken is
LIST_ITEM = "- "
# What a round is called after its title, once there has been more than one
ROUND_NUMBERED = "round {number}"
# What a thread whose lines have moved says above the lines it was written against
WRITTEN_AGAINST = "Written against these lines, which have since changed:"
# What ends a line of Markdown, and what ends a paragraph: an empty line after it
LINE_END = "\n"
PARAGRAPH_END = "\n\n"


class ThreadLead(ABC):
    """How a round leads into each thread, for one kind of review."""

    @property
    @abstractmethod
    def title(self) -> str:
        """What the round is headed as."""

    @abstractmethod
    def lead(self, thread: Thread, anchors: AnchorService) -> list[str]:
        """What comes before everything said in the thread."""


class PlaceLead(ThreadLead):
    """The agent has the files: name the place, and carry the old lines once they have moved.

    It does not have the story it told in front of it: a thread on the
    story's words always carries the words.
    """

    @property
    @override
    def title(self) -> str:
        return FILES_ROUND_TITLE

    @override
    def lead(self, thread: Thread, anchors: AnchorService) -> list[str]:
        tags = thread_tags(thread)
        tagged = f"{ASIDE}{TAG_SEPARATOR.join(tags)}" if tags else ""
        heading = f"{THREAD_HEADING} {place_in_markdown(thread.anchor)}{tagged}"
        match thread.anchor:
            case LineAnchor():
                return [heading, *_lines_moved(thread.anchor)]
            case StoryAnchor():
                return [heading, _words_quoted(thread.anchor)]
            case _:
                assert_never(thread.anchor)


class ExcerptLead(ThreadLead):
    """The agent does not have the conversation: quote what each thread is on, with the lines around it."""

    @property
    @override
    def title(self) -> str:
        return CONVERSATION_ROUND_TITLE

    @override
    def lead(self, thread: Thread, anchors: AnchorService) -> list[str]:
        excerpt = anchors.excerpt(thread.anchor)
        tags = thread_tags(thread)
        lead: list[str] = []
        if excerpt:
            lead.append(blockquote(excerpt))
        if tags:
            lead.append(f"{EMPHASIS}{TAG_SEPARATOR.join(tags)}{EMPHASIS}")
        return lead


# How each kind of review leads into its threads
LEADS: dict[ReviewMode, ThreadLead] = {
    ReviewMode.DIFF: PlaceLead(),
    ReviewMode.FILES: PlaceLead(),
    ReviewMode.TRANSCRIPT: ExcerptLead(),
}


class RoundFormatter:
    """Writes a round out as Markdown for whoever answers the review."""

    def __init__(self, lead: ThreadLead) -> None:
        self._lead = lead

    @classmethod
    def for_mode(cls, mode: ReviewMode) -> Self:
        """The formatter for one kind of review."""
        return cls(LEADS[mode])

    def format(
        self,
        threads: list[Thread],
        body: str | None,
        *,
        findings: list[Finding],
        round_number: int,
        anchors: AnchorService,
    ) -> ReviewResult:
        """The round as Markdown: the summary, when there is one, then the threads, and the findings it sends last.

        `anchors` are the take of the content the threads were written on.
        A summary of nothing but whitespace is no summary; a round with
        none of the three is empty, and says nothing.
        """
        summary = None if body is None or says_nothing(body) else body
        count = len(threads) + (1 if summary else 0)
        if count == 0 and not findings:
            return ReviewResult(markdown="", comment_count=0)

        parts = [self._heading(round_number) + LINE_END]
        if summary:
            parts.append(summary + LINE_END)
        parts.extend(self._thread(thread, anchors) for thread in threads)
        if findings:
            parts.append(_findings(findings))
        return ReviewResult(markdown=LINE_END.join(parts), comment_count=count)

    def _heading(self, round_number: int) -> str:
        """Name the round, once there has been more than one.

        A review sent in one go is just a review; numbering it would say
        there are others when there are not.
        """
        title = f"{ROUND_HEADING} {self._lead.title}"
        return title if round_number <= FIRST_ROUND else f"{title}{ASIDE}{ROUND_NUMBERED.format(number=round_number)}"

    def _thread(self, thread: Thread, anchors: AnchorService) -> str:
        return LINE_END.join([*self._lead.lead(thread, anchors), *format_conversation(thread)]) + LINE_END


def _findings(findings: list[Finding]) -> str:
    """The findings a round sends, under a heading of their own: each rule broken once, what it catches, then every
    place it was broken, each with what its detector said there."""
    by_rule: dict[Rule, list[Finding]] = {}
    for finding in findings:
        by_rule.setdefault(finding.rule, []).append(finding)
    rules = [_rule_broken(rule, broken) for rule, broken in by_rule.items()]
    return LINE_END.join([f"{THREAD_HEADING} {FINDINGS_TITLE}{LINE_END}", *rules])


def _rule_broken(rule: Rule, findings: list[Finding]) -> str:
    """One rule, what it catches, and each place its findings say it was broken."""
    places = [
        f"{LIST_ITEM}{line_in_markdown(finding.path, finding.line)}{ASIDE}{finding.message}" for finding in findings
    ]
    heading = f"{RULE_HEADING} {rule.title}{ASIDE}{code_span(rule.id)}"
    return LINE_END.join([heading + LINE_END, rule.catches + LINE_END, *places]) + LINE_END


def _lines_moved(anchor: LineAnchor) -> list[str]:
    """The lines a comment was written against, fenced so that no line of them closes the fence, once they have moved.

    Once the diff has been retaken those lines may be gone, and a file and a
    line number then point at whatever moved into their place. A thread kept
    from before quotes were kept has none to carry.
    """
    if not (anchor.outdated and anchor.quote):
        return []
    return [f"{WRITTEN_AGAINST}{PARAGRAPH_END}{code_block(anchor.quote)}{LINE_END}"]


def _words_quoted(anchor: StoryAnchor) -> str:
    """The words of the story a comment is on, as a blockquote."""
    return blockquote([line for words in anchor.quote for line in words.splitlines()])
