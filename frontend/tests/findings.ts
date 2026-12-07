/** What the review's rules found, as the review holds it and sends it to the page. */
import type { Finding, LanguageStanding, RuleStanding, SourceStanding, TakeFindings } from '$lib/types';
import { FIRST_TAKE } from './diff';

/** A function defined inside another, on line 1 of a file, its rule sending it by itself, unless a test says otherwise. */
export function finding(given: Partial<Finding> = {}): Finding {
	return {
		fingerprint: 'a1b2c3d4e5f6a7b8-0',
		rule: 'builtin/python/nested-function',
		language: 'Python',
		title: 'Function inside a function',
		path: 'a.py',
		line: 1,
		column: 8,
		words: 'inner',
		message: '`inner` is defined inside another function',
		goes: true,
		rule_sends: true,
		not_useful: false,
		sent_in_round: null,
		...given
	};
}

/** The findings of the take a test opens on, read: none, unless a test says otherwise. */
export function takeFindings(given: Partial<TakeFindings> = {}): TakeFindings {
	return { take: FIRST_TAKE, reading: 'read', findings: [], failed: [], ...given };
}

/** A rule the review runs, finding a function defined inside another, its findings sent by themselves unless a test says. */
export function ruleStanding(given: Partial<RuleStanding> = {}): RuleStanding {
	return {
		id: 'builtin/python/nested-function',
		title: 'Function inside a function',
		catches: 'A helper defined in the body of another function',
		choice: 'send',
		...given
	};
}

/** A source's rules, as the review names it: the review's own, unless a test says otherwise. */
export function sourceStanding(rules: RuleStanding[], given: Partial<SourceStanding> = {}): SourceStanding {
	return { id: 'builtin', name: 'Built in', rules, ...given };
}

/** The sources of a language's rules, as the review names it: Python, unless a test says otherwise. */
export function languageStanding(sources: SourceStanding[], given: Partial<LanguageStanding> = {}): LanguageStanding {
	return { id: 'python', name: 'Python', sources, ...given };
}
