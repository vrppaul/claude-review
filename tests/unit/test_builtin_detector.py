"""Functional requirement tests for the built-in detector: what each of its rules catches and passes, in each language.

The rules read a file's syntax tree, so a word in a comment, a string or a
component's markup is never code they find anything in. A file of no
language the review reads is passed over, and so is one whose parse runs
too long, while the others are still read.
"""

from collections import defaultdict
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


PASS_THROUGHS = {
    "python: a function returning another's call with its parameter": Example(
        path="src/load.py", content=b"def load(path):\n    return read(path)\n", lines=[1]
    ),
    "python: a method awaiting a call with its parameter": Example(
        path="src/store.py",
        content=b"class Store:\n    async def load(self, key):\n        return await fetch(key)\n",
        lines=[2],
    ),
    "python: a method handing its call to a part of self, as delegation, passes": Example(
        path="src/held.py",
        content=b"class Store:\n    async def load(self, key):\n        return await self._backend.load(key)\n",
        lines=[],
    ),
    "python: constants, a keyword and splats handed on after a docstring": Example(
        path="src/show.py",
        content=(
            b'def show(item, *rest, **named):\n    """Show it."""\n'
            b'    render(item, MODE, "plain", key=item, *rest, **named)\n'
        ),
        lines=[1],
    ),
    "python: a part of a parameter and a member of an enumeration": Example(
        path="src/title.py", content=b"def title(page):\n    return words(page.title, Kind.SHORT)\n", lines=[1]
    ),
    "python: a decorated function passes": Example(
        path="src/routes.py",
        content=b'@router.get("/rules")\ndef rules(review):\n    return review.rules()\n',
        lines=[],
    ),
    "python: work on what it was given passes": Example(
        path="src/double.py", content=b"def double(count):\n    return scale(count * 2)\n", lines=[]
    ),
    "python: a part of self handed on passes": Example(
        path="src/box.py",
        content=b"class Box:\n    def at(self, path):\n        return Detection(rule=self.rule, path=path)\n",
        lines=[],
    ),
    "python: a value it does not take passes": Example(
        path="src/held.py", content=b"def show():\n    return render(items)\n", lines=[]
    ),
    "python: two statements pass": Example(
        path="src/logged.py", content=b"def load(path):\n    log(path)\n    return read(path)\n", lines=[]
    ),
    "python: a string with a value in it passes": Example(
        path="src/greet.py", content=b'def greet(name):\n    return say(f"hello {name}")\n', lines=[]
    ),
    "python: a constructor handing its value to super": Example(
        path="src/child.py",
        content=b"class Child(Base):\n    def __init__(self, value):\n        super().__init__(value)\n",
        lines=[2],
    ),
    "python: a parameter's default handed on passes": Example(
        path="src/current.py", content=b"def load(path=current):\n    return read(current)\n", lines=[]
    ),
    "python: a call of what a call made passes": Example(
        path="src/made.py", content=b"def run(task):\n    return make()(task)\n", lines=[]
    ),
    "typescript: a function declared": Example(
        path="src/load.ts", content=b"function load(path: string) {\n  return read(path);\n}\n", lines=[1]
    ),
    "typescript: a named arrow function of one expression": Example(
        path="src/pressed.ts", content=b"const pressed = (press: MouseEvent) => follow(press);\n", lines=[1]
    ),
    "javascript: an arrow function of one bare parameter": Example(
        path="src/shown.js", content=b"const shown = item => show(item, KEY);\n", lines=[1]
    ),
    "typescript: a method calling with its parameter": Example(
        path="src/box.ts",
        content=b"class Box {\n  load(item: Item) {\n    return fetch(item);\n  }\n}\n",
        lines=[2],
    ),
    "typescript: a method handing its call to a part of this, as delegation, passes": Example(
        path="src/held.ts",
        content=b"class Box {\n  load(item: Item) {\n    return this.store.load(item);\n  }\n}\n",
        lines=[],
    ),
    "typescript: a constructor handing its value to super": Example(
        path="src/child.ts",
        content=b"class Child extends Base {\n  constructor(value: number) {\n    super(value);\n  }\n}\n",
        lines=[2],
    ),
    "typescript: a decorated method passes": Example(
        path="src/cached.ts",
        content=b"class Box {\n  @cached\n  load(item: Item) {\n    return fetch(item);\n  }\n}\n",
        lines=[],
    ),
    "typescript: a method decorated over a comment passes": Example(
        path="src/noted.ts",
        content=b"class Box {\n  @cached\n  // kept\n  load(item: Item) {\n    return fetch(item);\n  }\n}\n",
        lines=[],
    ),
    "typescript: a constructor declaring a field passes": Example(
        path="src/store.ts",
        content=(
            b"class Store extends Base {\n  constructor(private readonly backend: Backend) {\n    super(backend);\n"
            b"  }\n}\n"
        ),
        lines=[],
    ),
    "typescript: a part of this handed on passes": Example(
        path="src/save.ts", content=b"class Box {\n  save() {\n    return write(this.items);\n  }\n}\n", lines=[]
    ),
    "typescript: an arrow function handed to a call passes": Example(
        path="src/each.ts", content=b"items.map((item) => show(item));\n", lines=[]
    ),
    "typescript: a template with a value in it passes": Example(
        path="src/greet.ts",
        content=b"function greet(name: string) {\n  return say(`hi ${name}`);\n}\n",
        lines=[],
    ),
    "svelte: a function of the script passing its call on": Example(
        path="src/Shown.svelte",
        content=b'<script lang="ts">\n  function shown(item: Item) {\n    return label(item);\n  }\n</script>\n',
        lines=[2],
    ),
    "svelte: a handler of the script using its state passes": Example(
        path="src/Count.svelte",
        content=b'<script lang="ts">\n  let count = $state(0);\n  const pressed = () => add(count);\n</script>\n',
        lines=[],
    ),
}


NONE_GUARDS = {
    "python: a parameter of a union with None": Example(
        path="src/show.py",
        content=b"def show(path: str | None):\n    if path is None:\n        return\n    print(path)\n",
        lines=[1],
    ),
    "python: Optional, after a docstring, returned on with a value": Example(
        path="src/size.py",
        content=(
            b'def size(items: Optional[list]) -> int:\n    """How many."""\n    if items == None:\n'
            b"        return 0\n    return len(items)\n"
        ),
        lines=[1],
    ),
    "python: a default of None, checked by not": Example(
        path="src/tidy.py",
        content=b"def tidy(\n    name=None,\n):\n    if not name:\n        return []\n    clean(name)\n",
        lines=[2],
    ),
    "python: each of two, checked by or": Example(
        path="src/pair.py",
        content=(
            b"def pair(first: A | None, second: B | None = None):\n    if first is None or second is None:\n"
            b"        return\n    join(first, second)\n"
        ),
        lines=[1, 1],
    ),
    "python: one checked after a guard of another": Example(
        path="src/walk.py",
        content=(
            b"def walk(depth: int, node: Node | None):\n    if depth > LIMIT:\n        return\n"
            b"    if node is None:\n        return\n    visit(node)\n"
        ),
        lines=[1],
    ),
    "python: a method": Example(
        path="src/box.py",
        content=b"class Box:\n    def open(self, item: Item | None):\n        if item is None:\n            return\n",
        lines=[2],
    ),
    "python: unions with None first, in the middle, of two and of three": Example(
        path="src/unions.py",
        content=(
            b"def show(first: None | str, middle: str | None | bytes, both: None | str | bytes):\n"
            b"    if first is None or middle is None or both is None:\n        return\n"
        ),
        lines=[1, 1, 1],
    ),
    "python: typing.Optional": Example(
        path="src/typed.py",
        content=b"def show(path: typing.Optional[str]):\n    if path is None:\n        return\n",
        lines=[1],
    ),
    "python: Union with None": Example(
        path="src/union.py",
        content=b"def show(path: Union[str, None]):\n    if path is None:\n        return\n    print(path)\n",
        lines=[1],
    ),
    "python: a comment between two guards": Example(
        path="src/noted.py",
        content=(
            b"def show(path: str | None, key: str | None):\n    if path is None:\n        return\n"
            b"    # Nothing to show either\n    if key is None:\n        return\n"
        ),
        lines=[1, 1],
    ),
    "python: a decorated function passes": Example(
        path="src/route.py",
        content=b'@router.get("/rules")\ndef rules(query: str | None = None):\n    if query is None:\n        return []\n',
        lines=[],
    ),
    "python: is not None passes": Example(
        path="src/kept.py",
        content=b"def show(path: str | None):\n    if path is not None:\n        return\n    print(path)\n",
        lines=[],
    ),
    "python: a check with an else passes": Example(
        path="src/either.py",
        content=b"def show(path: str | None):\n    if path is None:\n        return\n    else:\n        print(path)\n",
        lines=[],
    ),
    "python: a check after work passes": Example(
        path="src/late.py",
        content=b"def show(path: str | None):\n    log(path)\n    if path is None:\n        return\n",
        lines=[],
    ),
    "python: a check with something else passes": Example(
        path="src/quiet.py",
        content=b"def show(path: str | None, quiet: bool):\n    if path is None or quiet:\n        return\n",
        lines=[],
    ),
    "python: a parameter that may not be None passes": Example(
        path="src/given.py", content=b"def show(path: str):\n    if not path:\n        return\n", lines=[]
    ),
    "python: a check that does more than return passes": Example(
        path="src/told.py",
        content=b'def show(path: str | None):\n    if path is None:\n        log("none")\n        return\n',
        lines=[],
    ),
}


NULL_GUARDS = {
    "typescript: a parameter of a union with null": Example(
        path="src/show.ts",
        content=b"function show(path: string | null) {\n  if (path === null) return;\n  print(path);\n}\n",
        lines=[1],
    ),
    "typescript: an optional parameter checked by negation, returned on with a value": Example(
        path="src/size.ts",
        content=(
            b"function size(items?: Item[]): number {\n  if (!items) {\n    return 0;\n  }\n  return items.length;\n}\n"
        ),
        lines=[1],
    ),
    "typescript: undefined and null, each checked loosely": Example(
        path="src/pair.ts",
        content=(
            b"const pair = (first: A | undefined, second: B | null) => {\n"
            b"  if (first == null || second == undefined) {\n    return;\n  }\n  join(first, second);\n};\n"
        ),
        lines=[1, 1],
    ),
    "javascript: a default of null": Example(
        path="src/tidy.js",
        content=b"function tidy(name = null) {\n  if (name === null) return [];\n  clean(name);\n}\n",
        lines=[1],
    ),
    "typescript: a method": Example(
        path="src/box.ts",
        content=b"class Box {\n  open(item: Item | null) {\n    if (item === null) return;\n    show(item);\n  }\n}\n",
        lines=[2],
    ),
    "svelte: a function of the script": Example(
        path="src/Shown.svelte",
        content=(
            b'<script lang="ts">\n  function shown(item?: Item) {\n    if (!item) return;\n    label(item);\n'
            b"  }\n</script>\n"
        ),
        lines=[2],
    ),
    "typescript: a union of four with null first, and one in parentheses": Example(
        path="src/first.ts",
        content=(
            b"function show(path: null | string | number | boolean, key: (string | null)) {\n"
            b"  if (path === null || key === null) return;\n  print(path);\n}\n"
        ),
        lines=[1, 1],
    ),
    "typescript: a comment between two guards": Example(
        path="src/noted.ts",
        content=(
            b"function show(path: string | null, key: string | null) {\n  if (path === null) return;\n"
            b"  // Nothing to show either\n  if (key === null) return;\n}\n"
        ),
        lines=[1, 1],
    ),
    "typescript: a decorated method passes": Example(
        path="src/cached.ts",
        content=b"class Box {\n  @cached\n  open(item: Item | null) {\n    if (item === null) return;\n  }\n}\n",
        lines=[],
    ),
    "typescript: not null passes": Example(
        path="src/kept.ts",
        content=b"function show(path: string | null) {\n  if (path !== null) return;\n  print(path);\n}\n",
        lines=[],
    ),
    "typescript: a check with an else passes": Example(
        path="src/either.ts",
        content=b"function show(path: string | null) {\n  if (path === null) return;\n  else print(path);\n}\n",
        lines=[],
    ),
    "typescript: a parameter that may not be null passes": Example(
        path="src/given.ts",
        content=b"function show(path: string) {\n  if (!path) return;\n  print(path);\n}\n",
        lines=[],
    ),
}


def file_of(example: Example) -> FileToDetect:
    return FileToDetect(path=example.path, object_id=held_object_id(example.content), content=example.content)


async def lines_found(examples: dict[str, Example], rule_name: str) -> dict[str, list[int]]:
    """The lines the rule of this own name, in whichever language, found in each example, whatever the others found."""
    detector = BuiltinDetector(PARSED_IN_TESTS)
    found: dict[str, list[int]] = {}
    for name, example in examples.items():
        by_rule_name: defaultdict[str, list[int]] = defaultdict(list)
        for detection in await detector.detect([file_of(example)]):
            [_, _, own_name] = detection.rule.split("/")
            by_rule_name[own_name].append(detection.line)
        found[name] = by_rule_name[rule_name]
    return found


class PoolThatDied(ThreadPoolExecutor):
    """Processes that died under the detector: whatever is handed to them, the pool is broken."""

    def submit(self, fn: object, /, *args: object, **kwargs: object) -> Future[object]:
        raise BrokenProcessPool


async def test_a_function_defined_inside_another_is_found_at_its_name_in_each_language() -> None:
    found = await lines_found(NESTED_FUNCTIONS, "nested-function")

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
    found = await lines_found(SHORT_NAMES, "short-name")

    assert found == {name: example.lines for name, example in SHORT_NAMES.items()}


async def test_a_function_that_only_passes_its_call_on_is_found_at_its_name_in_each_language() -> None:
    found = await lines_found(PASS_THROUGHS, "pass-through")

    assert found == {name: example.lines for name, example in PASS_THROUGHS.items()}


async def test_a_function_that_only_passes_its_call_on_is_said_by_its_rule_and_its_name() -> None:
    example = PASS_THROUGHS["python: a function returning another's call with its parameter"]

    detected = await BuiltinDetector(PARSED_IN_TESTS).detect([file_of(example)])

    assert detected == [
        Detection(
            rule="builtin/python/pass-through",
            path=example.path,
            line=1,
            column=4,
            words="load",
            message="`load` only passes its call on",
        )
    ]


async def test_a_parameter_that_may_be_none_only_to_be_returned_on_is_found_at_its_name_in_python() -> None:
    found = await lines_found(NONE_GUARDS, "none-guard")

    assert found == {name: example.lines for name, example in NONE_GUARDS.items()}


async def test_a_parameter_that_may_be_null_only_to_be_returned_on_is_found_at_its_name_in_scripts() -> None:
    found = await lines_found(NULL_GUARDS, "null-guard")

    assert found == {name: example.lines for name, example in NULL_GUARDS.items()}


async def test_a_parameter_that_may_be_none_only_to_be_returned_on_is_said_by_its_rule_and_its_name() -> None:
    example = NONE_GUARDS["python: a parameter of a union with None"]

    detected = await BuiltinDetector(PARSED_IN_TESTS).detect([file_of(example)])

    assert detected == [
        Detection(
            rule="builtin/python/none-guard",
            path=example.path,
            line=1,
            column=9,
            words="path",
            message="`path` may be None only for the function to return at once: let its callers check it",
        )
    ]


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
