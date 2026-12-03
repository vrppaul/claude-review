/** What the rules found on a line, said in words: the rules broken, each once, and how many go with the round. */

import type { Finding } from '$lib/types';

/** The rules broken on a line, each by its name once, in the order the review says them. */
export function rulesBroken(found: readonly [Finding, ...Finding[]]): [string, ...string[]] {
	const [first, ...more] = found;
	return [first.title, ...new Set(more.map((finding) => finding.title).filter((title) => title !== first.title))];
}
