/**
 * The review read as Files: the change's files, read against a base, and
 * each file of the take the change did not touch, read alone.
 *
 * Where a thread on lines is read in it is decided here once, from what its
 * anchor says of how it stands and from the review's own diff, so the
 * views, the tree and the walk of n and p cannot place one thread apart.
 * So is what a file read alone is against the change, and the file a file
 * the agent named takes the reader to. No file is read to decide any of them.
 */

import { inDiffOrder, isDrawn, threadsOffTheDiff, type ThreadsOffTheDiff } from '$lib/anchors/placement';
import type { ThreadLines } from '$lib/anchors/views';
import type { ReviewDiff } from '$lib/review/review-diff.svelte';
import type { Threads } from '$lib/review/threads.svelte';
import type { DiffFile, NamedFile, Thread } from '$lib/types';

/**
 * Where a thread on lines is read among the files:
 * - in-the-change: in its file among the change's files, which the review's own diff holds
 * - above-the-files: above the change's files, which draw no file for it: its file is gone from the take, or its
 *   change is whitespace alone and the diff on screen, with whitespace left out, leaves the file out
 * - in-its-file-alone: in its file read alone, which the change did not touch and the take holds
 */
export type ReadAmongTheFiles = 'in-the-change' | 'above-the-files' | 'in-its-file-alone';

// Where in a file read alone a thread whose lines it does not draw hangs: at the file's head, before its first line
const HEAD_OF_THE_FILE = 0;

/**
 * Where a thread on these lines is read among the files. Under a narrower
 * base a file the change holds and the diff on screen leaves out is the
 * base's to say (`drawnByTheChange`), and its threads are the change's still.
 */
export function whereRead(lines: ThreadLines, diff: ReviewDiff): ReadAmongTheFiles {
	if (!diff.holds(lines.file)) return lines.standing === 'file_gone' ? 'above-the-files' : 'in-its-file-alone';
	return diff.narrowed || diff.shows(lines.file) ? 'in-the-change' : 'above-the-files';
}

/**
 * What a file read alone is against the change, which says how it is drawn and where the tree lists it:
 * - outside-the-change: a file the change did not touch, drawn as it stands
 * - changed: a file of the change the diff on screen changes, drawn with that change in it
 * - left-out-by-the-base: a file of the change a narrower base has no change in, drawn as it stands
 * - changed-in-whitespace-alone: a file of the change whose change the diff on screen, with whitespace left out,
 *   leaves out, drawn as it stands
 */
export type FileAgainstTheChange =
	| { kind: 'outside-the-change' }
	| { kind: 'changed'; change: DiffFile }
	| { kind: 'left-out-by-the-base' }
	| { kind: 'changed-in-whitespace-alone' };

const OUTSIDE_THE_CHANGE: FileAgainstTheChange = { kind: 'outside-the-change' };
const LEFT_OUT_BY_THE_BASE: FileAgainstTheChange = { kind: 'left-out-by-the-base' };
const CHANGED_IN_WHITESPACE_ALONE: FileAgainstTheChange = { kind: 'changed-in-whitespace-alone' };

/**
 * What a file read alone is against the change: one of the review's own
 * change or not, and what the diff on screen, under whichever base, says of it.
 */
export function againstTheChange(path: string, diff: ReviewDiff): FileAgainstTheChange {
	if (!diff.holds(path)) return OUTSIDE_THE_CHANGE;
	const change = diff.files.find((file) => file.path === path);
	if (change !== undefined) return { kind: 'changed', change };
	return diff.narrowed ? LEFT_OUT_BY_THE_BASE : CHANGED_IN_WHITESPACE_ALONE;
}

/**
 * The file a file the agent named takes the reader to, as the review said of
 * it when it was named: the change's file where its own diff holds the path
 * or renamed a file from it, else the file read alone where the review's
 * base holds it, else none — one made since the take, or in a review of no
 * repository.
 */
export function fileReachedBy(named: NamedFile, diff: ReviewDiff): string | null {
	if (diff.holds(named.path)) return named.path;
	return diff.renamedTo(named.path) ?? (named.held_by_base ? named.path : null);
}

/**
 * Whether the change's files on screen draw a thread on these lines. Read
 * against the review's own base they draw every thread not read alone:
 * under its line, at the head of its file, or above the files. A narrower
 * base draws only those on lines it shows whose numbers are the review's
 * own; the rest are drawn once the whole review is put back.
 */
export function drawnByTheChange(lines: ThreadLines, diff: ReviewDiff): boolean {
	if (whereRead(lines, diff) === 'in-its-file-alone') return false;
	return !diff.narrowed || isDrawn(lines, diff.files, diff.numbering);
}

/** The threads drawn above the change's files, by file: none under a narrower base, whose notice names them. */
export function threadsAboveTheFiles(threads: Threads, diff: ReviewDiff): ThreadsOffTheDiff[] {
	if (diff.narrowed) return [];
	const above = threads.onLines.filter(({ lines }) => whereRead(lines, diff) === 'above-the-files');
	return threadsOffTheDiff(above, diff.files);
}

/** The order the tree lists the files the change did not touch in, and n and p walk them: by path. */
function byPath(one: string, other: string): number {
	return one.localeCompare(other);
}

/** The line a thread hangs under in a file read alone: its last, or the file's head where its lines are not drawn. */
function lineHungUnder(lines: ThreadLines): number {
	return lines.side === 'new' && lines.standing === 'on_its_lines' ? lines.end_line : HEAD_OF_THE_FILE;
}

/**
 * The threads as n and p walk them, whichever file of the Files way of
 * reading is on screen: those above the change's files, then the change's
 * down the diff, then those on the files the change did not touch, file by
 * file as the tree lists them, each down its lines.
 */
export function threadsInFilesOrder(threads: Threads, diff: ReviewDiff): Thread[] {
	const byTheChange = threads.onLines.filter(({ lines }) => drawnByTheChange(lines, diff));
	const readAlone = threads.onLines
		.filter(({ lines }) => whereRead(lines, diff) === 'in-its-file-alone')
		.toSorted(
			(one, other) => byPath(one.lines.file, other.lines.file) || lineHungUnder(one.lines) - lineHungUnder(other.lines)
		)
		.map(({ thread }) => thread);
	return [...inDiffOrder(byTheChange, diff.files), ...readAlone];
}

/**
 * The files the change did not touch that the tree lists, by path: the one
 * read alone, while it is, and every one a thread is read in or a comment
 * is being written on.
 */
export function filesOutsideTheChange(threads: Threads, diff: ReviewDiff, readAlone: string | null): string[] {
	const threadsIn = threads.onLines.flatMap(({ lines }) =>
		whereRead(lines, diff) === 'in-its-file-alone' ? [lines.file] : []
	);
	const writtenOn = threads.writing.fields.flatMap(({ at }) =>
		at.kind === 'new' && !diff.holds(at.file) ? [at.file] : []
	);
	const shown = readAlone === null ? [] : [readAlone];
	return [...new Set([...shown, ...threadsIn, ...writtenOn])].toSorted(byPath);
}
