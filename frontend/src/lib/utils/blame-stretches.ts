/**
 * Where a blame column labels its runs: one label to each stretch of rows
 * one commit changed last, spanning them all, and a new one past a row the
 * change added, whose line no commit wrote yet, or past a row something hangs
 * under — a thread, a check failing — which the column does not run beside.
 *
 * Both layouts ask it of the lines they draw down the column's side, a row
 * to each: the unified layout of every line, the split one of its old side,
 * where a row with nothing there was added.
 */

import type { BlameRun } from '$lib/types';
import type { DrawnLine } from '$lib/utils/drawn-file';
import { NO_NUMBER } from '$lib/utils/line-places';

/** A stretch of drawn rows one commit changed last: its run, the lines it spans, and how many rows they are. */
export interface BlameStretch {
	run: BlameRun;
	/** Its first and last lines as the review's base numbers them: what their history is read of. */
	first: number;
	last: number;
	/** Its first and last lines as the reader sees them numbered: on the new side, where a line stands there. */
	firstShown: number;
	lastShown: number;
	/** How many rows its label spans, down from its first. */
	rows: number;
	/** Whether a hairline parts it from the rows above: none on a hunk's first row, which the hunk's own rule parts. */
	ruledOff: boolean;
}

/** A row as the layout draws it down the column's side. */
export interface BlameRowDrawn {
	/** The line the row draws on the column's side: null where it draws none there. */
	drawn: DrawnLine | null;
	/** Whether anything hangs under the row: a thread, a check failing on its line. */
	hangs: boolean;
}

/**
 * What the column holds on a row: the label of the stretch the row starts, or nothing, where the label of a
 * stretch above spans it. A row of neither, which no stretch holds, has a cell of its own with nothing in it.
 */
export type BlameColumnHolds = { kind: 'label'; stretch: BlameStretch } | { kind: 'spanned' };

const SPANNED: BlameColumnHolds = { kind: 'spanned' };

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
 * What the column holds on each of a hunk's drawn rows, by the key of the line each draws on its side.
 *
 * @param rows a row to each, as the layout draws them down the column's side
 * @param runs each line's run, by its number in the base
 */
export function blameCells(
	rows: readonly BlameRowDrawn[],
	runs: ReadonlyMap<number, BlameRun>
): ReadonlyMap<string, BlameColumnHolds> {
	const cells = new Map<string, BlameColumnHolds>();
	let open: BlameStretch | null = null;
	// Whether a row was drawn above the one at hand in the hunk
	let rowAbove = false;
	for (const { drawn, hangs } of rows) {
		const blamed = blamedRow(drawn, runs);
		if (blamed === null) {
			open = null;
		} else if (open !== null && open.run === blamed.run) {
			open.last = blamed.line;
			open.lastShown = shownNumber(blamed.drawn);
			open.rows += 1;
			cells.set(blamed.drawn.key, SPANNED);
		} else {
			const { line, run } = blamed;
			const shown = shownNumber(blamed.drawn);
			open = { run, first: line, last: line, firstShown: shown, lastShown: shown, rows: 1, ruledOff: rowAbove };
			cells.set(blamed.drawn.key, { kind: 'label', stretch: open });
		}
		// What hangs under a row stands across the column, so no label runs past it
		if (hangs) open = null;
		rowAbove = true;
	}
	return cells;
}
