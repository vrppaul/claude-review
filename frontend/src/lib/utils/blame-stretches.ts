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
import type { DrawnLine } from '$lib/utils/drawn-file';
import { NO_NUMBER } from '$lib/utils/line-places';

/** A stretch of drawn rows one commit changed last: its run, and the lines it spans. */
export interface BlameStretch {
	run: BlameRun;
	/** Its first and last lines as the review's base numbers them: what their history is read of. */
	first: number;
	last: number;
	/** Its first and last lines as the reader sees them numbered: on the new side, where a line stands there. */
	firstShown: number;
	lastShown: number;
	/** Whether a hairline parts it from the rows above: none on a hunk's first row, which the hunk's own rule parts. */
	ruledOff: boolean;
}

/** A line's number as the reader sees it: on the new side, where a line stands there; a removed line's on the old. */
function shownNumber(drawn: DrawnLine): number {
	return drawn.line.new_number ?? drawn.line.old_number ?? NO_NUMBER;
}

/** A drawn row whose line the base holds: its line's number there, and the run it stands in. */
interface BlamedRow {
	drawn: DrawnLine;
	line: number;
	run: BlameRun;
}

/** A drawn row as its blame holds it; none for a row the change added, or one whose line no run holds. */
function blamedRow(drawn: DrawnLine | null, runs: ReadonlyMap<number, BlameRun>): BlamedRow | null {
	const line = drawn?.line.old_number ?? null;
	const run = line === null ? undefined : runs.get(line);
	return drawn === null || line === null || run === undefined ? null : { drawn, line, run };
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
	// Whether a row was drawn above the one at hand in the hunk
	let rowAbove = false;
	for (const drawn of rows) {
		const blamed = blamedRow(drawn, runs);
		if (blamed === null) {
			open = null;
		} else if (open !== null && open.run === blamed.run) {
			open.last = blamed.line;
			open.lastShown = shownNumber(blamed.drawn);
		} else {
			const { line, run } = blamed;
			const shown = shownNumber(blamed.drawn);
			open = { run, first: line, last: line, firstShown: shown, lastShown: shown, ruledOff: rowAbove };
			stretches.set(blamed.drawn.key, open);
		}
		rowAbove = true;
	}
	return stretches;
}
