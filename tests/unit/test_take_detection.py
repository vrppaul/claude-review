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
from claude_review.services.findings.take_detection import TakeDetection
from tests.helpers import added_line, context_line, diff_file, removed_line
from tests.without_git import TreesHeld

ROOT = Path("/repository-read-from-trees")
TAKE_TREE = "take-tree"
THE_TAKE = 2
RULE = "fake/helper-inside"
OTHER_RULE = "other/short-name"
PATH = "src/outer.py"
TRIMMED = "src/trimmed.py"
OUTER = "def outer():\n    def inner():\n        pass\n"


class DetectorOfTheTest(Detector):
    """A detector that says what the test told it of every file it is handed, and keeps the paths handed to it."""

    def __init__(self, source: str, said: list[Detection]) -> None:
        self._source = source
        self._said = said
        self.handed: list[str] = []

    @property
    @override
    def source(self) -> str:
        return self._source

    @override
    async def detect(self, files: list[FileToDetect]) -> list[Detection]:
        self.handed.extend(file.path for file in files)
        return self._said


class DetectorThatFails(DetectorOfTheTest):
    @override
    async def detect(self, files: list[FileToDetect]) -> list[Detection]:
        msg = "its process is gone"
        raise DetectorFailedError(msg)


def detection(line: int, *, rule: str = RULE, path: str = PATH) -> Detection:
    return Detection(rule=rule, path=path, line=line, message="a helper inside a function")


def detected_in(files: dict[str, str], detectors: list[Detector]) -> TakeDetection:
    trees = TreesHeld(
        {TAKE_TREE: FilesRead(contents={path: text.encode() for path, text in files.items()}, too_large=frozenset())}
    )
    return TakeDetection(trees, ROOT, detectors)


def outer_added_inner() -> DiffFile:
    """`outer` as the base held it, with `inner` added into it."""
    return diff_file(
        PATH,
        [context_line(1, 1, "def outer():"), added_line(2, "    def inner():"), added_line(3, "        pass")],
    )


async def test_only_what_stands_on_a_line_the_change_added_is_a_finding_of_the_take() -> None:
    """A file the change only took lines out of is never read: nothing found in it would stand on an added line."""
    detector = DetectorOfTheTest("fake", [detection(1), detection(2)])
    trimmed = diff_file(TRIMMED, [context_line(1, 1, "def kept():"), removed_line(2, "    gone()")])

    found = await detected_in({PATH: OUTER, TRIMMED: "def kept():\n"}, [detector]).detect(
        THE_TAKE, TAKE_TREE, [outer_added_inner(), trimmed]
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

    found = await detected_in({PATH: OUTER}, [failing, working]).detect(THE_TAKE, TAKE_TREE, [outer_added_inner()])

    assert ([finding.rule for finding in found.findings], found.failed) == ([OTHER_RULE], ["fake"])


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

    before = await detected_in({PATH: OUTER}, [detector]).detect(THE_TAKE, TAKE_TREE, [outer_added_inner()])
    after = await detected_in({PATH: f"import functools\n\n{OUTER}"}, [detector_after]).detect(
        THE_TAKE + 1, TAKE_TREE, [moved_down]
    )

    assert [finding.fingerprint for finding in after.findings] == [finding.fingerprint for finding in before.findings]


async def test_findings_of_one_rule_on_lines_alike_are_told_apart() -> None:
    detector = DetectorOfTheTest("fake", [detection(2), detection(3)])
    twice = diff_file(
        PATH, [context_line(1, 1, "def outer():"), added_line(2, "    def inner():"), added_line(3, "    def inner():")]
    )

    found = await detected_in({PATH: OUTER}, [detector]).detect(THE_TAKE, TAKE_TREE, [twice])

    assert len({finding.fingerprint for finding in found.findings}) == len(found.findings) == 2
