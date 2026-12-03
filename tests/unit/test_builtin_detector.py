"""Functional requirement tests for the built-in detector: what each of its rules catches and passes, in each language.

The rules read a file's syntax tree, so a word in a comment, a string or a
component's markup is never code they find anything in. A file of no
language the review reads is passed over.
"""

from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures.process import BrokenProcessPool

import pytest
from pydantic import BaseModel, ConfigDict

from claude_review.domain.findings import Detection, DetectorFailedError, FileToDetect
from claude_review.services.findings.builtin.detector import BuiltinDetector
from tests.without_git import PARSED_IN_TESTS, held_object_id

NESTED_FUNCTION = "builtin/nested-function"


class Example(BaseModel):
    """A file a rule reads, and the lines it should find something on."""

    model_config = ConfigDict(frozen=True)

    path: str
    content: bytes
    lines: list[int]


NESTED_FUNCTIONS = {
    "python: a function in a function": Example(
        path="src/outer.py", content=b"def outer():\n    def inner():\n        pass\n    return inner\n", lines=[2]
    ),
    "python: an async function in a method": Example(
        path="src/runner.py",
        content=b"class Runner:\n    def run(self):\n        async def step():\n            pass\n",
        lines=[3],
    ),
    "python: a decorated function in a function, at its name": Example(
        path="src/cached.py", content=b"def outer():\n    @cache\n    def inner():\n        pass\n", lines=[3]
    ),
    "python: a function in a branch of a function": Example(
        path="src/branch.py",
        content=b"def outer(flag):\n    if flag:\n        def inner():\n            pass\n",
        lines=[3],
    ),
    "python: a method passes": Example(
        path="src/method.py", content=b"class Runner:\n    def run(self):\n        pass\n", lines=[]
    ),
    "python: a method of a class made in a function passes": Example(
        path="src/made.py",
        content=b"def make():\n    class Made:\n        def run(self):\n            pass\n    return Made\n",
        lines=[],
    ),
    "python: a lambda handed to a call passes": Example(
        path="src/sorted.py",
        content=b"def names(items):\n    return sorted(items, key=lambda item: item.name)\n",
        lines=[],
    ),
    "python: functions of the module pass": Example(
        path="src/module.py", content=b"def first():\n    pass\n\n\ndef second():\n    pass\n", lines=[]
    ),
    "python: a function in a string passes": Example(
        path="src/string.py", content=b'def outer():\n    """def inner(): pass"""\n', lines=[]
    ),
    "typescript: a function declared in a function": Example(
        path="src/outer.ts", content=b"function outer() {\n  function inner() {}\n}\n", lines=[2]
    ),
    "typescript: an arrow function of statements named in an arrow function": Example(
        path="src/arrow.ts",
        content=b"const outer = () => {\n  const inner = () => {\n    return 1;\n  };\n};\n",
        lines=[2],
    ),
    "typescript: an arrow function of one expression, named to be handed on, passes": Example(
        path="src/handler.ts",
        content=(
            b"export function listen(drawing: HTMLElement) {\n"
            b"  const pressed = (press: MouseEvent) => follow(press);\n"
            b"  drawing.addEventListener('click', pressed);\n"
            b"  return () => drawing.removeEventListener('click', pressed);\n}\n"
        ),
        lines=[],
    ),
    "typescript: a function expression named in a method": Example(
        path="src/method.ts",
        content=b"class Runner {\n  run() {\n    const step = function () {};\n  }\n}\n",
        lines=[3],
    ),
    "typescript: a function declared in a callback": Example(
        path="src/callback.ts", content=b"items.forEach((item) => {\n  function show() {}\n});\n", lines=[2]
    ),
    "typescript: a generator declared in a function": Example(
        path="src/walk.ts", content=b"function outer() {\n  function* walk() {}\n}\n", lines=[2]
    ),
    "typescript: an arrow function handed to a call passes": Example(
        path="src/names.ts",
        content=b"export const names = () => {\n  return items.map((item) => item.name);\n};\n",
        lines=[],
    ),
    "typescript: a method and a field holding an arrow function pass": Example(
        path="src/runner.ts", content=b"class Runner {\n  run() {}\n  walk = () => {};\n}\n", lines=[]
    ),
    "typescript: a method of an object made in a function passes": Example(
        path="src/made.ts", content=b"export function make() {\n  return { run() {} };\n}\n", lines=[]
    ),
    "javascript: a function expression named in a function": Example(
        path="src/outer.js", content=b"function outer() {\n  const inner = function () {};\n}\n", lines=[2]
    ),
    "tsx: an arrow function named in a function": Example(
        path="src/outer.tsx",
        content=b"function outer() {\n  const inner = () => {\n    return <b />;\n  };\n}\n",
        lines=[2],
    ),
    "svelte: a function in a function of the script": Example(
        path="src/Shown.svelte",
        content=b'<script lang="ts">\n  function shown() {\n    function inner() {}\n  }\n</script>\n\n<p>{shown()}</p>\n',
        lines=[3],
    ),
    "svelte: functions at the top of the script and in the markup pass": Example(
        path="src/Button.svelte",
        content=(
            b'<script lang="ts">\n  function shown() {}\n  const onClick = () => {};\n</script>\n\n'
            b"<p>function outer() { function inner() {} }</p>\n<button onclick={onClick}>{shown()}</button>\n"
        ),
        lines=[],
    ),
    "a file of no language passes": Example(
        path="notes.md", content=b"def outer():\n    def inner():\n        pass\n", lines=[]
    ),
}


def file_of(example: Example) -> FileToDetect:
    return FileToDetect(path=example.path, object_id=held_object_id(example.content), content=example.content)


class PoolThatDied(ThreadPoolExecutor):
    """Processes that died under the detector: whatever is handed to them, the pool is broken."""

    def submit(self, fn: object, /, *args: object, **kwargs: object) -> Future[object]:
        raise BrokenProcessPool


async def test_a_function_defined_inside_another_is_found_at_its_name_in_each_language() -> None:
    detector = BuiltinDetector(PARSED_IN_TESTS)

    detected = await detector.detect([file_of(example) for example in NESTED_FUNCTIONS.values()])

    found = {
        name: [detection.line for detection in detected if detection.path == example.path]
        for name, example in NESTED_FUNCTIONS.items()
    }
    assert found == {name: example.lines for name, example in NESTED_FUNCTIONS.items()}


async def test_a_function_defined_inside_another_is_said_by_its_rule_and_its_name() -> None:
    example = NESTED_FUNCTIONS["python: a function in a function"]

    detected = await BuiltinDetector(PARSED_IN_TESTS).detect([file_of(example)])

    assert detected == [
        Detection(rule=NESTED_FUNCTION, path=example.path, line=2, message="`inner` is defined inside another function")
    ]


async def test_the_detector_fails_when_the_processes_it_parses_in_died() -> None:
    example = NESTED_FUNCTIONS["python: a function in a function"]

    with pytest.raises(DetectorFailedError):
        await BuiltinDetector(PoolThatDied()).detect([file_of(example)])
