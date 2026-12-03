/**
 * The Settings pane: whether it is open, on which of its pages, and the rule
 * a finding's card opened it on. Held by the review, so a card can open it
 * on its page of rules.
 */

/** A page of the Settings pane: the settings, or every rule the review runs. */
export type SettingsPage = 'settings' | 'rules';

export class SettingsPane {
	#open = $state(false);
	#page = $state<SettingsPage>('settings');
	// The rule a finding's card opened the pane on, brought into sight on its page of rules
	#pointed = $state<string | null>(null);

	get open(): boolean {
		return this.#open;
	}

	get page(): SettingsPage {
		return this.#page;
	}

	get pointed(): string | null {
		return this.#pointed;
	}

	/** Open or close it from its control; closed, it opens next on its settings. */
	setOpen(open: boolean): void {
		this.#open = open;
		if (open) return;
		this.#page = 'settings';
		this.#pointed = null;
	}

	/** Go to its page of rules, on one of them where a card asked of it. */
	showRules(pointed: string | null): void {
		this.#page = 'rules';
		this.#pointed = pointed;
		this.#open = true;
	}

	/** The card's rule is in sight on the page of rules: no later read brings it there again. */
	sighted(): void {
		this.#pointed = null;
	}

	/** Back from its page of rules to its settings. */
	showSettings(): void {
		this.#page = 'settings';
		this.#pointed = null;
	}
}
