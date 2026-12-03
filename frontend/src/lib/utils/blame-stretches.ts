/**
 * Where a blame column labels its runs: on the first drawn row of each
 * stretch of rows one commit changed last, and again past a row the change
 * added, whose line no commit wrote yet.
 *
 * Both layouts ask it of the lines they draw down the column's side, a row
 * to each: the unified layout of every line, the split one of its old side,
 * where a row with nothing there was added.
 */

import type { BlameRun } from '$lib/types';
import { type DrawnLine, NO_NUMBER } from '$lib/utils/drawn-file';

/** A stretch of drawn rows one commit changed last: its run, and the lines it spans. */
export interface BlameStretch {
	run: BlameRun;
	/** Its first and last lines as the review's base numbers them: what their history is read of. */
	first: number;
	last: number;
	/** Its first and last lines as the reader sees them numbered: on the new side, where a line stands there. */
	firstShown: number;
	lastShown: number;
}

/** A line's number as the reader sees it: on the new side, where a line stands there; a removed line's on the old. */
function shownNumber(drawn: DrawnLine): number {
	return drawn.line.new_number ?? drawn.line.old_number ?? NO_NUMBER;
}

/** The run a drawn row stands in; none for a row the change added, or one whose line no run holds. */
function runOf(drawn: DrawnLine | null, runs: ReadonlyMap<number, BlameRun>): BlameRun | undefined {
	if (drawn === null || drawn.line.kind === 'add' || drawn.line.old_number === null) return undefined;
	return runs.get(drawn.line.old_number);
}

/**
 * The stretches of a hunk's drawn rows, by the key of the line each starts on.
 *
 * @param rows a row to each, as the layout draws them down the column's side: null where it draws no line there
 * @param runs each line's run, by its number in the base
 */
export function blameStretches(
	rows: readonly (DrawnLine | null)[],
	runs: ReadonlyMap<number, BlameRun>
): ReadonlyMap<string, BlameStretch> {
	const stretches = new Map<string, BlameStretch>();
	let open: BlameStretch | null = null;
	for (const drawn of rows) {
		const run = runOf(drawn, runs);
		if (drawn === null || run === undefined) {
			open = null;
		} else if (open !== null && open.run === run) {
			open.last = drawn.line.old_number ?? open.last;
			open.lastShown = shownNumber(drawn);
		} else {
			const line = drawn.line.old_number ?? NO_NUMBER;
			open = { run, first: line, last: line, firstShown: shownNumber(drawn), lastShown: shownNumber(drawn) };
			stretches.set(drawn.key, open);
		}
	}
	return stretches;
}
