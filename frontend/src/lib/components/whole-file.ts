/**
 * Which file of the change offers to be read whole, apart from the change's
 * files: one whose diff hides lines of it. Its bar offers it, and its key
 * does it, so the two ask here.
 */

import type { Review } from '$lib/review/review.svelte';
import type { DiffFile, FileStatus } from '$lib/types';

// Whether the diff of a file that became so may hide lines of it: one changed in place or moved and changed may;
// an added file's diff is the file whole, and a deleted one leaves no file to read
const MAY_HIDE_LINES: Record<FileStatus, boolean> = { modified: true, renamed: true, added: false, deleted: false };

/**
 * Whether a file of the change offers to be read whole: a diff's file whose
 * diff hides lines of it, its changed lines among them, while its lines are
 * not folded away.
 */
export function offersTheWholeFile(review: Review, file: DiffFile): boolean {
	return (
		review.mode === 'diff' &&
		MAY_HIDE_LINES[file.status] &&
		file.hunks.length > 0 &&
		!review.reading.isFolded(file.path)
	);
}
