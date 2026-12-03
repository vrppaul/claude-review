/**
 * A file read alone in place of the change's files: whole, from its first
 * line to its last, so scrolling never leads into another file. One the
 * change did not touch is read as the take holds it; one of the change with
 * its change drawn in it, every line its diff left out read in. One the
 * review reads no lines of says why in their place.
 *
 * The reader comes here to read what the change left — a use the agent
 * forgot — or a changed file its diff cuts short, and comments on it as on
 * any line. It is read as Files, the way the reader chose, so n and p walk
 * on from it through every thread of the files. The file comes on screen at
 * once and reads itself here, in one read: what the take holds of it is read
 * only once the reader opens it.
 */

import { readFileOfTake } from '$lib/api/review-api';
import type { ThreadLines } from '$lib/anchors/views';
import type { FileSections } from '$lib/dom/file-sections';
import type { KeyboardOnReturn, ReadingPlace } from '$lib/dom/reading-place';
import {
	againstTheChange,
	drawnByTheChange,
	type FileAgainstTheChange,
	threadsInFilesOrder,
	whereRead
} from '$lib/review/files-way';
import { type Drawn, fileSectionKey, placeInLines, type PlaceRead, type ReadingView } from '$lib/review/reading-view';
import type { ReviewDiff } from '$lib/review/review-diff.svelte';
import type { Threads } from '$lib/review/threads.svelte';
import type { FileOfTakeResponse, FileToDraw, Thread } from '$lib/types';
import { hasLinesToDraw } from '$lib/utils/drawn-file';
import { messageOf } from '$lib/utils/errors';
import { withEveryLine } from '$lib/utils/expansions';
import { namesTheFileAsItStands } from '$lib/utils/line-places';

/** What reading the file came to: on its way, the file, or why it could not be read. */
type FileAloneRead = { kind: 'reading' } | { kind: 'read'; file: FileToDraw } | { kind: 'failed'; why: string };

/**
 * The file read alone, and what reading it came to. A file the change does
 * not touch is the pinned base's own in every take, so it is read once, and
 * again only at Try again; one of the change is read again for each take.
 */
interface HeldRead {
	path: string;
	/** Whether the read holds in every take: one of a file the change did not touch as it was read. */
	lastsEveryTake: boolean;
	/** The take it was read at. */
	take: number;
	outcome: FileAloneRead;
}

// A read on its way
const READING: FileAloneRead = { kind: 'reading' };

/**
 * A file of the take as a section of lines draws it: its every line a line of its new side, or none and why. Its one
 * hunk starts at its first line, and so is its side highlighted whole: nothing is read whole besides.
 */
function asDrawn({ path, hunks, unshown, commentable }: FileOfTakeResponse): FileToDraw {
	return { path, hunks, unshown, old_mode: null, new_mode: null, old_blob: null, new_blob: null, commentable };
}

/** Read a file of the take on screen, and say what that came to. */
async function outcomeOfReading(path: string): Promise<FileAloneRead> {
	try {
		return { kind: 'read', file: asDrawn(await readFileOfTake(path)) };
	} catch (error) {
		return { kind: 'failed', why: messageOf(error) };
	}
}

/**
 * What a read came to, as it is drawn: a file the diff on screen changes
 * whole, its change drawn among the lines read, where the review reads its
 * lines; any other as it stands.
 */
function withItsChange(outcome: FileAloneRead | null, against: FileAgainstTheChange | null): FileAloneRead | null {
	if (outcome?.kind !== 'read' || against?.kind !== 'changed' || outcome.file.unshown !== null) return outcome;
	const linesOfTheTake = outcome.file.hunks.flatMap((hunk) => hunk.lines.map((line) => line.content));
	return { kind: 'read', file: withEveryLine(against.change, linesOfTheTake) };
}

/**
 * Whether a file read alone draws a thread on its lines, by what it is
 * against the change: one the change did not touch, each one read in it; one
 * the diff on screen changes, each one that change draws; one drawn as it
 * stands, every one, under its line or at its head.
 */
function drawsThreadOn(against: FileAgainstTheChange, lines: ThreadLines, diff: ReviewDiff): boolean {
	switch (against.kind) {
		case 'outside-the-change':
			return whereRead(lines, diff) === 'in-its-file-alone';
		case 'changed':
			return drawnByTheChange(lines, diff);
		case 'left-out-by-the-base':
		case 'changed-in-whitespace-alone':
			return true;
	}
}

export class FileAloneReading implements ReadingView {
	readonly name = 'file-alone';
	readonly readAs = 'files';
	readonly #diff: ReviewDiff;
	readonly #threads: Threads;
	// The section the file is drawn in, which says where the reader reads and takes them back there
	readonly #sections: FileSections;
	// Which file is read alone, and what reading it came to; none until the reader opens one
	#held = $state.raw<HeldRead | null>(null);
	// What the file read alone is against the change, as `againstTheChange` decides it
	readonly #against = $derived.by(() => {
		const path = this.#held?.path;
		return path === undefined ? null : againstTheChange(path, this.#diff);
	});
	// What reading it came to, as it is drawn
	readonly #outcome = $derived.by(() => withItsChange(this.#held?.outcome ?? null, this.#against));
	// Settled once the read last asked for is, for whoever waits to go to a place in the file
	#settled: Promise<void> = Promise.resolve();

	/**
	 * @param diff the review's own diff, which says what the file is against the change, and draws its change
	 * @param threads the threads, some on this file
	 * @param sections where the file's section announces itself
	 */
	constructor(diff: ReviewDiff, threads: Threads, sections: FileSections) {
		this.#diff = diff;
		this.#threads = threads;
		this.#sections = sections;
	}

	/** The file read alone, or read so last; null until the reader opens one. */
	get path(): string | null {
		return this.#held?.path ?? null;
	}

	/** What the file read alone, or read so last, is against the change; null until the reader opens one. */
	get againstTheChange(): FileAgainstTheChange | null {
		return this.#against;
	}

	/** Whether the file read alone was one the change did not touch as it was read, and the change holds it now. */
	get cameIntoTheChange(): boolean {
		const held = this.#held;
		return held !== null && held.lastsEveryTake && this.#diff.holds(held.path);
	}

	/** Whether what was read of the file read alone may be stale: a file of the change, read at an earlier take. */
	get outdated(): boolean {
		const held = this.#held;
		return held !== null && !this.#readForTheTake(held);
	}

	/** What reading that file came to, a file of the change drawn with its change; null until the reader opens one. */
	get outcome(): FileAloneRead | null {
		return this.#outcome;
	}

	/**
	 * Read a file alone, and settle once it is read: at once where it is read
	 * already for the take on screen, or on its way; anew where it is another
	 * file, its read failed, or the take outdated it.
	 */
	open(path: string): Promise<void> {
		const held = this.#held;
		if (held?.path === path && held.outcome.kind !== 'failed' && this.#readForTheTake(held)) return this.#settled;
		const asked: HeldRead = {
			path,
			lastsEveryTake: !this.#diff.holds(path),
			take: this.#diff.takeOnScreen,
			outcome: READING
		};
		this.#held = asked;
		this.#settled = this.#read(asked);
		return this.#settled;
	}

	/** Its lines, where the file read has any to draw, which take comments; and the threads of the files, which n and p walk from here. */
	drawn(): Drawn {
		const file = this.#file();
		return { lines: file !== null && hasLinesToDraw(file), threads: this.threadsInOrder().length > 0 };
	}

	/** Its one section, once the file is read. */
	sectionKeys(): string[] {
		const file = this.#file();
		return file === null ? [] : [fileSectionKey(file.path)];
	}

	/** As the Files way of reading walks them (`threadsInFilesOrder`). */
	threadsInOrder(): Thread[] {
		return threadsInFilesOrder(this.#threads, this.#diff);
	}

	/** Every thread this file draws (`drawsThreadOn`). */
	sectionOf(lines: ThreadLines): string | null {
		const against = this.#against;
		return against !== null && drawsThreadOn(against, lines, this.#diff) ? this.sectionOfFile(lines.file) : null;
	}

	sectionOfFile(path: string): string | null {
		return path === this.path ? fileSectionKey(path) : null;
	}

	/** Nothing of a file read alone is folded. */
	unfold(): void {
		// Every line the file shows is drawn
	}

	/** Every line the file shows is drawn; one that shows none is gone to all the same, to say why. */
	drawLine(path: string): Promise<string | null> {
		return Promise.resolve(this.sectionOfFile(path));
	}

	placeRead(section?: string): PlaceRead | null {
		const place = this.#sections.readingPlace(namesTheFileAsItStands, section);
		return place === null ? null : placeInLines(this.#sections, place);
	}

	/**
	 * Open the file read from alone again, and put the reader back on the
	 * place once it is read. The view draws the file whatever the read came
	 * to, its failure said in place, so it can always draw the place.
	 */
	async returnTo(place: ReadingPlace, keyboard: KeyboardOnReturn): Promise<boolean> {
		// What a view of files whole knows a section by is its file's path
		await this.open(place.within);
		this.#sections.goBackTo(place, keyboard);
		return true;
	}

	/** Read the file asked for, and hold what that came to while it is still the read last asked for. */
	async #read(asked: HeldRead): Promise<void> {
		const outcome = await outcomeOfReading(asked.path);
		if (this.#held === asked) this.#held = { ...asked, outcome };
	}

	/** The file as it is drawn; null while it is on its way, or once its read failed. */
	#file(): FileToDraw | null {
		const outcome = this.#outcome;
		return outcome?.kind === 'read' ? outcome.file : null;
	}

	/**
	 * Whether a read holds the file as the take on screen does: one the change
	 * did not touch, in every take it still does not; one of the change, only
	 * in the take it was read at.
	 */
	#readForTheTake(held: HeldRead): boolean {
		return held.take === this.#diff.takeOnScreen || (held.lastsEveryTake && !this.#diff.holds(held.path));
	}
}
