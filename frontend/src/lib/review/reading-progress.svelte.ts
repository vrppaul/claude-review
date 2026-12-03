/**
 * How far the reader has got through the files: which are done, which are
 * folded away, and on which they chose to see who changed each line last.
 *
 * Marking a file viewed folds it, which is why the two are separate: a
 * folded file can still be unread, and a viewed one can be opened again.
 */

import { SvelteMap, SvelteSet } from 'svelte/reactivity';

import type { FilesRead } from '$lib/drafts/draft-shapes';
import type { ChangesSince } from '$lib/types';

export class ReadingProgress {
	readonly #viewed: SvelteSet<string>;
	readonly #folded: SvelteSet<string>;
	// Whether the reader chose to see a file's blame, where they chose otherwise than their setting for every file said
	// as they chose: a press that agrees with it is no choice, and the file follows the setting from then on
	readonly #blame: SvelteMap<string, boolean>;

	/** @param kept how far the reader had got in an unsent review of the same thing */
	constructor(kept: FilesRead) {
		this.#viewed = new SvelteSet(kept.viewed);
		this.#folded = new SvelteSet(kept.folded);
		this.#blame = new SvelteMap(Object.entries(kept.blame));
	}

	/** How far the reader has got, as the draft keeps it. */
	get kept(): FilesRead {
		return { viewed: [...this.#viewed], folded: [...this.#folded], blame: Object.fromEntries(this.#blame) };
	}

	/** Whether the reader chose to see who changed a file's lines last; none where they never chose for it. */
	blameChosen(path: string): boolean | undefined {
		return this.#blame.get(path);
	}

	/**
	 * Choose whether to see who changed a file's lines last: against the setting for every file, a choice of the
	 * file's own; as the setting says, none, the file following the setting again.
	 */
	chooseBlame(path: string, shown: boolean, everyFile: boolean): void {
		if (shown === everyFile) this.#blame.delete(path);
		else this.#blame.set(path, shown);
	}

	get viewedCount(): number {
		return this.#viewed.size;
	}

	isViewed(path: string): boolean {
		return this.#viewed.has(path);
	}

	isFolded(path: string): boolean {
		return this.#folded.has(path);
	}

	/** Finishing with a file folds it away; opening it again brings the body back. */
	setViewed(path: string, viewed: boolean): void {
		setMembership(this.#viewed, path, viewed);
		setMembership(this.#folded, path, viewed);
	}

	toggleViewed(path: string): void {
		this.setViewed(path, !this.#viewed.has(path));
	}

	toggleFolded(path: string): void {
		setMembership(this.#folded, path, !this.#folded.has(path));
	}

	unfold(path: string): void {
		this.#folded.delete(path);
	}

	/**
	 * Take the tick off what a retake rewrote, and bring it back into view.
	 *
	 * No `changes` is not no change: it says there was no way to tell — and
	 * then no tick can be trusted, so they all go. A file that loses its tick
	 * is unfolded with it, or it would sit there closed and read as read.
	 */
	forgetRewritten(changes: ChangesSince | null): void {
		if (changes === null) {
			this.#viewed.clear();
			this.#folded.clear();
			return;
		}
		for (const path of changes.paths) {
			this.#viewed.delete(path);
			this.#folded.delete(path);
		}
	}
}

function setMembership(set: SvelteSet<string>, path: string, member: boolean): void {
	if (member) set.add(path);
	else set.delete(path);
}
