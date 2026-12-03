"""The findings of a take: what every detector found in its files, kept where the change added a line.

A detector says what it found on any line of a file; only a line the change
added is the agent's to change now. One place turns what each detector said
into the take's findings, so every detector is read alike and a fingerprint
is made one way.
"""

import asyncio
import hashlib
import time
from collections import Counter, defaultdict
from itertools import batched
from pathlib import Path

import structlog
from pydantic import BaseModel, ConfigDict

from claude_review.domain.findings import (
    Detection,
    DetectorFailedError,
    FileToDetect,
    Finding,
    FindingsReading,
    TakeFindings,
)
from claude_review.domain.interfaces import Detector, TreesRead
from claude_review.domain.models import DiffFile, LineType
from claude_review.services.code_names.timing import milliseconds_between

log = structlog.get_logger()

# How many files' contents are held at once, read and handed to the detectors as one batch: enough that a detector
# has work for all its processes, few enough that a large change is never held whole
FILES_READ_AT_ONCE = 128
# A fingerprint is its rule, its file as the base names it and its line's words, as GitHub knows an alert, so a
# finding is known again once lines above it moved or its own was re-indented
FINGERPRINT_DIGEST_BYTES = 8
# What stands between the parts a fingerprint is made of, which none of them holds, and before its ordinal
FINGERPRINT_PARTS_APART = "\0"
ORDINAL_APART = "-"


class DetectorSaid(BaseModel):
    """What one detector said of a batch of a take's files: what it found, or that it could say nothing."""

    model_config = ConfigDict(frozen=True)

    source: str
    detections: list[Detection]
    failed: bool


class Detected(BaseModel):
    """What the detectors found in a take's files, and the source of each that could say nothing of them."""

    model_config = ConfigDict(frozen=True)

    detections: list[Detection]
    failed: list[str]


class TakeDetection:
    """What the review's detectors find on the lines each take of one repository added."""

    def __init__(self, repository: TreesRead, root: Path, detectors: list[Detector]) -> None:
        self._repository = repository
        self._root = root
        self._detectors = detectors

    async def detect(self, take: int, tree: str, files: list[DiffFile]) -> TakeFindings:
        """The findings on the lines these files of a take added, in the order of the files and their lines, read.

        `tree` is what the take was written down as. A file whose name no
        thread may carry is passed over: no finding on it could be sent.

        Raises:
            GitError: if git cannot read the files.
        """
        started = time.perf_counter()
        added = {file.path: _texts_added(file) for file in files if file.commentable}
        with_added = [file for file in files if added.get(file.path)]
        detected = await self._detected(tree, [file.path for file in with_added])
        on_path: defaultdict[str, list[Detection]] = defaultdict(list)
        for found in detected.detections:
            on_path[found.path].append(found)
        findings = [
            finding for file in with_added for finding in _findings_in(file, added[file.path], on_path[file.path])
        ]
        log.info(
            "findings_detected",
            take=take,
            files=len(with_added),
            findings=len(findings),
            failed=detected.failed,
            detected_ms=milliseconds_between(started, time.perf_counter()),
        )
        return TakeFindings(take=take, reading=FindingsReading.READ, findings=findings, failed=detected.failed)

    async def _detected(self, tree: str, paths: list[str]) -> Detected:
        """What the detectors found in these files of the tree: one that failed on a batch is handed no other, and
        none of what it found is kept.

        Raises:
            GitError: if git cannot read the files.
        """
        at = await self._repository.blobs_at(self._root, tree, paths)
        # A file too large to read has no lines the review shows, and none a finding could stand on
        readable = [path for path in paths if path in at.object_ids]
        found: dict[str, list[Detection]] = {detector.source: [] for detector in self._detectors}
        failed: set[str] = set()
        for batch in batched(readable, FILES_READ_AT_ONCE, strict=False):
            object_ids = [at.object_ids[path] for path in batch]
            contents = await self._repository.blobs_read(self._root, object_ids)
            handed = [
                FileToDetect(path=path, object_id=object_id, content=content)
                for path, object_id, content in zip(batch, object_ids, contents, strict=True)
            ]
            working = [detector for detector in self._detectors if detector.source not in failed]
            for said in await asyncio.gather(*(_said_by(detector, handed) for detector in working)):
                if said.failed:
                    failed.add(said.source)
                found[said.source].extend(said.detections)
        return Detected(
            detections=[
                detection for source, detections in found.items() if source not in failed for detection in detections
            ],
            failed=sorted(failed),
        )


async def _said_by(detector: Detector, files: list[FileToDetect]) -> DetectorSaid:
    """What a detector said of a batch of files, or that it failed."""
    try:
        detections = await detector.detect(files)
    except DetectorFailedError as failure:
        log.warning("detector_failed", source=detector.source, reason=str(failure))
        return DetectorSaid(source=detector.source, detections=[], failed=True)
    return DetectorSaid(source=detector.source, detections=detections, failed=False)


def _texts_added(file: DiffFile) -> dict[int, str]:
    """The text of each line the change added to a file, by its number on the new side."""
    return {
        line.new_number: line.content
        for hunk in file.hunks
        for line in hunk.lines
        if line.kind is LineType.ADD and line.new_number is not None
    }


def _findings_in(file: DiffFile, added: dict[int, str], detections: list[Detection]) -> list[Finding]:
    """What was found on the lines the change added to a file, in the order of its lines, each fingerprinted: findings
    alike are counted apart in that order."""
    on_added = sorted(
        (detection for detection in detections if detection.line in added),
        key=lambda detection: (detection.line, detection.rule),
    )
    met: Counter[str] = Counter()
    findings = []
    for detection in on_added:
        alike = _line_hash(detection.rule, file.path_before, added[detection.line])
        findings.append(detection.found(fingerprint=f"{alike}{ORDINAL_APART}{met[alike]}"))
        met[alike] += 1
    return findings


def _line_hash(rule: str, path_before: str, line_text: str) -> str:
    """What a finding is known by wherever its line moves: its rule, its file as the base names it, its line's words."""
    digest = hashlib.blake2b(digest_size=FINGERPRINT_DIGEST_BYTES)
    digest.update(FINGERPRINT_PARTS_APART.join((rule, path_before, line_text.strip())).encode())
    return digest.hexdigest()
