/**
 * Which file of the change offers to say who changed each of its lines last,
 * and on which it says so: the file's bar offers it, and its lines draw it,
 * so both ask here.
 */

import type { Review } from '$lib/review/review.svelte';
import type { DiffFile } from '$lib/types';
import { offersTheWholeFile } from './whole-file';

/**
 * Whether a file of the change offers its blame: one that offers to be read
 * whole, whose lines the diff hides and so stand among lines nobody changed
 * here; and only while the diff is read against the review's own base,
 * whose lines are what blame is read of. A narrower base numbers the old side
 * by a round's tree, which no commit wrote.
 */
export function offersBlame(review: Review, file: DiffFile): boolean {
	return offersTheWholeFile(review, file) && !review.diff.narrowed;
}

/** Whether a file shows its blame: where it offers it, as the reader chose for it, or else as their setting says. */
export function showsBlame(review: Review, file: DiffFile): boolean {
	const everyFile = review.settings.current.blame_every_file;
	return offersBlame(review, file) && (review.reading.blameChosen(file.path) ?? everyFile);
}
