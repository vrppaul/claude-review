import asyncio
import contextlib
import itertools
import os
import re
import shutil
import tempfile
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import override

import structlog
from pydantic import BaseModel

from claude_review.domain.interfaces import GitError, ReviewedRepository, StagedTree
from claude_review.domain.line_history import BlameRun, Commit, FileBlame, LinesChangesWritten, LinesChangeWritten
from claude_review.domain.models import (
    BLOB_ID,
    HEAD,
    LARGEST_FILE_SHOWN_BYTES,
    BlobsAt,
    Checkout,
    DiffFile,
    FilesRead,
    FileStatus,
    GitRef,
    LineSpan,
    OnBranch,
    OnCommit,
)

log = structlog.get_logger()


# How long one git command may take: staging a large tree takes seconds, and
# a git that hangs must not hang the review with it
GIT_TIMEOUT = 30.0
# The most branches and tags the base picker offers: more would fill a menu
# nobody can read
REF_LIMIT = 50
# What `for-each-ref` says of each ref, a tab between each: its name, when it
# was made, the type of what it points at, and, for a tag, the type of what
# the tag was put on
REF_FIELDS = "%(refname:short)%09%(creatordate:unix)%09%(objecttype)%09%(*objecttype)"
REF_FIELD_SEPARATOR = "\t"
# The type of object a base has to be, itself or through a tag
COMMIT_TYPE = "commit"
# What a revision is followed by to name the commit it is, through any tag on the way
AS_COMMIT = "^{commit}"
# What an option begins with, which no revision a review reads against may
OPTION_MARK = "-"
# What git says HEAD points at: a ref, by its whole name, which a tag of a branch's name cannot shorten as
# `--short` would (`heads/main` beside a tag `main`), and which `branch --show-current` refuses outside the
# branches; and the commit it names, its id as short as still names it alone
HEAD_POINTS_AT = ["symbolic-ref", "--quiet", HEAD]
COMMIT_CHECKED_OUT = ["rev-parse", "--short", HEAD]
# What `symbolic-ref --quiet` exits with when HEAD points at no ref: a commit checked out on no branch
NO_REF = 1
# Where the branches' refs live: a ref there is said by its branch's plain name, any other whole, as git status does
BRANCHES = "refs/heads/"
# Git dates a ref in seconds, and the review says every time in milliseconds
MILLISECONDS_PER_SECOND = 1000
# Where the path starts in an entry of `git status --porcelain`
PORCELAIN_PATH_START = 3

# Settings every command runs with, whatever the reader's configuration says
PINNED_SETTINGS = (
    # A path outside plain ASCII keeps git's own quoting, which the parser decodes
    "core.quotePath=true",
    # A larger file is binary to the diff, which then reads none of it
    f"core.bigFileThreshold={LARGEST_FILE_SHOWN_BYTES}",
    # A file whose line endings the reader's autocrlf would convert is staged
    # anyway: core.safecrlf guards the reader's own index from a conversion
    # that cannot be undone, and the staging writes only one of its own,
    # thrown away after — refused, the review of such a tree could not open
    "core.safecrlf=false",
)
# How git is handed a setting on its command line, and the settings so handed
SETTING_OPTION = "-c"
GIT_SETTINGS = [argument for setting in PINNED_SETTINGS for argument in (SETTING_OPTION, setting)]

# What in the environment would point git elsewhere or change what it says,
# inherited from a git hook or the reader's shell: none is passed on, and a
# command sets the ones it means. They are what `git rev-parse
# --local-env-vars` lists, which say which repository, index, object store
# and settings git reads; and GIT_DIFF_OPTS, which beats --unified on the
# command line. A `safe.directory` handed down in GIT_CONFIG_PARAMETERS goes
# with the rest; one in the reader's own configuration still holds. What an
# option of every diff already overrides, as --no-ext-diff does an external
# diff tool, needs no place here.
FOREIGN_GIT_VARIABLES = frozenset(
    {
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_CONFIG",
        "GIT_CONFIG_PARAMETERS",
        "GIT_CONFIG_COUNT",
        "GIT_OBJECT_DIRECTORY",
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_IMPLICIT_WORK_TREE",
        "GIT_GRAFT_FILE",
        "GIT_INDEX_FILE",
        "GIT_NO_REPLACE_OBJECTS",
        "GIT_REPLACE_REF_BASE",
        "GIT_PREFIX",
        "GIT_SHALLOW_FILE",
        "GIT_COMMON_DIR",
        "GIT_DIFF_OPTS",
    }
)

# What a command asked twice a second sets: it takes no lock it can do
# without, so the agent's own `git add` never fails on `index.lock`
WITHOUT_OPTIONAL_LOCKS = {"GIT_OPTIONAL_LOCKS": "0"}
# What points one staging's commands at its own index and object store
INDEX_VARIABLE = "GIT_INDEX_FILE"
OBJECTS_VARIABLE = "GIT_OBJECT_DIRECTORY"

# How many lines of context a hunk carries: git's own default, so a change is
# shown with what is around it whatever the reader set; the page widens it on
# request
CONTEXT_LINES = 3

# How a diff is written, whatever the reader's configuration says. The parser
# reads one format: a diff tool of the reader's own, colours, other prefixes,
# paths relative to a subdirectory or another amount of context must not
# stand in for it. Nor may the reader's choices of what to show: a file is
# shown as it is stored, never as a converter of theirs renders it, whose
# lines would not be the file's; a copy as the new file it is, never as
# changes to the file it was copied from; a submodule as the commit it moved
# to, never as its log or its own files. What each side holds is named by its
# id in full, which reads it back whole.
DIFF_WRITTEN = [
    "--no-ext-diff",
    "--no-color",
    "--no-relative",
    "--src-prefix=a/",
    "--dst-prefix=b/",
    f"--unified={CONTEXT_LINES}",
    "--find-renames",
    "--no-textconv",
    "--submodule=short",
    "--full-index",
]
# The diff from a base to the working tree staged, and the diff between two trees written down
DIFF_STAGED = ["diff", "--cached", *DIFF_WRITTEN]
DIFF_OF_TREES = ["diff", *DIFF_WRITTEN]

# Ends the options, so a revision that follows can never be read as one
END_OF_OPTIONS = "--end-of-options"
# What a diff is asked with, by whether whitespace is left out of it: `-w` leaves out changes that only alter it
WHITESPACE_OPTIONS = {True: ["-w"], False: []}
# What ends each name git lists under -z, and each line it prints otherwise
NAME_END = "\0"
LINE_END = "\n"
# What git prints is read as UTF-8, a byte that is not replaced: one file in
# another encoding costs its own odd characters, not the review
OUTPUT_ENCODING = "utf-8"
NOT_TEXT = "replace"

# What the temporary pieces of one staging are called, to be told apart in /tmp
INDEX_SUFFIX = ".git-index"
OBJECTS_SUFFIX = ".git-objects"

# What a repository's own index and object store are called, as `git rev-parse --git-path` asks
INDEX_NAME = "index"
OBJECTS_NAME = "objects"

# How git is asked the size of what is stored, an object to a line, and
# answers a line to each: the size, or the name asked and that it is missing
SIZES_ASKED = ["cat-file", "--batch-check=%(objectsize)"]
# What stands between where a blob is and its path: `<base>:<path>` in a
# base or a tree, `:<path>` in the index being staged
BLOB_AT = ":"

# How git is asked which of a tree's files hold what is sought: the files by name alone, each name unquoted; what
# is sought a fixed string and never a pattern; no binary file, nor a submodule's, whatever the reader's settings say
FILES_SEARCHED = [
    "grep",
    "--no-color",
    "--no-recurse-submodules",
    "--files-with-matches",
    "-z",
    "--fixed-strings",
    "-I",
]
# A word sought whole, as a name is looked up
WORD_SOUGHT = ["--word-regexp"]
# A text sought anywhere, a word's part too, whatever its case, as the tree's filter finds names
TEXT_SOUGHT = ["--ignore-case"]
# Says the argument after it is what is sought, even where it starts with a dash
SOUGHT_FOLLOWS = "-e"
# What `git grep` exits with when nothing matched: an answer, not a failure
NOTHING_FOUND = 1
# Ends the revisions a command reads, so whatever follows is a path
END_OF_REVISIONS = "--"

# How git is asked what stands at each of a tree's paths, a line to each: the type, the id and the size of
# what is there, or the place asked and that nothing is; and how it is asked for blobs by id, each answered
# with its size on a line, then that many bytes and a line end
OBJECTS_DESCRIBED = ["cat-file", "--batch-check=%(objecttype) %(objectname) %(objectsize)"]
DESCRIPTION_SEPARATOR = " "
BLOB_TYPE = "blob"
BLOBS_READ = ["cat-file", "--batch=%(objectsize)"]
BLOB_END = b"\n"
# How git is asked for everything a tree holds, however deep: an entry to each, ended by a NUL, its path
# unquoted after its mode, type, id and size, padded with blanks, and a tab. A submodule's entry is a commit's,
# no file.
ENTRIES_LISTED = ["ls-tree", "-r", "-z", "--long", "--full-tree"]
ENTRY_PATH_SEPARATOR = "\t"
PATH_STEP_SEPARATOR = "/"
# Git reads a path starting with one of these steps against the working tree, and fails the batch if it leaves it
WORKING_TREE_STEPS = frozenset({".", ".."})

# How git is asked who changed each line of a file last: in its format for machines, which heads each line with
# the commit's id, says each commit's facts a key and a value to a line the first time it heads one, and gives
# the line itself after a tab
BLAME_WRITTEN = ["blame", "--porcelain"]
BLAMED_LINE_MARK = "\t"
BLAME_KEY_SEPARATOR = " "
# The facts of a commit blame says, by their keys: who wrote it, when, in seconds, and its summary
BLAME_AUTHOR = "author"
BLAME_AUTHOR_TIME = "author-time"
BLAME_SUMMARY = "summary"

# How git is asked which commits changed lines of a file, and what each did to them: each commit's facts, a NUL
# before each, then the diff of those lines written as every diff here is. Its message's body is said whole and
# its trailers apart, which git finds as `interpret-trailers` does, to be taken off the body's end
LOG_OF_LINES = ["log", "--no-ext-diff", "--no-color", "--src-prefix=a/", "--dst-prefix=b/", "--no-textconv"]
LINES_TRACED = "-L{first},{last}:{path}"
FIELD_END = "\0"
COMMIT_OF_LINES_WRITTEN = "--format=%x00%H%x00%an%x00%at%x00%s%x00%b%x00%(trailers)%x00"
# The fields each commit is written in: its six facts, and the diff after the last NUL
LOGGED_FIELDS = 7

# Where in an object store git finds the other stores it reads objects from,
# and what ends each one's line there
ALTERNATES_FILE = Path("info") / "alternates"
ALTERNATES_LINE_END = b"\n"


class GitRun(BaseModel):
    """What one git command said, and how it ended: its output as git wrote it, since a blob's size counts bytes."""

    exit_code: int
    output: bytes
    errors: str

    @property
    def text(self) -> str:
        """The output read as text."""
        return self.output.decode(OUTPUT_ENCODING, errors=NOT_TEXT)


class StoredBlob(BaseModel):
    """A file's content as an object store keeps it: its id, and how many bytes it holds."""

    object_id: str
    size: int


class BlameHead(BaseModel):
    """What heads a line blame said: the commit that changed it last, and its number in the file blamed."""

    sha: str
    number: int


class BlamedLine(BaseModel):
    """A line of a file blamed: its number, and the commit that changed it last."""

    number: int
    commit: Commit


class OwnPaths(BaseModel):
    """Where a repository keeps its own object store and index."""

    objects: Path
    index: Path


class ReadAgainst(BaseModel):
    """What a diff reads a base against, as git is asked it: the index one staging holds, or a tree written down."""

    # How the diff is asked, and what names the later side after the base
    diff: list[str]
    named: list[str]
    # What stands before the colon where a blob of it is named
    blobs_at: str


# The index being staged: nothing names it after the base, nor before the colon of a blob in it
AGAINST_THE_INDEX = ReadAgainst(diff=DIFF_STAGED, named=[], blobs_at="")


def _against_tree(tree: str) -> ReadAgainst:
    """A tree written down, as a diff reads a base against it: named after the base, and before a blob's colon."""
    return ReadAgainst(diff=DIFF_OF_TREES, named=[tree], blobs_at=tree)


class GitStagedTree(StagedTree):
    """The working tree as it stands, staged whole into an index of one operation's own.

    Everything git is asked within one operation — the diff, the tree written
    down, what changed since earlier trees — reads this one index, so the
    answers agree with each other by construction and the tree is staged
    once rather than once per question. The repository's own index is never
    touched.
    """

    def __init__(self, path: Path, variables: dict[str, str], *, keeps_objects: bool) -> None:
        self._path = path
        self._variables = variables
        self._keeps_objects = keeps_objects

    @override
    async def diff(self, base: str, *, ignore_whitespace: bool) -> str:
        """The unified diff from a base to the working tree, untracked files included.

        A base may be a commit, a ref, or a tree a round was written down as.

        With ignore_whitespace, git leaves out changes that only alter
        whitespace — a reindented block stops hiding the one line that
        actually changed inside it.
        """
        return await _diff(self._path, self._variables, base, AGAINST_THE_INDEX, ignore_whitespace=ignore_whitespace)

    @override
    async def write_tree(self) -> str:
        """Write the tree down and return its id.

        This is how a round leaves a mark. The work under review is
        uncommitted, so between two rounds there may be no commit at all —
        without a tree written here, "what changed since round 2" has nothing
        to be compared against.

        Raises:
            GitError: if the repository throws its objects away, which would
                leave a tree id naming something nobody can read.
        """
        if not self._keeps_objects:
            msg = "a tree written down needs an object store that outlives the staging that wrote it"
            raise GitError(msg)
        return (await _run(self._path, ["write-tree"], self._variables)).strip()

    @override
    async def names_changed_since(self, bases: list[str]) -> dict[str, list[str]]:
        """Which paths differ between each of these bases and the working tree."""
        return await _names_changed(self._path, self._variables, bases, AGAINST_THE_INDEX)

    @override
    async def too_large_to_show(self, base: str, files: list[DiffFile]) -> set[str]:
        """Of files the diff shows no lines of, the paths of those over the size git reads, on either side."""
        return await _too_large(self._path, self._variables, files, base, AGAINST_THE_INDEX)


class GitRepository(ReviewedRepository):
    """The repository under review, asked through the git command line."""

    def __init__(self, *, objects: Path | None) -> None:
        """Take the object store that staging writes to.

        Staging writes a blob for every untracked file, and those do not
        belong in the repository under review — it would otherwise gain one
        per file, and a tree with a large untracked build directory left
        megabytes behind. None throws them away when the staging ends, which
        is all a diff read once needs. A directory given here keeps them for
        as long as it lasts, which is what lets a tree written down be read
        back later, by the review that wrote it or by the same review opened
        again: the review owns that directory, and the system clears it.
        """
        self._objects = objects

    @override
    @contextlib.asynccontextmanager
    async def staged(self, path: Path) -> AsyncGenerator[GitStagedTree]:
        """Stage the whole working tree into an index of this staging's own, for one operation to read.

        The index starts as a copy of the repository's own, so git knows
        which files it has already read and hashes only what changed: on a
        large tree, milliseconds rather than half a second. Like `git diff`
        and `git status`, it then leaves alone what the reader told git to
        leave alone — a file marked assume-unchanged or skip-worktree. A
        repository with no index of its own starts from HEAD, or from
        nothing.

        The temporary files are made and removed off the event loop: removing
        an object store can mean megabytes of blobs, and the server has a
        socket to keep answering on.
        """
        index = await asyncio.to_thread(_temporary_index)
        throwaway: str | None = None
        try:
            throwaway = await asyncio.to_thread(_temporary_objects) if self._objects is None else None
            objects = throwaway or str(self._objects)
            variables = {INDEX_VARIABLE: index, OBJECTS_VARIABLE: objects}
            own = await _own_paths(path)
            # Whichever store is written to, the repository's own stays readable
            if own is not None:
                await asyncio.to_thread(_lend_objects, Path(objects), own.objects)

            await self._seed(path, Path(index), own, variables)
            await _run(path, ["add", "-A"], variables)
            yield GitStagedTree(path, variables, keeps_objects=self._objects is not None)
        finally:
            await asyncio.to_thread(_remove_staging, index, throwaway)

    @override
    async def list_refs(self, path: Path) -> list[GitRef]:
        """The branches and tags worth offering as a base, most recent first.

        Capped: a repository with hundreds of branches would fill a menu
        nobody can read, and whoever wants an older one can open the review
        against it.
        """
        listed = await _run(
            path,
            [
                "for-each-ref",
                f"--count={REF_LIMIT}",
                # `creatordate`, not `committerdate`: an annotated tag is a tag
                # object with a tagger and no committer, so committerdate comes
                # back empty and every such tag is dropped — from a project that
                # tags its releases properly, all of them
                "--sort=-creatordate",
                f"--format={REF_FIELDS}",
                "refs/heads",
                "refs/tags",
            ],
        )
        return [ref for line in listed.splitlines() if (ref := _offered_ref(line)) is not None]

    @override
    async def checked_out(self, path: Path) -> Checkout:
        """What the working tree has checked out: the branch HEAD is on, or the commit it names on none.

        A branch with nothing committed on it yet is still the branch checked
        out: git names it all the same. So is a ref outside the branches HEAD
        was pointed at, a remote's, by its whole name.

        Raises:
            GitError: if git fails, or HEAD is on no branch and names no commit.
        """
        pointed = await _execute(path, HEAD_POINTS_AT)
        if pointed.exit_code == NO_REF:
            return OnCommit(commit=(await _run(path, COMMIT_CHECKED_OUT)).strip())
        return OnBranch(branch=_succeeded(pointed, HEAD_POINTS_AT).text.strip().removeprefix(BRANCHES))

    @override
    async def commit_named(self, path: Path, revision: str) -> str | None:
        """The id of the commit a revision names now, or None when it names no commit.

        A tag is taken to the commit it was put on, and names none when it was
        put on anything else: a blob, as git.git keeps its release key.
        """
        return await _commit_named(path, revision)

    @override
    async def empty_tree(self, path: Path) -> str:
        """The id of the tree with nothing in it, in the kind of id this repository uses: SHA-1 or SHA-256.

        Hashed, never written: git reads against the empty tree whether its
        object store holds it or not.
        """
        return (await _run(path, ["hash-object", "-t", "tree", os.devnull])).strip()

    @override
    async def diff_between(self, path: Path, earlier: str, later: str, *, ignore_whitespace: bool) -> str:
        """The unified diff from a base or a tree written down to such a tree, written as every diff here is.

        A tree is written down only into the object store given here, which
        each staging lends the repository's own, so both are read from it.

        Raises:
            GitError: if no object store was given, so no tree was ever written down, or git fails.
        """
        variables = self._reading_trees_written()
        return await _diff(path, variables, earlier, _against_tree(later), ignore_whitespace=ignore_whitespace)

    @override
    async def names_changed_between(self, path: Path, earlier: list[str], later: str) -> dict[str, list[str]]:
        """Which paths differ between each of these bases or trees and a tree written down.

        Raises:
            GitError: if no object store was given, so no tree was ever written down.
        """
        return await _names_changed(path, self._reading_trees_written(), earlier, _against_tree(later))

    @override
    async def too_large_between(self, path: Path, earlier: str, later: str, files: list[DiffFile]) -> set[str]:
        """Of files that diff shows no lines of, the paths of those over the size git reads, in either tree.

        Raises:
            GitError: if no object store was given, so no tree was ever written down, or git fails.
        """
        return await _too_large(path, self._reading_trees_written(), files, earlier, _against_tree(later))

    @override
    async def paths_holding(self, root: Path, tree: str, word: str) -> list[str]:
        """The paths of the tree's text files holding the word whole, as `git grep --word-regexp` matches one.

        Raises:
            GitError: if no object store was given, so no tree was ever written down, or git fails.
        """
        return await self._paths_found(root, tree, WORD_SOUGHT, word)

    @override
    async def paths_with_text(self, root: Path, tree: str, text: str) -> list[str]:
        """The paths of the tree's text files holding the text anywhere, as `git grep --ignore-case` matches it.

        Raises:
            GitError: if no object store was given, so no tree was ever written down, or git fails.
        """
        return await self._paths_found(root, tree, TEXT_SOUGHT, text)

    async def _paths_found(self, root: Path, tree: str, sought_as: list[str], sought: str) -> list[str]:
        """The paths of the tree's text files `git grep` finds what is sought in, sought as these options say.

        Raises:
            GitError: if no object store was given, so no tree was ever written down, or git fails.
        """
        # A NUL cannot be handed to git, and no text file it searches holds one
        if NAME_END in sought:
            return []
        arguments = [*FILES_SEARCHED, *sought_as, SOUGHT_FOLLOWS, sought, tree, END_OF_REVISIONS]
        run = await _execute(root, arguments, self._reading_trees_written())
        if run.exit_code == NOTHING_FOUND:
            return []
        # Git names each file by the tree it was found in, then its path
        found_in = f"{tree}{BLOB_AT}"
        return [name.removeprefix(found_in) for name in _succeeded(run, arguments).text.split(NAME_END) if name]

    @override
    async def files_of(self, root: Path, tree: str, paths: list[str]) -> FilesRead:
        """What each of these files of the tree holds, read in two commands whatever their number.

        The first says what stands at each path, so a file the tree lacks, or
        one too large to read, is never read; the second reads the rest.

        Raises:
            GitError: if no object store was given, so no tree was ever written down, or git fails.
        """
        at = await self.blobs_at(root, tree, paths)
        contents = await self.blobs_read(root, list(at.object_ids.values()))
        return FilesRead(contents=dict(zip(at.object_ids, contents, strict=True)), too_large=at.too_large)

    @override
    async def blobs_at(self, root: Path, tree: str, paths: list[str]) -> BlobsAt:
        """What stands at each of these paths of the tree, asked in one command whatever their number, none read.

        A path git cannot be asked about a tree is left out (`_can_be_asked`).

        Raises:
            GitError: if no object store was given, so no tree was ever written down, or git fails.
        """
        variables = self._reading_trees_written()
        asked = [path for path in paths if _can_be_asked(path)]
        if not asked:
            return BlobsAt(object_ids={}, too_large=frozenset())
        handed = "".join(f"{tree}{BLOB_AT}{path}{LINE_END}" for path in asked)
        described = _line_to_each(await _run(root, OBJECTS_DESCRIBED, variables, handed=handed))
        blobs = {
            path: blob
            for path, description in zip(asked, described, strict=True)
            if (blob := _blob_described(description)) is not None
        }
        too_large = frozenset(path for path, blob in blobs.items() if blob.size > LARGEST_FILE_SHOWN_BYTES)
        readable = {path: blob.object_id for path, blob in blobs.items() if path not in too_large}
        return BlobsAt(object_ids=readable, too_large=too_large)

    @override
    async def blob_size(self, root: Path, object_id: str) -> int | None:
        """Asked by the id alone: anything else git would read as a revision or a path, and find another content by.

        Raises:
            GitError: if no object store was given, so no tree was ever written down, or git fails.
        """
        if re.fullmatch(BLOB_ID, object_id) is None:
            return None
        [description] = _line_to_each(
            await _run(root, OBJECTS_DESCRIBED, self._reading_trees_written(), handed=f"{object_id}{LINE_END}")
        )
        blob = _blob_described(description)
        return None if blob is None else blob.size

    @override
    async def blobs_read(self, root: Path, object_ids: list[str]) -> list[bytes]:
        """What each of these contents holds, read in one command whatever their number.

        Raises:
            GitError: if no object store was given, so no tree was ever written down, or git fails.
        """
        if not object_ids:
            return []
        handed = "".join(f"{object_id}{LINE_END}" for object_id in object_ids)
        variables = self._reading_trees_written()
        read = _succeeded(await _execute(root, BLOBS_READ, variables, handed=handed), BLOBS_READ).output
        return _contents_of(read)

    @override
    async def blobs_in(self, root: Path, tree: str) -> BlobsAt:
        """Every file the tree holds, in one command whatever their number: git lists a tree's own entries far
        faster than it finds each of as many paths from the tree's root.

        Raises:
            GitError: if no object store was given, so no tree was ever written down, or git fails.
        """
        arguments = [*ENTRIES_LISTED, END_OF_OPTIONS, tree]
        listed = await _run(root, arguments, self._reading_trees_written())
        # Off the loop: a large tree lists tens of thousands of entries
        return await asyncio.to_thread(_blobs_listed, listed)

    @override
    async def blame(self, root: Path, revision: str, path: str) -> FileBlame:
        """Who changed each line of a file last, as `git blame` says at the commit, its lines in runs by commit.

        Raises:
            GitError: if git cannot say it: the commit holds no file at the path, say.
        """
        blamed = await _run(root, [*BLAME_WRITTEN, revision, END_OF_REVISIONS, path])
        # Off the loop: a long file is a few lines of git's to read for each of its own
        return FileBlame(path=path, runs=await asyncio.to_thread(_runs_blamed, blamed))

    @override
    async def changes_of_lines(
        self, root: Path, revision: str, path: str, lines: LineSpan, *, depth: int
    ) -> LinesChangesWritten:
        """The commits that changed these lines, as `git log -L` follows them back from the commit.

        Every one is read, so how many older ones there are can be said:
        git walks the whole history to follow the lines all the same.

        Raises:
            GitError: if git cannot say it: the file has fewer lines, say.
        """
        traced = LINES_TRACED.format(first=lines.first, last=lines.last, path=path)
        logged = await _run(root, [*LOG_OF_LINES, traced, COMMIT_OF_LINES_WRITTEN, END_OF_OPTIONS, revision])
        changes = await asyncio.to_thread(_changes_logged, logged)
        return LinesChangesWritten(changes=changes[:depth], older=max(len(changes) - depth, 0))

    def _reading_trees_written(self) -> dict[str, str]:
        """What points a command at the object store trees are written down into, the only one that holds them.

        Raises:
            GitError: if no object store was given, so no tree was ever written down.
        """
        if self._objects is None:
            msg = "no tree is written down without an object store of the review's own"
            raise GitError(msg)
        return {OBJECTS_VARIABLE: str(self._objects)}

    @override
    async def changed_paths(self, path: Path) -> list[str]:
        """Every path where the working tree differs from HEAD.

        Asked twice a second for as long as a review is open, so it takes no
        lock: by default `git status` refreshes the index under `index.lock`,
        and the agent's own `git add` or `git commit` would then fail on it.
        Every file of an untracked directory is named, not the directory, so a
        file added inside one is a path of its own; renames are two paths.
        `-z` keeps every name as it is, unquoted.
        """
        listed = await _run(
            path,
            ["status", "--porcelain", "-z", "--untracked-files=all", "--no-renames"],
            WITHOUT_OPTIONAL_LOCKS,
        )
        # Each entry is two status letters, a space, then the path
        return [entry[PORCELAIN_PATH_START:] for entry in listed.split(NAME_END) if entry]

    @override
    async def top_level(self, path: Path) -> Path | None:
        """The root of the repository containing ``path``.

        Git reports diff paths relative to this, not to whatever directory
        the command was run from, so anything resolving those paths has to
        start here or it looks for `sub/a.py` inside `sub/`.
        """
        try:
            found = await _run(path, ["rev-parse", "--show-toplevel"])
        except GitError:
            return None
        return Path(found.strip()) if found.strip() else None

    async def _seed(self, path: Path, index: Path, own: OwnPaths | None, variables: dict[str, str]) -> None:
        """Start a staging's index from the repository's own, from HEAD when it has none, or from nothing.

        Nothing is no file at all: git reads an empty file as a broken index,
        and a missing one as an empty index.
        """
        if own is not None and await asyncio.to_thread(own.index.is_file):
            # With its times kept: git reads a file saved in the same second as
            # the index was written as maybe changed only by comparing the two,
            # and a copy dated now would have it trust a stale stat instead
            await asyncio.to_thread(shutil.copy2, own.index, index)
        elif await _commit_named(path, HEAD) is not None:
            await _run(path, ["read-tree", HEAD], variables)
        else:
            await asyncio.to_thread(index.unlink)


async def _own_paths(path: Path) -> OwnPaths | None:
    """Where the repository keeps its own objects and index, asked in one call, if git will say."""
    try:
        found = await _run(
            path, ["rev-parse", "--path-format=absolute", "--git-path", OBJECTS_NAME, "--git-path", INDEX_NAME]
        )
    except GitError:
        return None
    objects, _, index = found.strip().partition(LINE_END)
    return OwnPaths(objects=Path(objects), index=Path(index)) if objects and index else None


def _offered_ref(line: str) -> GitRef | None:
    """The base one line of `for-each-ref` offers, or None when it is no base to offer."""
    name, at, points_at, tag_points_at = line.split(REF_FIELD_SEPARATOR)
    # A name may begin with a dash: `git check-ref-format` allows it and a
    # fetch can bring one in from a remote. Offered as a base it would reach
    # `git diff` as an option — `--output=` writes a file — so it is not
    # offered at all. Nor is a tag on anything but a commit, which nothing
    # can be compared against.
    names_a_commit = (tag_points_at or points_at) == COMMIT_TYPE
    if not name or name.startswith(OPTION_MARK) or not at.isdigit() or not names_a_commit:
        return None
    # Git says seconds; the review says every time in milliseconds
    return GitRef(name=name, at=int(at) * MILLISECONDS_PER_SECOND)


async def _commit_named(path: Path, revision: str) -> str | None:
    """The id of the commit a revision names now, through any tag on the way, or None when it names none.

    Asked to verify, git answers with one id or with nothing, and quietly:
    a revision that names no commit is an answer, not a failure.

    Raises:
        GitError: if git could not be started or ran out of time.
    """
    run = await _execute(path, ["rev-parse", "--verify", "--quiet", END_OF_OPTIONS, f"{revision}{AS_COMMIT}"])
    return run.text.strip() if run.exit_code == 0 else None


async def _diff(
    path: Path, variables: dict[str, str], base: str, against: ReadAgainst, *, ignore_whitespace: bool
) -> str:
    """The unified diff from a base to what it is read against, written as every diff here is."""
    arguments = [*against.diff, *WHITESPACE_OPTIONS[ignore_whitespace], END_OF_OPTIONS, base, *against.named]
    return await _run(path, arguments, variables)


async def _names_changed(
    path: Path, variables: dict[str, str], bases: list[str], against: ReadAgainst
) -> dict[str, list[str]]:
    """Which paths differ between each of some bases and what they are read against, for each base git reads.

    The comparison a diff makes, asked for names alone: what changed is a
    list of files, and reading the hunks to find it out costs the whole
    diff. `-z` because git otherwise quotes and escapes any path outside
    plain ASCII, and these are matched against the paths already on screen.
    """
    changed: dict[str, list[str]] = {}
    # Each base asked once: two rounds whose tree never moved are one tree
    for base in dict.fromkeys(bases):
        try:
            listed = await _run(
                path, [*against.diff, "--name-only", "-z", END_OF_OPTIONS, base, *against.named], variables
            )
        except GitError:
            # One base git will not read — a repository with no HEAD, a
            # tree that has been pruned — is one base missing from the
            # answer, not the end of the question
            log.warning("changed_since_refused", base=base)
            continue
        changed[base] = [name for name in listed.split(NAME_END) if name]
    return changed


async def _too_large(
    path: Path, variables: dict[str, str], files: list[DiffFile], base: str, against: ReadAgainst
) -> set[str]:
    """Of files a diff shows no lines of, the paths of those over the size git reads, on either side of it.

    Git reads no file over `core.bigFileThreshold` and says of it only that
    it is binary, as it says of a file that is: the sizes stored tell the
    two apart. Each side is asked by where it stands, a line to each, all
    in one command; a path holding a line break cannot be asked so, and
    stays as git said it.
    """
    asked = [
        (file.path, side)
        for file in files
        if LINE_END not in file.path and LINE_END not in (file.old_path or "")
        for side in _sides_stored(file, base, against)
    ]
    if not asked:
        return set()
    handed = "".join(f"{side}{LINE_END}" for _, side in asked)
    sizes = _line_to_each(await _run(path, SIZES_ASKED, variables, handed=handed))
    return {
        path_asked
        for (path_asked, _), size in zip(asked, sizes, strict=True)
        if size.isdecimal() and int(size) > LARGEST_FILE_SHOWN_BYTES
    }


def _sides_stored(file: DiffFile, base: str, against: ReadAgainst) -> list[str]:
    """Where each side of a file is stored, as git names a blob: in the base, and in what the base is read against."""
    sides = []
    if file.status != FileStatus.ADDED:
        sides.append(f"{base}{BLOB_AT}{file.path_before}")
    if file.status != FileStatus.DELETED:
        sides.append(f"{against.blobs_at}{BLOB_AT}{file.path}")
    return sides


async def _run(
    path: Path, arguments: list[str], variables: dict[str, str] | None = None, *, handed: str | None = None
) -> str:
    """What a git command printed, handed on its standard input what it reads there, if anything.

    Raises:
        GitError: if it could not run, ran out of time, or failed.
    """
    return _succeeded(await _execute(path, arguments, variables, handed=handed), arguments).text


def _succeeded(run: GitRun, arguments: list[str]) -> GitRun:
    """A git command's run, once it succeeded.

    Raises:
        GitError: if it failed.
    """
    if run.exit_code != 0:
        log.warning("git_command_failed", command=arguments[0], exit_code=run.exit_code)
        msg = f"git command failed: {run.errors.strip()}"
        raise GitError(msg)
    return run


def _line_to_each(answered: str) -> list[str]:
    """What `cat-file` answered a batch, a line to each object asked.

    Parted at line feeds alone, never as `splitlines` parts text: a path git
    says is missing comes back in its line, whatever it holds.
    """
    return answered.removesuffix(LINE_END).split(LINE_END)


def _can_be_asked(path: str) -> bool:
    """Whether git can be asked what a tree holds at a path, a line at a time and never against the working tree."""
    first_step, _, _ = path.partition(PATH_STEP_SEPARATOR)
    # Git reads a line it is asked no further than a NUL, and would answer for the path that stands before it
    ends_its_line_early = LINE_END in path or NAME_END in path
    return not ends_its_line_early and first_step not in WORKING_TREE_STEPS


def _blobs_listed(listed: str) -> BlobsAt:
    """The files `ls-tree -z --long` listed, read entry by entry into the answer, nothing made for each."""
    readable: dict[str, str] = {}
    too_large: set[str] = set()
    for entry in listed.split(NAME_END):
        description, _, path = entry.partition(ENTRY_PATH_SEPARATOR)
        # Split at any run of blanks, as git pads the size to a column
        match description.split():
            # A blob's size is always a number: git writes "-" for a commit's alone
            case [_, object_type, object_id, size] if object_type == BLOB_TYPE:
                if int(size) > LARGEST_FILE_SHOWN_BYTES:
                    too_large.add(path)
                else:
                    readable[path] = object_id
            case _:
                # A submodule's entry, or the nothing after the last
                pass
    return BlobsAt(object_ids=readable, too_large=frozenset(too_large))


def _blob_described(description: str) -> StoredBlob | None:
    """The blob one line of `cat-file --batch-check` describes, or None where it says nothing stands, or no file."""
    match description.split(DESCRIPTION_SEPARATOR):
        case [object_type, object_id, size] if object_type == BLOB_TYPE and size.isdecimal():
            return StoredBlob(object_id=object_id, size=int(size))
        case _:
            return None


def _runs_blamed(blamed: str) -> list[BlameRun]:
    """The lines `blame --porcelain` blamed, in runs of one after another by the same commit.

    Each line is a head naming its commit and its number, the commit's facts
    the first time it heads one, and the line itself.
    """
    lines: list[BlamedLine] = []
    commits: dict[str, Commit] = {}
    facts: dict[str, str] = {}
    head: BlameHead | None = None
    # Every line git writes ends in a line end: what follows the last is nothing, and an empty file blames none
    for written in blamed.split(LINE_END)[:-1]:
        if head is None:
            head = _blame_head(written)
        elif written.startswith(BLAMED_LINE_MARK):
            commit = commits.get(head.sha) or _commit_blamed(head.sha, facts)
            commits[head.sha] = commit
            lines.append(BlamedLine(number=head.number, commit=commit))
            head = None
            facts = {}
        else:
            key, _, value = written.partition(BLAME_KEY_SEPARATOR)
            facts[key] = value
    return _runs_of(lines)


def _blame_head(written: str) -> BlameHead:
    """What heads a blamed line: its commit's id, the line's number there, its number now and, on a group's first, how
    many follow."""
    sha, _, number, *_ = written.split(BLAME_KEY_SEPARATOR)
    return BlameHead(sha=sha, number=int(number))


def _commit_blamed(sha: str, facts: dict[str, str]) -> Commit:
    """A commit blame named, from the facts it said of it."""
    return Commit(
        sha=sha,
        author=facts[BLAME_AUTHOR],
        at=int(facts[BLAME_AUTHOR_TIME]) * MILLISECONDS_PER_SECOND,
        summary=facts[BLAME_SUMMARY],
    )


def _runs_of(lines: list[BlamedLine]) -> list[BlameRun]:
    """Blamed lines in runs: each a stretch of lines one after another that the same commit changed last."""
    runs: list[BlameRun] = []
    for line in lines:
        last = runs[-1] if runs else None
        if last is not None and last.commit == line.commit and last.lines.last + 1 == line.number:
            runs[-1] = BlameRun(lines=LineSpan(first=last.lines.first, last=line.number), commit=last.commit)
        else:
            runs.append(BlameRun(lines=LineSpan(first=line.number, last=line.number), commit=line.commit))
    return runs


def _changes_logged(logged: str) -> list[LinesChangeWritten]:
    """The commits `log -L` wrote, newest first: each one's facts, NUL after NUL, then what it did to the lines."""
    # What comes before the first NUL is nothing: each commit begins with one
    written = logged.split(FIELD_END)[1:]
    return [_change_logged(fields) for fields in itertools.batched(written, LOGGED_FIELDS, strict=True)]


def _change_logged(fields: tuple[str, ...]) -> LinesChangeWritten:
    """One commit `log -L` wrote: its id, author, time in seconds, summary, body, trailers, and the lines' diff."""
    sha, author, at, summary, body, trailers, diff = fields
    return LinesChangeWritten(
        commit=Commit(sha=sha, author=author, at=int(at) * MILLISECONDS_PER_SECOND, summary=summary),
        body=body.rstrip().removesuffix(trailers.rstrip()).rstrip(),
        diff=diff,
    )


def _contents_of(read: bytes) -> list[bytes]:
    """Each blob `cat-file --batch` read, in the order asked: a line with its size, that many bytes, a line end."""
    contents: list[bytes] = []
    position = 0
    while position < len(read):
        size_end = read.index(BLOB_END, position)
        start = size_end + len(BLOB_END)
        end = start + int(read[position:size_end])
        contents.append(read[start:end])
        position = end + len(BLOB_END)
    return contents


async def _execute(
    path: Path, arguments: list[str], variables: dict[str, str] | None = None, *, handed: str | None = None
) -> GitRun:
    """Run git and say how it went, leaving no process behind whatever happens.

    `variables` are what the command sets in git's environment; the rest is
    inherited, but for what would point git elsewhere or reshape its diff.
    `handed` is what it reads on its standard input, for a command that reads it.

    Raises:
        GitError: if git could not be started or ran out of time.
    """
    try:
        process = await asyncio.create_subprocess_exec(
            "git",
            *GIT_SETTINGS,
            *arguments,
            cwd=path,
            stdin=None if handed is None else asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=_git_environment(variables or {}),
        )
    except (FileNotFoundError, NotADirectoryError) as failure:
        msg = f"git operation failed: {failure}"
        raise GitError(msg) from failure

    try:
        given = None if handed is None else handed.encode(OUTPUT_ENCODING)
        output, errors = await asyncio.wait_for(process.communicate(given), timeout=GIT_TIMEOUT)
    except TimeoutError:
        await _stop(process)
        msg = f"git command timed out after {GIT_TIMEOUT}s: git {arguments[0]}"
        raise GitError(msg) from None
    except BaseException:
        # Cancelled while git was working: the process goes with the task
        await _stop(process)
        raise

    return GitRun(exit_code=await process.wait(), output=output, errors=errors.decode(OUTPUT_ENCODING, errors=NOT_TEXT))


def _git_environment(variables: dict[str, str]) -> dict[str, str]:
    """The environment a git command runs in: the inherited one without what is foreign to it, and what it sets."""
    inherited = {name: value for name, value in os.environ.items() if name not in FOREIGN_GIT_VARIABLES}
    return inherited | variables


async def _stop(process: asyncio.subprocess.Process) -> None:
    """End a git process and wait for it, so it is not left as a zombie."""
    with contextlib.suppress(ProcessLookupError):
        process.kill()
    await process.wait()


def _temporary_index() -> str:
    """A file of its own for one staging to use as git's index."""
    handle, index = tempfile.mkstemp(suffix=INDEX_SUFFIX)
    os.close(handle)
    return index


def _temporary_objects() -> str:
    """A directory of its own for one staging to write objects nobody keeps."""
    return tempfile.mkdtemp(suffix=OBJECTS_SUFFIX)


def _lend_objects(store: Path, lender: Path) -> None:
    """Have an object store read another store's objects as its own, through git's alternates file.

    Not through GIT_ALTERNATE_OBJECT_DIRECTORIES: git splits that variable
    on colons, so a repository whose path held one would lend nothing, and
    every file it tracks would read as added. The file names one store per
    line. It is replaced whole rather than written in place, since another
    staging into the same store may be reading it.
    """
    alternates = store / ALTERNATES_FILE
    alternates.parent.mkdir(exist_ok=True)
    handle, written = tempfile.mkstemp(dir=alternates.parent)
    with os.fdopen(handle, "wb") as replacement:
        replacement.write(os.fsencode(lender) + ALTERNATES_LINE_END)
    Path(written).replace(alternates)


def _remove_staging(index: str, throwaway: str | None) -> None:
    Path(index).unlink(missing_ok=True)
    if throwaway is not None:
        shutil.rmtree(throwaway, ignore_errors=True)
