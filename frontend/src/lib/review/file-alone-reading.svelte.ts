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
import { drawnByTheChange, threadsInFilesOrder, whereRead } from '$lib/review/files-way';
import { type Drawn, fileSectionKey, placeInLines, type PlaceRead, type ReadingView } from '$lib/review/reading-view';
import type { ReviewDiff } from '$lib/review/review-diff.svelte';
import type { Threads } from '$lib/review/threads.svelte';
import type { DiffFile, FileOfTakeResponse, FileToDraw, Thread } from '$lib/types';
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
	/** Whether the review's own change holds the file, whose change is then drawn in it. */
	ofTheChange: boolean;
	/** The take it was read at. */
	take: number;
	outcome: FileAloneRead;
}

// A read on its way
const READING: FileAloneRead = { kind: 'reading' };

/** A file of the take as a section of lines draws it: its every line a line of its new side, or none and why. */
function asDrawn({ path, hunks, unshown, commentable }: FileOfTakeResponse): FileToDraw {
	return { path, hunks, unshown, old_mode: null, new_mode: null, commentable };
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
 * What a read came to, as it is drawn: a file of the change whole, its
 * change drawn among the lines read, where the review reads its lines.
 */
function withItsChange(outcome: FileAloneRead | null, change: DiffFile | null): FileAloneRead | null {
	if (outcome?.kind !== 'read' || change === null || outcome.file.unshown !== null) return outcome;
	const linesOfTheTake = outcome.file.hunks.flatMap((hunk) => hunk.lines.map((line) => line.content));
	return { kind: 'read', file: withEveryLine(change, linesOfTheTake) };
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
	// The change's file read alone, as the diff on screen has it
	readonly #change = $derived.by(() => this.#changeOf(this.#held));
	// What reading it came to, as it is drawn
	readonly #outcome = $derived.by(() => withItsChange(this.#held?.outcome ?? null, this.#change));
	// Settled once the read last asked for is, for whoever waits to go to a place in the file
	#settled: Promise<void> = Promise.resolve();

	/**
	 * @param diff the review's own diff, which says whether the file is one of the change, and draws its change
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

	/** Whether the file read alone, or read so last, is one of the change, its change drawn in it. */
	get ofTheChange(): boolean {
		return this.#held?.ofTheChange ?? false;
	}

	/** The change's file read alone, as the diff on screen has it; null for any other, or one it leaves out. */
	get change(): DiffFile | null {
		return this.#change;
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
			ofTheChange: this.#diff.holds(path),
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

	/**
	 * Every thread read in this file: under its line, or at its head where its
	 * lines are not drawn; in a file of the change, every one its change draws.
	 */
	sectionOf(lines: ThreadLines): string | null {
		const readHere = this.ofTheChange
			? drawnByTheChange(lines, this.#diff)
			: whereRead(lines, this.#diff) === 'in-its-file-alone';
		return readHere ? this.sectionOfFile(lines.file) : null;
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
		return held.take === this.#diff.takeOnScreen || (!held.ofTheChange && !this.#diff.holds(held.path));
	}

	/** The change's file a read is of, as the diff on screen has it; null for a file outside the change. */
	#changeOf(held: HeldRead | null): DiffFile | null {
		if (held === null || !held.ofTheChange) return null;
		return this.#diff.files.find((file) => file.path === held.path) ?? null;
	}
}
