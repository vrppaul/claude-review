/**
 * The rules the review's detectors run, as Settings lists them, and what the
 * reader chose each one's findings do. Read each time Settings comes to them:
 * a choice is the reader's in every review, made in another one too. The
 * review keeps each choice and shows the pages the findings again.
 */

import { chooseRule, readRules } from '$lib/api/review-api';
import type { LanguageStanding, RuleChoice, RuleStanding, RulesStanding } from '$lib/types';
import { messageOf } from '$lib/utils/errors';
import type { ReadOf } from '$lib/utils/read-of';

/** A choice the review could not keep: the rule, and why. */
export interface ChoiceFailed {
	rule: string;
	why: string;
}

export class Rules {
	#standing = $state.raw<ReadOf<readonly LanguageStanding[]>>({ kind: 'reading' });
	#all = $derived(
		this.#standing.kind === 'read'
			? this.#standing.value.flatMap((language) => language.sources.flatMap((source) => source.rules))
			: []
	);
	#choiceFailed = $state.raw<ChoiceFailed | null>(null);
	// How many times the rules were asked for, a read or a choice: only the latest answer is taken
	#asked = 0;

	/** What reading them came to: on their way, read by language and source, or why they could not be. */
	get standing(): ReadOf<readonly LanguageStanding[]> {
		return this.#standing;
	}

	/** Every rule read, whatever its language and source: none until they are read. */
	get all(): readonly RuleStanding[] {
		return this.#all;
	}

	/** The last choice the review could not keep, said under its rule until another is made. */
	get choiceFailed(): ChoiceFailed | null {
		return this.#choiceFailed;
	}

	/** Read them as the review says they stand now. */
	async read(): Promise<void> {
		const asked = ++this.#asked;
		try {
			this.#take(asked, await readRules());
		} catch (error) {
			if (asked === this.#asked) this.#standing = { kind: 'failed', why: messageOf(error) };
		}
	}

	/** Keep what the reader chose a rule's findings do, and hold the rules as the review then says they stand. */
	async choose(rule: string, choice: RuleChoice): Promise<void> {
		const asked = ++this.#asked;
		this.#choiceFailed = null;
		try {
			this.#take(asked, await chooseRule(rule, choice));
		} catch (error) {
			if (asked === this.#asked) this.#choiceFailed = { rule, why: messageOf(error) };
		}
	}

	/** The rules as an answer says them, unless a later ask was sent since: its answer is the one that stands. */
	#take(asked: number, answer: RulesStanding): void {
		if (asked === this.#asked) this.#standing = { kind: 'read', value: answer.languages };
	}
}
