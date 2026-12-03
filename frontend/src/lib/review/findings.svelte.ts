/**
 * What the review's rules found on the lines the take on screen added, as the
 * review holds them: each finding already says whether its rule sends it with
 * the round by itself, and a rule the reader turned off finds nothing here.
 * The page holds what the review last said, whole, and finds each file's
 * findings in it, only while they are of the take the page reads.
 */

import type { Finding, TakeFindings } from '$lib/types';

/** What a file, or a line, no rule found anything on holds. */
export const NO_FINDINGS: readonly Finding[] = [];

export class Findings {
	#held: TakeFindings;
	readonly #takeOnScreen: () => number;
	// Asked for each file the tree lists and each line drawn, so grouped once a telling
	readonly #byFile: ReadonlyMap<string, readonly Finding[]>;

	/**
	 * @param found what the review said its rules found as the page opened
	 * @param takeOnScreen the take the page reads, whose findings alone are drawn
	 */
	constructor(found: TakeFindings, takeOnScreen: () => number) {
		this.#held = $state.raw(found);
		this.#takeOnScreen = takeOnScreen;
		this.#byFile = $derived(
			Map.groupBy(this.#held.take === this.#takeOnScreen() ? this.#held.findings : NO_FINDINGS, (found) => found.path)
		);
	}

	/** Take in the findings as the review says they stand now, in place of those held. */
	take(found: TakeFindings): void {
		this.#held = found;
	}

	/** What the rules found in a file of the take on screen, in the order of its lines. */
	inFile(path: string): readonly Finding[] {
		return this.#byFile.get(path) ?? NO_FINDINGS;
	}

	/** What the rules found on a line of a file of the take on screen, numbered on its new side. */
	onLine(path: string, line: number): readonly Finding[] {
		return this.inFile(path).filter((found) => found.line === line);
	}
}
