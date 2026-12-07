"""Functional requirement tests for the built-in detector: what each of its rules catches and passes, in each language.

The rules read a file's syntax tree, so a word in a comment, a string or a
component's markup is never code they find anything in. A file of no
language the review reads is passed over, and so is one whose parse runs
too long, while the others are still read.
"""

from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures.process import BrokenProcessPool

import pytest
from pydantic import BaseModel, ConfigDict

from claude_review.domain.findings import Detection, DetectorFailedError, FileToDetect
from claude_review.services.code_names import reading
from claude_review.services.findings.builtin.detector import BuiltinDetector
from tests.without_git import PARSED_IN_TESTS, held_object_id

NESTED_FUNCTION = "builtin/python/nested-function"
SHORT_NAME = "builtin/python/short-name"

# No time at all for a parse, which gives up any parse long enough for tree-sitter to ask its time, whatever the
# machine's speed: it asks every so many steps, and a file of a few hundred lines takes that many
NO_PARSE_SECONDS = 0
PADDING_LINES = 300
LONG_ENOUGH_TO_ASK = b"def big():\n    def hidden():\n        pass\n" + b"    # pad\n" * PADDING_LINES


class Example(BaseModel):
    """A file a rule reads, and the lines it should find something on."""

    model_config = ConfigDict(frozen=True)

    path: str
    content: bytes
    lines: list[int]


NESTED_FUNCTIONS = {
    "python: a function in a function": Example(
        path="src/render.py", content=b"def render():\n    def tidy():\n        pass\n    return tidy\n", lines=[2]
    ),
    "python: an async function in a method": Example(
        path="src/runner.py",
        content=b"class Runner:\n    def run(self):\n        async def step():\n            pass\n",
        lines=[3],
    ),
    "python: a decorated function in a function, at its name": Example(
        path="src/cached.py", content=b"def load():\n    @cache\n    def fetch():\n        pass\n", lines=[3]
    ),
    "python: a function in a branch of a function": Example(
        path="src/branch.py",
        content=b"def choose(flag):\n    if flag:\n        def pick():\n            pass\n",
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
        path="src/string.py", content=b'def quote():\n    """def quoted(): pass"""\n', lines=[]
    ),
    "typescript: a function declared in a function": Example(
        path="src/draw.ts", content=b"function draw() {\n  function measure() {}\n}\n", lines=[2]
    ),
    "typescript: an arrow function of statements named in an arrow function": Example(
        path="src/arrow.ts",
        content=b"const count = () => {\n  const add = () => {\n    return 1;\n  };\n};\n",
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
        path="src/walk.ts", content=b"function tree() {\n  function* walk() {}\n}\n", lines=[2]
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
        path="src/parse.js", content=b"function parse() {\n  const token = function () {};\n}\n", lines=[2]
    ),
    "tsx: an arrow function named in a function": Example(
        path="src/list.tsx",
        content=b"function list() {\n  const row = () => {\n    return <b />;\n  };\n}\n",
        lines=[2],
    ),
    "svelte: a function in a function of the script": Example(
        path="src/Shown.svelte",
        content=b'<script lang="ts">\n  function shown() {\n    function label() {}\n  }\n</script>\n\n<p>{shown()}</p>\n',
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


SHORT_NAMES = {
    "python: a variable": Example(path="src/count.py", content=b"def count():\n    n = 1\n    return n\n", lines=[2]),
    "python: a parameter, and a lambda's": Example(
        path="src/scale.py",
        content=b"def scale(k: float):\n    return sorted(items, key=lambda v: v * k)\n",
        lines=[1, 2],
    ),
    "python: a class": Example(path="src/short.py", content=b"class Ab:\n    pass\n", lines=[1]),
    "python: a method, found once": Example(
        path="src/box.py", content=b"class Box:\n    def fx(self):\n        pass\n", lines=[2]
    ),
    "python: a loop's target, a comprehension's, a with's and an except's": Example(
        path="src/loops.py",
        content=(
            b"def walk():\n    for i in items:\n        pass\n    names = [n for n in items]\n"
            b"    with open(path) as f:\n        pass\n    try:\n        pass\n    except OSError as e:\n        pass\n"
        ),
        lines=[2, 4, 5, 9],
    ),
    "python: a private name of two letters": Example(path="src/hidden.py", content=b"_ab = 1\n", lines=[1]),
    "python: a field of self": Example(
        path="src/point.py", content=b"class Point:\n    def __init__(self):\n        self.x = 0\n", lines=[3]
    ),
    "python: a name of three characters passes": Example(path="src/row.py", content=b"row = 1\n", lines=[]),
    "python: a word a name is made of passes, in any case": Example(
        path="src/fine.py", content=b"ID = 1\nok = ID\n", lines=[]
    ),
    "python: a private word passes": Example(path="src/private.py", content=b"_id = 1\n", lines=[]),
    "python: the throwaway passes": Example(path="src/thrown.py", content=b"first, _ = pair\n", lines=[]),
    "python: an import's short name passes": Example(path="src/imported.py", content=b"import numpy as np\n", lines=[]),
    "python: a short name used, not defined, passes": Example(
        path="src/used.py", content=b"def total():\n    return np.sum(xs)\n", lines=[]
    ),
    "python: a short name in a string passes": Example(
        path="src/said.py", content=b'def said():\n    return "n = 1"\n', lines=[]
    ),
    "typescript: a variable and a parameter": Example(
        path="src/width.ts", content=b"function width(w: number) {\n  const px = w * 2;\n}\n", lines=[1, 2]
    ),
    "typescript: a function written as a value, found once": Example(
        path="src/fx.ts", content=b"const fx = () => 1;\n", lines=[1]
    ),
    "typescript: a loop's target and a catch's": Example(
        path="src/each.ts",
        content=b"for (const i of items) {}\ntry {\n  run();\n} catch (e) {}\n",
        lines=[1, 4],
    ),
    "typescript: a loop's target destructured": Example(
        path="src/pairs.ts", content=b"for (const [k, total] of pairs) {}\n", lines=[1]
    ),
    "javascript: a name destructured": Example(
        path="src/pick.js", content=b"const { a, total } = picked;\n", lines=[1]
    ),
    "svelte: a variable of the script, and none in the markup": Example(
        path="src/Count.svelte",
        content=b'<script lang="ts">\n  let n = $state(0);\n</script>\n\n<p>{n}</p>\n',
        lines=[2],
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

    found = {
        name: [detection.line for detection in await detector.detect([file_of(example)])]
        for name, example in NESTED_FUNCTIONS.items()
    }

    assert found == {name: example.lines for name, example in NESTED_FUNCTIONS.items()}


async def test_a_function_defined_inside_another_is_said_by_its_rule_and_its_name() -> None:
    example = NESTED_FUNCTIONS["python: a function in a function"]

    detected = await BuiltinDetector(PARSED_IN_TESTS).detect([file_of(example)])

    assert detected == [
        Detection(
            rule=NESTED_FUNCTION,
            path=example.path,
            line=2,
            column=8,
            words="tidy",
            message="`tidy` is defined inside another function",
        )
    ]


async def test_a_name_too_short_to_say_what_it_holds_is_found_where_it_is_defined_in_each_language() -> None:
    detector = BuiltinDetector(PARSED_IN_TESTS)

    found = {
        name: [detection.line for detection in await detector.detect([file_of(example)])]
        for name, example in SHORT_NAMES.items()
    }

    assert found == {name: example.lines for name, example in SHORT_NAMES.items()}


async def test_a_short_name_is_said_by_its_rule_and_the_name() -> None:
    example = SHORT_NAMES["python: a variable"]

    detected = await BuiltinDetector(PARSED_IN_TESTS).detect([file_of(example)])

    assert detected == [
        Detection(
            rule=SHORT_NAME,
            path=example.path,
            line=2,
            column=4,
            words="n",
            message="`n` is too short to say what it holds",
        )
    ]


async def test_what_is_found_in_a_file_is_said_by_the_rule_written_for_its_language() -> None:
    """A rule is written for one language: JavaScript, TypeScript and a Svelte component's scripts are one."""
    examples = [
        NESTED_FUNCTIONS["python: a function in a function"],
        NESTED_FUNCTIONS["typescript: a function declared in a function"],
        NESTED_FUNCTIONS["svelte: a function in a function of the script"],
        SHORT_NAMES["javascript: a name destructured"],
    ]

    detected = await BuiltinDetector(PARSED_IN_TESTS).detect([file_of(example) for example in examples])

    assert [(detection.path, detection.rule) for detection in detected] == [
        ("src/render.py", "builtin/python/nested-function"),
        ("src/draw.ts", "builtin/script/nested-function"),
        ("src/Shown.svelte", "builtin/script/nested-function"),
        ("src/pick.js", "builtin/script/short-name"),
    ]


async def test_the_words_a_rule_finds_are_placed_in_characters_as_the_page_counts_them() -> None:
    """A character of two bytes before them is one column."""
    script = Example(
        path="src/outer.js",
        content='function outer() { const said = "éé"; function inner() {} }\n'.encode(),
        lines=[1],
    )

    [detected] = await BuiltinDetector(PARSED_IN_TESTS).detect([file_of(script)])

    assert (detected.column, detected.words) == (47, "inner")


async def test_a_file_whose_parse_runs_too_long_yields_nothing_and_the_others_are_still_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reading, "LONGEST_PARSE_SECONDS", NO_PARSE_SECONDS)
    example = NESTED_FUNCTIONS["python: a function in a function"]
    given_up = FileToDetect(path="src/big.py", object_id=held_object_id(LONG_ENOUGH_TO_ASK), content=LONG_ENOUGH_TO_ASK)

    detected = await BuiltinDetector(PARSED_IN_TESTS).detect([given_up, file_of(example)])

    assert [(detection.path, detection.line) for detection in detected] == [(example.path, 2)]


async def test_the_detector_fails_when_the_processes_it_parses_in_died() -> None:
    example = NESTED_FUNCTIONS["python: a function in a function"]

    with pytest.raises(DetectorFailedError):
        await BuiltinDetector(PoolThatDied()).detect([file_of(example)])
