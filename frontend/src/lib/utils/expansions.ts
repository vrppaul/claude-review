/**
 * What the diff left out around a file's hunks, and reading it in: up from
 * the hunk below a gap, down from the hunk above it, or the whole of it at
 * once, as GitHub does.
 */

import type { DiffFile, DiffHunk, DiffLine, FileToDraw } from '$lib/types';

/**
 * How many lines one step up or down reads: GitHub's step, enough to see
 * the function a change sits in, few enough that one click does not bury
 * the change under context. A gap no longer than this is read whole.
 */
export const EXPAND_STEP = 20;

/** What the gap below the last hunk is known by: the end of the file. Hunks are known by numbers, never by this. */
const END_OF_FILE = 'end';

/** The number of a file's first line, on either side. */
const FIRST_LINE = 1;

/** What heads a file's one hunk once every line is read in: nothing, as no gap stands above it to say where it is. */
const NO_HEADER = '';

/** Which way a read widens a gap: up from the hunk below it, down from the hunk above it, or across the whole of it. */
export type Widening = 'up' | 'down' | 'all';

/** Lines of a file, the first and the last both included. */
interface LineWindow {
	start: number;
	end: number;
}

/** Where lines read into a gap are drawn: above the hunk below it, or below the hunk above it. */
interface Landing {
	/** The hunk they are drawn against, by what it is known by. */
	hunk: string;
	side: 'above' | 'below';
}

/**
 * The unchanged lines the diff left out above a hunk, between two, or below
 * the last, as far as they are still hidden.
 */
export interface ContextGap {
	/** What the gap is known by while its lines are read: the hunk below it, or the end of the file. */
	key: string;
	/** The hunk above it, by what it is known by; null for the gap above the first. */
	above: string | null;
	/** The hunk below it; null for the gap below the last. */
	below: string | null;
	/** The first line hidden. */
	first: number;
	/** The last line hidden; null below the last hunk until a read has said how long the file is. */
	last: number | null;
	/** How far the old numbering runs behind the new one across the gap. */
	oldOffset: number;
}

/** A read into a gap: the lines it asks for, and where they are drawn once read. */
export interface GapRead {
	/** The gap it reads into, by its key: one read of a gap at a time. */
	gap: string;
	window: LineWindow;
	landing: Landing;
	/** How far the old numbering runs behind the new one where the lines land. */
	oldOffset: number;
}

/** Lines read in around one file's hunks, and how long the file is once a read has said. */
export interface RevealedLines {
	/** By the hunk they are drawn above. */
	above: ReadonlyMap<string, DiffLine[]>;
	/** By the hunk they are drawn below. */
	below: ReadonlyMap<string, DiffLine[]>;
	/** How many lines the file has; null until a read has said. */
	length: number | null;
}

/**
 * What a hunk is known by within its diff: where it starts on each side.
 *
 * Its place in the file's list of hunks is no name for it: another reading
 * of the same file — a story step cut out of it — numbers its hunks afresh.
 * Git's hunks start further down on both sides, one after the other.
 */
export function hunkKey(hunk: DiffHunk): string {
	return `${hunk.old_start}:${hunk.new_start}`;
}

/** How many lines a gap hides; null where that is not known yet. */
export function hiddenIn(gap: ContextGap): number | null {
	return gap.last === null ? null : Math.max(0, gap.last - gap.first + 1);
}

/**
 * The gap above a hunk as it is drawn, below the hunk drawn above it — the
 * top of the file when there is none.
 *
 * Revealed lines are drawn inside the hunks beside them, so the gap is what
 * still lies between one hunk's last line and the next one's first: it
 * closes as lines are revealed, with nothing kept beside the hunks to count.
 */
export function gapAbove(hunk: DiffHunk, above: DiffHunk | undefined): ContextGap {
	return {
		key: hunkKey(hunk),
		above: above ? hunkKey(above) : null,
		below: hunkKey(hunk),
		first: above ? lastNewLine(above) + 1 : 1,
		last: firstNewLine(hunk) - 1,
		oldOffset: hunk.old_start - hunk.new_start
	};
}

/**
 * The gap below the last hunk as it is drawn, up to the end of the file once
 * a read has said where that is; null where nothing can lie below it.
 *
 * Until a read says how long the file is, it may go on below — unless the
 * hunk ends on a line the change touched: the diff carries the unchanged
 * lines after a change wherever the file has them, so a hunk that ends on a
 * change ends the file.
 */
export function gapBelow(last: DiffHunk, length: number | null): ContextGap | null {
	if (length === null && last.lines.at(-1)?.kind !== 'context') return null;
	return {
		key: END_OF_FILE,
		above: hunkKey(last),
		below: null,
		first: lastNewLine(last) + 1,
		last: length,
		oldOffset: lastOldLine(last) - lastNewLine(last)
	};
}

/**
 * The read a widening makes of a gap; null where it reads nothing there.
 *
 * @param longestRead the most lines one read hands back: a read asks for no
 *   more, so every line it asks for comes back, next to the lines it was read from
 */
export function readOf(gap: ContextGap, widening: Widening, longestRead: number): GapRead | null {
	if (hiddenIn(gap) === 0) return null;
	return READS[widening](gap, longestRead);
}

/**
 * The read that brings a line of the file as it stands out of the gap that
 * hides it, as the file is drawn with what was read in: from the hunk nearer
 * it, on to a step past it, so it does not stand at the gap's edge. A line
 * further from both hunks than one read reaches is read toward, and reached
 * by reading again. Null where no gap hides the line.
 */
export function readReaching(
	file: FileToDraw,
	revealed: RevealedLines,
	line: number,
	longestRead: number
): GapRead | null {
	const shown = withRevealed(file, revealed);
	const gaps = shown.hunks.map((hunk, index) => gapAbove(hunk, shown.hunks[index - 1]));
	const last = shown.hunks.at(-1);
	const end = last === undefined ? null : gapBelow(last, revealed.length);
	const hiding = [...gaps, ...(end === null ? [] : [end])].find((gap) => hides(gap, line));
	if (hiding === undefined) return null;
	// Down from the hunk above where there is one and it is the nearer, or the gap runs on past the last hunk
	const { above, below, last: lastHidden } = hiding;
	if (above !== null && (below === null || lastHidden === null || line - hiding.first <= lastHidden - line)) {
		return readDownTo(hiding, above, line, longestRead);
	}
	return below === null || lastHidden === null ? null : readUpTo(hiding, below, lastHidden, line, longestRead);
}

/** Whether a gap hides a line: one below the last hunk hides every line past it until a read says where the file ends. */
function hides(gap: ContextGap, line: number): boolean {
	return line >= gap.first && (gap.last === null || line <= gap.last) && hiddenIn(gap) !== 0;
}

/** The lines down from the hunk above a gap to a step past a line in it, as many as one read hands back. */
function readDownTo(gap: ContextGap, above: string, line: number, longestRead: number): GapRead {
	const furthest = Math.min(line + EXPAND_STEP, gap.first + longestRead - 1);
	const window = { start: gap.first, end: gap.last === null ? furthest : Math.min(gap.last, furthest) };
	return { gap: gap.key, window, landing: { hunk: above, side: 'below' }, oldOffset: gap.oldOffset };
}

/** The lines up from the hunk below a gap to a step before a line in it, as many as one read hands back. */
function readUpTo(gap: ContextGap, below: string, lastHidden: number, line: number, longestRead: number): GapRead {
	const window = { start: Math.max(gap.first, line - EXPAND_STEP, lastHidden - longestRead + 1), end: lastHidden };
	return { gap: gap.key, window, landing: { hunk: below, side: 'above' }, oldOffset: gap.oldOffset };
}

/** How many lines a read asks for. */
export function sizeOf(read: GapRead): number {
	return read.window.end - read.window.start + 1;
}

/** The lines just above the hunk below the gap, read up from it. */
function readUp(gap: ContextGap): GapRead | null {
	if (gap.below === null || gap.last === null) return null;
	const window = { start: Math.max(gap.first, gap.last - EXPAND_STEP + 1), end: gap.last };
	return { gap: gap.key, window, landing: { hunk: gap.below, side: 'above' }, oldOffset: gap.oldOffset };
}

/** The lines just below the hunk above the gap, read down from it: as far as the file goes, where its end is not known. */
function readDown(gap: ContextGap): GapRead | null {
	if (gap.above === null) return null;
	const furthest = gap.first + EXPAND_STEP - 1;
	const window = { start: gap.first, end: gap.last === null ? furthest : Math.min(gap.last, furthest) };
	return { gap: gap.key, window, landing: { hunk: gap.above, side: 'below' }, oldOffset: gap.oldOffset };
}

/**
 * Every hidden line, as many as one read hands back: down from the hunk
 * above, or up to the first hunk where none is above. Unknown where the gap
 * ends, it reads nothing.
 */
function readAll(gap: ContextGap, longestRead: number): GapRead | null {
	if (gap.last === null) return null;
	if (gap.above !== null) {
		const window = { start: gap.first, end: Math.min(gap.last, gap.first + longestRead - 1) };
		return { gap: gap.key, window, landing: { hunk: gap.above, side: 'below' }, oldOffset: gap.oldOffset };
	}
	if (gap.below === null) return null;
	const window = { start: Math.max(gap.first, gap.last - longestRead + 1), end: gap.last };
	return { gap: gap.key, window, landing: { hunk: gap.below, side: 'above' }, oldOffset: gap.oldOffset };
}

/** Each widening's read: up from the hunk below, down from the hunk above, or the whole gap. */
const READS: Record<Widening, (gap: ContextGap, longestRead: number) => GapRead | null> = {
	up: readUp,
	down: readDown,
	all: readAll
};

/**
 * The file as it should be drawn, with revealed lines folded into the hunks.
 *
 * Revealed lines are unchanged context, so putting them inside the hunk they
 * sit beside means line numbering, highlighting and comment anchoring all
 * treat them like any other context line, with nothing to special-case.
 */
export function withRevealed(file: FileToDraw, revealed: RevealedLines): FileToDraw {
	if (revealed.above.size === 0 && revealed.below.size === 0) return file;

	return { ...file, hunks: file.hunks.map((hunk) => withLinesBeside(hunk, revealed)) };
}

/** A hunk with the lines revealed above it before its own, and those revealed below it after, if any were. */
function withLinesBeside(hunk: DiffHunk, revealed: RevealedLines): DiffHunk {
	const key = hunkKey(hunk);
	const above = revealed.above.get(key) ?? [];
	const below = revealed.below.get(key) ?? [];
	if (above.length === 0 && below.length === 0) return hunk;
	return { ...hunk, lines: [...above, ...hunk.lines, ...below] };
}

/**
 * A file of the change whole, from its first line to its last: every line
 * its diff left out read in from the file as the take holds it, between its
 * own changed lines, all in one hunk, so nothing parts what was its hunks.
 *
 * @param linesOfTheTake the file as the take holds it, its every line, the first first
 */
export function withEveryLine(file: DiffFile, linesOfTheTake: readonly string[]): DiffFile {
	const { hunks } = file;
	const last = hunks.at(-1);
	const end = last === undefined ? null : gapBelow(last, linesOfTheTake.length);
	const lines = [
		...hunks.flatMap((hunk, index) => [
			...linesHiddenIn(gapAbove(hunk, hunks[index - 1]), linesOfTheTake),
			...hunk.lines
		]),
		...(end === null ? [] : linesHiddenIn(end, linesOfTheTake))
	];
	return { ...file, hunks: [{ header: NO_HEADER, old_start: FIRST_LINE, new_start: FIRST_LINE, lines }] };
}

/** The lines a gap hides, as unchanged lines read from the file as the take holds it. */
function linesHiddenIn(gap: ContextGap, linesOfTheTake: readonly string[]): DiffLine[] {
	const read = linesOfTheTake.slice(gap.first - FIRST_LINE, gap.last ?? linesOfTheTake.length);
	return toContextLines(gap.first, read, gap.oldOffset);
}

/**
 * Turn fetched text into context lines numbered from `start`.
 *
 * `oldOffset` is how far the old numbering runs behind the new one at this
 * point in the file, so a revealed line carries a number in both gutters
 * like every other context line around it.
 */
export function toContextLines(start: number, lines: string[], oldOffset: number): DiffLine[] {
	return lines.map((content, offset) => ({
		kind: 'context' as const,
		old_number: start + offset + oldOffset,
		new_number: start + offset,
		content
	}));
}

/** The new side's first line in a hunk; for a hunk with none there, where it would be. */
function firstNewLine(hunk: DiffHunk): number {
	return hunk.lines.find((line) => line.new_number !== null)?.new_number ?? hunk.new_start;
}

/** The new side's last line in a hunk; for a hunk with none there, the line before it. */
function lastNewLine(hunk: DiffHunk): number {
	const last = hunk.lines.findLast((line) => line.new_number !== null);
	return last?.new_number ?? hunk.new_start - 1;
}

/** The old side's last line in a hunk; for a hunk with none there, the line before it. */
function lastOldLine(hunk: DiffHunk): number {
	const last = hunk.lines.findLast((line) => line.old_number !== null);
	return last?.old_number ?? hunk.old_start - 1;
}
