/**
 * What the review's rules found on the lines the take on screen added, as the
 * review holds them: each finding already says whether it goes with the
 * round, as the reader chose or its rule says, whether the reader called it
 * not useful, and the round that sent it; a rule the reader turned off finds
 * nothing here. The page holds what the review last said, whole, and finds
 * each file's findings in it, only while they are of the take the page reads.
 */

import type { Finding, TakeFindings } from '$lib/types';

/** What a file, or a line, no rule found anything on holds. */
export const NO_FINDINGS: readonly Finding[] = [];
/** What a line holds on to that the reader called not useful, by fingerprint: nothing, where no card of it is open. */
export const HOLDING_NONE: readonly string[] = [];

export class Findings {
	#held: TakeFindings;
	readonly #takeOnScreen: () => number;
	// Of the take on screen: asked for each file the tree lists and each line drawn, so grouped once a telling
	readonly #onScreen: readonly Finding[];
	readonly #byFile: ReadonlyMap<string, readonly Finding[]>;
	readonly #usefulByFile: ReadonlyMap<string, readonly Finding[]>;
	// Counted on Send and listed in its pane, each time either draws
	readonly #going: readonly Finding[];
	readonly #sent: readonly Finding[];

	/**
	 * @param found what the review said its rules found as the page opened
	 * @param takeOnScreen the take the page reads, whose findings alone are drawn
	 */
	constructor(found: TakeFindings, takeOnScreen: () => number) {
		this.#held = $state.raw(found);
		this.#takeOnScreen = takeOnScreen;
		this.#onScreen = $derived(this.#held.take === this.#takeOnScreen() ? this.#held.findings : NO_FINDINGS);
		this.#byFile = $derived(Map.groupBy(this.#onScreen, (found) => found.path));
		this.#usefulByFile = $derived(
			Map.groupBy(
				this.#onScreen.filter((found) => !found.not_useful),
				(found) => found.path
			)
		);
		this.#going = $derived(this.#onScreen.filter((found) => found.goes));
		this.#sent = $derived(this.#onScreen.filter((found) => found.sent_in_round !== null));
	}

	/** Take in the findings as the review says they stand now, in place of those held. */
	take(found: TakeFindings): void {
		this.#held = found;
	}

	/** What the rules found in a file of the take on screen, in the order of its lines, but what is not useful. */
	inFile(path: string): readonly Finding[] {
		return this.#usefulByFile.get(path) ?? NO_FINDINGS;
	}

	/**
	 * What the rules found on a line of a file of the take on screen, numbered on its new side: none the reader
	 * called not useful, but those the line holds on to while their card is open.
	 */
	onLine(path: string, line: number, holding: readonly string[]): readonly Finding[] {
		return (this.#byFile.get(path) ?? NO_FINDINGS).filter(
			(found) => found.line === line && (!found.not_useful || holding.includes(found.fingerprint))
		);
	}

	/** What goes with the reader's next round, in the order of the diff. */
	get going(): readonly Finding[] {
		return this.#going;
	}

	/** What rounds sent, in the order of the diff: what went stays said, whatever the reader called it after. */
	get sent(): readonly Finding[] {
		return this.#sent;
	}
}
