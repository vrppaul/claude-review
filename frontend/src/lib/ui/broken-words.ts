/**
 * The words a rule of the review found breaking it, where they stand in a
 * line of code: underlined in the warning's wave, as an editor marks them,
 * laid into the line's highlighted markup by `markedBroken`, so only the
 * library lays its class. A press on them is the page's to answer, found by
 * their role.
 */

import { markRanges, type TextRange } from '$lib/utils/markup-marks';

// The class the words are drawn in, in the library's stylesheet
const BROKEN_MARK = 'cr-ui-broken-words';
/** What the words are known by where the page answers a press on them. */
export const BROKEN_WORDS_ROLE = 'broken-words';

/** A line's highlighted markup with the stretches of its words that break a rule underlined. */
export function markedBroken(markup: string, stretches: TextRange[]): string {
	return markRanges(markup, stretches, BROKEN_MARK, BROKEN_WORDS_ROLE);
}
