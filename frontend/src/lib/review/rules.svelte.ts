/**
 * The rules the review's detectors run, as Settings lists them, and what the
 * reader chose each one's findings do. Read each time Settings comes to them:
 * a choice is the reader's in every review, made in another one too. The
 * review keeps each choice and shows the pages the findings again.
 */

import { chooseRule, readRules } from '$lib/api/review-api';
import type { ReadOf } from '$lib/review/lines-blame.svelte';
import type { RuleChoice, RuleStanding } from '$lib/types';
import { messageOf } from '$lib/utils/errors';

export class Rules {
	#standing = $state.raw<ReadOf<readonly RuleStanding[]>>({ kind: 'reading' });

	/** What reading them came to: on their way, read, or why they could not be. */
	get standing(): ReadOf<readonly RuleStanding[]> {
		return this.#standing;
	}

	/** Read them as the review says they stand now. */
	async read(): Promise<void> {
		await this.#take(readRules());
	}

	/** Keep what the reader chose a rule's findings do, and hold the rules as the review then says they stand. */
	async choose(rule: string, choice: RuleChoice): Promise<void> {
		await this.#take(chooseRule(rule, choice));
	}

	async #take(answer: Promise<{ rules: RuleStanding[] }>): Promise<void> {
		try {
			this.#standing = { kind: 'read', value: (await answer).rules };
		} catch (error) {
			this.#standing = { kind: 'failed', why: messageOf(error) };
		}
	}
}
