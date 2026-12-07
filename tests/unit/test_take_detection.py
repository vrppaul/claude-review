"""Functional requirement tests for the findings of a take: what its detectors found, on the lines the change added.

The files are read from the tree the take was written down as, held in
memory by the test, and handed to detectors the test puts in place of the
review's own: each says what it found where, or fails.
"""

from pathlib import Path
from typing import override

from claude_review.domain.findings import Detection, DetectorFailedError, FileToDetect, FindingsReading
from claude_review.domain.interfaces import Detector
from claude_review.domain.models import DiffFile, FilesRead
from claude_review.domain.rules import Rule, RuleChoice, RuleLanguage, RuleSource
from claude_review.services.findings.take_detection import FILES_READ_AT_ONCE, TakeDetection
from tests.helpers import added_line, context_line, diff_file, removed_line
from tests.without_git import TreesHeld

ROOT = Path("/repository-read-from-trees")
TAKE_TREE = "take-tree"
THE_TAKE = 2
PYTHON = RuleLanguage(id="python", name="Python")
HELPER_INSIDE = Rule(
    source="fake",
    language=PYTHON,
    name="helper-inside",
    title="A rule of the test",
    catches="What the test says it finds",
    by_default=RuleChoice.SHOW,
)
SHORT_NAME = Rule(
    source="other",
    language=PYTHON,
    name="short-name",
    title="Another rule of the test",
    catches="What the test says it finds",
    by_default=RuleChoice.SHOW,
)
RULE = HELPER_INSIDE.id
OTHER_RULE = SHORT_NAME.id
PATH = "src/outer.py"
TRIMMED = "src/trimmed.py"
OUTER = "def outer():\n    def inner():\n        pass\n"
# What each source of the test runs: its own rules alone
OWN_RULES = {"fake": [HELPER_INSIDE], "other": [SHORT_NAME]}


class DetectorOfTheTest(Detector):
    """A detector that says what the test told it of every file it is handed, and keeps the paths handed to it."""

    def __init__(self, source: str, said: list[Detection]) -> None:
        self._source = RuleSource(id=source, name="A detector of the test")
        self._said = said
        self._declares = OWN_RULES[source]
        self.handed: list[str] = []

    @property
    @override
    def source(self) -> RuleSource:
        return self._source

    @property
    @override
    def rules(self) -> list[Rule]:
        return self._declares

    @override
    async def detect(self, files: list[FileToDetect]) -> list[Detection]:
        self.handed.extend(file.path for file in files)
        return self._said


class DetectorThatFails(DetectorOfTheTest):
    @override
    async def detect(self, files: list[FileToDetect]) -> list[Detection]:
        msg = "its process is gone"
        raise DetectorFailedError(msg)


class DetectorFailingOnItsSecondBatch(DetectorOfTheTest):
    """A detector that says what the test told it of its first batch of files, and fails on the next."""

    def __init__(self, source: str, said: list[Detection]) -> None:
        super().__init__(source, said)
        self._answers = [self._say, self._fail]
        self._batches = 0

    @override
    async def detect(self, files: list[FileToDetect]) -> list[Detection]:
        self._batches += 1
        return self._answers[self._batches - 1]()

    def _say(self) -> list[Detection]:
        return self._said

    def _fail(self) -> list[Detection]:
        msg = "its process died on the second batch"
        raise DetectorFailedError(msg)


def detection(line: int, *, rule: str = RULE, path: str = PATH) -> Detection:
    return Detection(rule=rule, path=path, line=line, column=8, words="inner", message="a helper inside a function")


def detected_in(files: dict[str, str], detectors: list[Detector]) -> TakeDetection:
    trees = TreesHeld(
        {TAKE_TREE: FilesRead(contents={path: text.encode() for path, text in files.items()}, too_large=frozenset())}
    )
    return TakeDetection(trees, ROOT, detectors)


def inner_added_to(path: str) -> DiffFile:
    """`outer` as the base held it at a path, with `inner` added into it."""
    return diff_file(
        path,
        [context_line(1, 1, "def outer():"), added_line(2, "    def inner():"), added_line(3, "        pass")],
    )


async def test_only_what_stands_on_a_line_the_change_added_is_a_finding_of_the_take() -> None:
    """A file the change only took lines out of is never read: nothing found in it would stand on an added line."""
    detector = DetectorOfTheTest("fake", [detection(1), detection(2)])
    trimmed = diff_file(TRIMMED, [context_line(1, 1, "def kept():"), removed_line(2, "    gone()")])

    found = await detected_in({PATH: OUTER, TRIMMED: "def kept():\n"}, [detector]).detect(
        THE_TAKE, TAKE_TREE, [inner_added_to(PATH), trimmed]
    )

    assert (found.take, found.reading, [(finding.path, finding.line) for finding in found.findings]) == (
        THE_TAKE,
        FindingsReading.READ,
        [(PATH, 2)],
    )
    assert detector.handed == [PATH]


async def test_a_detector_that_fails_leaves_the_others_findings_and_is_named_failed() -> None:
    working = DetectorOfTheTest("other", [detection(2, rule=OTHER_RULE)])
    failing = DetectorThatFails("fake", [detection(2)])

    found = await detected_in({PATH: OUTER}, [failing, working]).detect(THE_TAKE, TAKE_TREE, [inner_added_to(PATH)])

    assert ([finding.rule.id for finding in found.findings], found.failed) == ([OTHER_RULE], ["fake"])


async def test_a_finding_is_known_by_the_same_fingerprint_once_lines_were_added_above_it() -> None:
    detector = DetectorOfTheTest("fake", [detection(2)])
    moved_down = diff_file(
        PATH,
        [
            added_line(1, "import functools"),
            added_line(2, ""),
            context_line(1, 3, "def outer():"),
            added_line(4, "    def inner():"),
            added_line(5, "        pass"),
        ],
    )
    detector_after = DetectorOfTheTest("fake", [detection(4)])

    before = await detected_in({PATH: OUTER}, [detector]).detect(THE_TAKE, TAKE_TREE, [inner_added_to(PATH)])
    after = await detected_in({PATH: f"import functools\n\n{OUTER}"}, [detector_after]).detect(
        THE_TAKE + 1, TAKE_TREE, [moved_down]
    )

    assert [finding.fingerprint for finding in after.findings] == [finding.fingerprint for finding in before.findings]


async def test_a_finding_is_known_by_the_same_fingerprint_once_its_line_was_re_indented() -> None:
    detector = DetectorOfTheTest("fake", [detection(2)])
    under_a_branch = diff_file(
        PATH,
        [
            context_line(1, 1, "def outer():"),
            added_line(2, "    if ready:"),
            added_line(3, "        def inner():"),
            added_line(4, "            pass"),
        ],
    )
    detector_after = DetectorOfTheTest("fake", [detection(3)])

    before = await detected_in({PATH: OUTER}, [detector]).detect(THE_TAKE, TAKE_TREE, [inner_added_to(PATH)])
    after = await detected_in(
        {PATH: "def outer():\n    if ready:\n        def inner():\n            pass\n"}, [detector_after]
    ).detect(THE_TAKE + 1, TAKE_TREE, [under_a_branch])

    assert [finding.fingerprint for finding in after.findings] == [finding.fingerprint for finding in before.findings]


async def test_a_detector_that_fails_on_a_later_batch_keeps_none_of_what_it_found_before() -> None:
    """Its first batch's findings are dropped with the rest: what it said of a take is whole, or nothing."""
    detector = DetectorFailingOnItsSecondBatch("fake", [detection(2)])
    paths = [PATH, *(f"src/more_{number}.py" for number in range(FILES_READ_AT_ONCE))]

    found = await detected_in(dict.fromkeys(paths, OUTER), [detector]).detect(
        THE_TAKE, TAKE_TREE, [inner_added_to(path) for path in paths]
    )

    assert (found.findings, found.failed) == ([], ["fake"])


async def test_findings_of_one_rule_on_lines_alike_are_told_apart() -> None:
    detector = DetectorOfTheTest("fake", [detection(2), detection(3)])
    twice = diff_file(
        PATH, [context_line(1, 1, "def outer():"), added_line(2, "    def inner():"), added_line(3, "    def inner():")]
    )

    found = await detected_in({PATH: OUTER}, [detector]).detect(THE_TAKE, TAKE_TREE, [twice])

    assert len({finding.fingerprint for finding in found.findings}) == len(found.findings) == 2


async def test_what_a_detector_reports_of_a_rule_it_does_not_declare_is_no_finding() -> None:
    """Every finding is of a rule the review can list, and the reader choose for."""
    detector = DetectorOfTheTest("fake", [detection(2), detection(3, rule=OTHER_RULE)])

    found = await detected_in({PATH: OUTER}, [detector]).detect(THE_TAKE, TAKE_TREE, [inner_added_to(PATH)])

    assert [(finding.line, finding.rule) for finding in found.findings] == [(2, HELPER_INSIDE)]
