/**
 * Who changed each line of a file of the change last, as the review's base
 * holds it, and the history of runs of those lines: each read once, as a
 * file's lines are built or a run's pane opens, and kept for as long as the
 * page lives. The base never moves, so what git said of it holds; the server
 * keeps none of it.
 *
 * Each is asked and kept by the path the diff names its file by, where the
 * server finds the file in the base, and a run by that and its lines.
 */

import { SvelteMap } from 'svelte/reactivity';
import { readBlame, readLineHistory } from '$lib/api/review-api';
import type { BlameRun, LinesChange } from '$lib/types';
import { messageOf } from '$lib/utils/errors';

/** What reading something came to: on its way, read, or why it could not be. */
export type ReadOf<Value> = { kind: 'reading' } | { kind: 'read'; value: Value } | { kind: 'failed'; why: string };

/** Who changed a file's lines last: each line's run by its number in the base. */
export interface BlameDrawn {
	runs: ReadonlyMap<number, BlameRun>;
	/** When it was read: what each commit's age is said against, which a blame read an hour ago still says well. */
	readAt: number;
}

/** How a run of lines came to be: each change, newest first, how many older ones were left out, and when it was read. */
export interface HistoryRead {
	changes: readonly LinesChange[];
	older: number;
	readAt: number;
}

/** Lines of a file as the review's base numbers them, the first and the last among them. */
interface BaseLines {
	first: number;
	last: number;
}

// A read on its way
const READING = { kind: 'reading' } as const;

/** What a run's history is kept by: its file's path, and its lines. */
function runKey(path: string, lines: BaseLines): string {
	return JSON.stringify([path, lines.first, lines.last]);
}

/** Each line of a file's blame by its number in the base, to the run it stands in. */
function runsByLine(runs: readonly BlameRun[]): ReadonlyMap<number, BlameRun> {
	return new Map(
		runs.flatMap((run) => Array.from({ length: run.last - run.first + 1 }, (_, offset) => [run.first + offset, run]))
	);
}

/**
 * Read something into a table under its key, unless it is read or on its way: again where its read failed.
 *
 * @param read ask the review, and make of its answer what is kept
 */
async function readInto<Value>(
	reads: SvelteMap<string, ReadOf<Value>>,
	key: string,
	read: () => Promise<Value>
): Promise<void> {
	const kept = reads.get(key);
	if (kept !== undefined && kept.kind !== 'failed') return;
	reads.set(key, READING);
	try {
		reads.set(key, { kind: 'read', value: await read() });
	} catch (error) {
		reads.set(key, { kind: 'failed', why: messageOf(error) });
	}
}

/** A file's blame as it is drawn, out of what the review said. */
async function blameDrawn(path: string): Promise<BlameDrawn> {
	const blame = await readBlame(path);
	return { runs: runsByLine(blame.runs), readAt: Date.now() };
}

/** A run's history as its pane shows it, out of what the review said. */
async function historyRead(path: string, lines: BaseLines): Promise<HistoryRead> {
	const history = await readLineHistory(path, lines.first, lines.last);
	return { changes: history.changes, older: history.older, readAt: Date.now() };
}

export class LinesBlame {
	readonly #blames = new SvelteMap<string, ReadOf<BlameDrawn>>();
	readonly #histories = new SvelteMap<string, ReadOf<HistoryRead>>();

	/** What reading a file's blame came to; on its way until it is asked for. */
	blameOf(path: string): ReadOf<BlameDrawn> {
		return this.#blames.get(path) ?? READING;
	}

	/** Read a file's blame, unless it is read or on its way: again where its read failed. Done once it is read. */
	async readBlameOf(path: string): Promise<void> {
		await readInto(this.#blames, path, () => blameDrawn(path));
	}

	/** What reading the history of a run of a file's lines came to; on its way until it is asked for. */
	historyOf(path: string, lines: BaseLines): ReadOf<HistoryRead> {
		return this.#histories.get(runKey(path, lines)) ?? READING;
	}

	/** Read the history of a run of a file's lines, unless it is read or on its way: again where its read failed. */
	readHistoryOf(path: string, lines: BaseLines): void {
		void readInto(this.#histories, runKey(path, lines), () => historyRead(path, lines));
	}
}
