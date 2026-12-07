/**
 * What the rules found, as the round's pane lists it: by the round it went
 * with, rounds first in the order they went and what goes with the next one
 * last, as the comments stand; within each, by the rule broken, each place in
 * the order of the diff.
 */

import type { Finding } from '$lib/types';

/** One rule's findings in a round: its name, its language, and each place it was broken. */
interface RuleBroken {
	rule: string;
	title: string;
	language: string;
	/** Whether its language is said: where another rule of the round shares its name, the same rule in another. */
	languageSaid: boolean;
	places: readonly Finding[];
}

/** What went with one round, or goes with the next: how many, by rule. */
export interface FoundForRound {
	/** The round it went with; null for what goes with the next, which no round sent yet. */
	round: number | null;
	count: number;
	rules: readonly RuleBroken[];
}

/** What went with each round, and what goes with the next: each finding by the round that sent it, none yet. */
export function foundByRound(found: readonly Finding[]): FoundForRound[] {
	return [...Map.groupBy(found, (finding) => finding.sent_in_round).entries()]
		.toSorted(([first], [second]) => roundOrder(first) - roundOrder(second))
		.map(([round, inRound]) => ({ round, count: inRound.length, rules: byRule(inRound) }));
}

/** Where a round stands among the rounds: in the order they went, the next one after all of them. */
function roundOrder(round: number | null): number {
	return round ?? Number.POSITIVE_INFINITY;
}

/** Findings by the rule they broke, in the order each rule is first met. */
function byRule(found: readonly Finding[]): RuleBroken[] {
	const rules = new Map<string, Omit<RuleBroken, 'languageSaid'>>();
	for (const finding of found) {
		const before = rules.get(finding.rule)?.places ?? [];
		const { rule, title, language } = finding;
		rules.set(rule, { rule, title, language, places: [...before, finding] });
	}
	const titles = [...rules.values()].map((broken) => broken.title);
	return [...rules.values()].map((broken) => ({
		...broken,
		languageSaid: titles.filter((title) => title === broken.title).length > 1
	}));
}
