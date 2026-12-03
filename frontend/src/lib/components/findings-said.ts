/** What the rules found on a line, said in words: the rules broken, each once. */

import type { Finding } from '$lib/types';

/** The rules broken on a line, each by its name once, in the order the review says them. */
export function rulesBroken(found: readonly [Finding, ...Finding[]]): [string, ...string[]] {
	const [first, ...more] = found;
	const named = new Map(
		more.filter((finding) => finding.rule !== first.rule).map((finding) => [finding.rule, finding.title])
	);
	return [first.title, ...named.values()];
}
