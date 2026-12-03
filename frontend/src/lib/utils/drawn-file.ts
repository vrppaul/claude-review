/**
 * A file's lines made ready to draw, once, for whichever layout draws them:
 * each line with its place, the row it is known by, and its markup.
 *
 * Both layouts draw the same lines, and a row is known by the line's place
 * rather than its position: lines revealed above a hunk move every row below
 * them down, and a row known by its position would then be another line,
 * taking the threads and the comment field under it along.
 */

import type { DiffHunk, FileToDraw, LinePlace } from '$lib/types';
import { type ContextGap, gapAbove, hunkKey } from '$lib/utils/expansions';
import { type HighlightedLine, highlightHunk, type WholeSides } from '$lib/utils/highlight';
import { placeKey, placeOf } from '$lib/utils/line-places';
import { withWordMarks } from '$lib/utils/word-diff';

/** A line as it is drawn: its text highlighted, with what changed inside a replaced line marked. */
export interface DrawnLine extends HighlightedLine {
	/** Where it is: what a comment on it hangs on. */
	place: LinePlace;
	/** What its row is known by among the file's rows: its place. */
	key: string;
}

/** A hunk as it is drawn: what the diff left out above it, and its lines. */
export interface DrawnHunk {
	/** What it is known by: where it starts on each side. */
	key: string;
	header: string;
	gap: ContextGap;
	lines: DrawnLine[];
}

/** Whether a file has lines to draw: none where it shows none of them, or where a change left its content alone. */
export function hasLinesToDraw(file: FileToDraw): boolean {
	return file.hunks.length > 0;
}

/**
 * A file's hunks, ready to draw.
 *
 * @param file the file as shown, revealed lines folded into its hunks
 * @param language what to highlight it as, if anything
 * @param whole the sides of the file highlighted whole so far, which its lines take their markup from
 * @param marksWords whether what changed inside a replaced line is marked: in a diff, where lines are replaced
 */
export function drawnHunks(
	file: FileToDraw,
	language: string | null,
	whole: WholeSides,
	marksWords: boolean
): DrawnHunk[] {
	return file.hunks.map((hunk, index) => drawnHunk(hunk, file.hunks[index - 1], language, whole, marksWords));
}

/** A hunk ready to draw, below the hunk drawn above it, if any is. */
function drawnHunk(
	hunk: DiffHunk,
	above: DiffHunk | undefined,
	language: string | null,
	whole: WholeSides,
	marksWords: boolean
): DrawnHunk {
	const lines = highlightHunk(hunk.lines, language, whole).map(drawnLine);
	return {
		key: hunkKey(hunk),
		header: hunk.header,
		gap: gapAbove(hunk, above),
		lines: marksWords ? withWordMarks(lines) : lines
	};
}

function drawnLine(highlighted: HighlightedLine): DrawnLine {
	const place = placeOf(highlighted.line);
	return { ...highlighted, place, key: placeKey(place) };
}
