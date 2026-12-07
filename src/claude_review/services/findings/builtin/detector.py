"""The review's own detector: the rules it brings, run behind the same seam as any detector added later."""

import asyncio
from concurrent.futures import Executor
from concurrent.futures.process import BrokenProcessPool
from itertools import batched
from typing import override

from claude_review.domain.findings import Detection, DetectorFailedError, FileToDetect
from claude_review.domain.interfaces import Detector
from claude_review.domain.rules import Rule, RuleSource
from claude_review.services.code_names.languages import code_files_of, extension_of
from claude_review.services.code_names.outlines import FILES_A_CHUNK
from claude_review.services.code_names.reading import ParseGivenUpError, read_code
from claude_review.services.findings.builtin.python import PYTHON_RULES
from claude_review.services.findings.builtin.script import SCRIPT_RULES
from claude_review.services.findings.builtin.syntax_rule import BUILTIN_SOURCE, RuleHit, SyntaxRule

# Every rule the detector runs, written for each language it brings rules for: a language is added by its module and
# its rules here
BUILTIN_RULES: list[SyntaxRule] = [*PYTHON_RULES, *SCRIPT_RULES]


class BuiltinDetector(Detector):
    """The rules the review brings, run on every file of a language it reads."""

    def __init__(self, executor: Executor) -> None:
        self._executor = executor
        # What the rules found in each content parsed, by its key (`_key_of`), for the review's life: what they find
        # follows from the content and its language alone, so a retake parses only the contents it changed
        self._hits: dict[str, list[RuleHit]] = {}

    @property
    @override
    def source(self) -> RuleSource:
        return BUILTIN_SOURCE

    @property
    @override
    def rules(self) -> list[Rule]:
        return [syntax_rule.rule for syntax_rule in BUILTIN_RULES]

    @override
    async def detect(self, files: list[FileToDetect]) -> list[Detection]:
        """Each content parsed once, in chunks, in the processes it is handed: a parse holds the interpreter.

        Raises:
            DetectorFailedError: if the processes it parses in died.
        """
        code = [file for file in files if code_files_of(file.path) is not None]
        unparsed = list({_key_of(file): file for file in code if _key_of(file) not in self._hits}.values())
        chunks = list(batched(unparsed, FILES_A_CHUNK, strict=False))
        loop = asyncio.get_running_loop()
        try:
            parsed = await asyncio.gather(
                *(loop.run_in_executor(self._executor, _hits_of, list(chunk)) for chunk in chunks)
            )
        except BrokenProcessPool as died:
            msg = "the processes the built-in rules are parsed in died"
            raise DetectorFailedError(msg) from died
        for chunk, hits in zip(chunks, parsed, strict=True):
            self._hits.update(zip([_key_of(file) for file in chunk], hits, strict=True))
        return [hit.at(file.path) for file in code for hit in self._hits[_key_of(file)]]


def _key_of(file: FileToDetect) -> str:
    """What the rules' hits in a file are held by: its content, read as its path's language reads it."""
    return f"{file.object_id}{extension_of(file.path)}"


def _hits_of(files: list[FileToDetect]) -> list[list[RuleHit]]:
    """What every rule finds in each file, in the order given: run in a process of the pool."""
    return [_hits_in(file) for file in files]


def _hits_in(file: FileToDetect) -> list[RuleHit]:
    """What every rule finds in one file, in the order of its lines; nothing where its parse was given up, which is
    held as its hits, so its content is not parsed again while the review lasts."""
    try:
        code = read_code(file.path, file.content)
    except ParseGivenUpError:
        return []
    if code is None:
        return []
    return sorted((hit for rule in BUILTIN_RULES for hit in rule.hits(code)), key=lambda hit: hit.line)
