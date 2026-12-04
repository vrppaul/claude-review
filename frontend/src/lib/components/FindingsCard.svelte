<script lang="ts">
	import { useReview } from '$lib/review/context';
	import type { Finding } from '$lib/types';
	import Button from '$lib/ui/Button.svelte';
	import Heading from '$lib/ui/Heading.svelte';
	import Icon from '$lib/ui/Icon.svelte';
	import type { UnderHead } from '$lib/ui/pane';
	import Popover from '$lib/ui/Popover.svelte';
	import Tag from '$lib/ui/Tag.svelte';
	import { rulesBroken } from './findings-said';
	import MarkdownRenderer from './MarkdownRenderer.svelte';

	interface Props {
		/** What the rules found on the line, in the order the review says them. */
		found: [Finding, ...Finding[]];
		/** The line's tag, which the card stands by and gives the keyboard back to. */
		tag: HTMLElement;
		/** Called once the card closes, by Escape, a press outside it or its close. */
		close: () => void;
	}

	let { found, tag, close }: Props = $props();
	const review = useReview();

	// How one rule, and more than one, are said to do what they do
	const ONE_RULE = { whose: 'Its rule', sends: 'sends', shows: 'shows' };
	const MORE_RULES = { whose: 'Their rules', sends: 'send', shows: 'show' };

	const goes = $derived(found.filter((finding) => finding.goes).length);
	// The round each finding a round sent went with
	const sentIn = $derived(found.flatMap((finding) => (finding.sent_in_round === null ? [] : [finding.sent_in_round])));
	// One rule broken, however often, is named; more are counted
	const rules = $derived(rulesBroken(found));
	const heading = $derived(rules.length === 1 ? rules[0] : `${rules.length} rules broken on this line`);
	const under = $derived<UnderHead>({ voice: 'reader', says: goingWithTheRound });

	/**
	 * Close the card and open Settings on its page of rules, on the first rule found here. The line's tag has the
	 * keyboard as Settings opens, so Settings gives it back there as it closes; the card, finding it already in
	 * Settings, leaves it. The rule is read first, as what the card was handed goes with it.
	 */
	function toRules(): void {
		const pointed = found[0].rule;
		tag.focus({ preventScroll: true });
		close();
		review.settingsPane.showRules(pointed);
	}

	/** Which round sent what was found, in words, once one did: the latest, where rounds sent it at different times. */
	function sentSaid(count: number, rounds: readonly number[]): string {
		const sent = rounds.length === count ? 'Sent' : `${rounds.length} of ${count} sent`;
		return `${sent} with round ${Math.max(...rounds)}`;
	}

	/** How many of what was found go with the reader's round by the rules that found them, in words. */
	function goingSaid(rulesCount: number, count: number, byThemselves: number): string {
		const rule = rulesCount === 1 ? ONE_RULE : MORE_RULES;
		const what = count === 1 ? 'it' : 'them';
		if (byThemselves === 0) return `${rule.whose} only ${rule.shows} ${what}`;
		if (byThemselves === count) return `${rule.whose} ${rule.sends} ${what} with your round`;
		return `${byThemselves} of ${count} go with your round by their rules`;
	}
</script>

<!-- Under the card's head, held while what the rules found scrolls under it: how many go with the reader's round -->
{#snippet goingWithTheRound()}
	<Icon name="round" size="xs" />
	<span class="min-w-0 flex-1">
		{sentIn.length === 0 ? goingSaid(rules.length, found.length, goes) : sentSaid(found.length, sentIn)}
	</span>
	<Button tone="quiet" size="xs" testId="finding-set-up-rules" onclick={toRules}>Set up rules</Button>
{/snippet}

<!-- What the rules found on a line, in a card by the line's tag, opened by it or by the words underlined: drawn apart
	from the lines, whose room left undrawn off screen would cut it. Each rule by its name where there are more than
	one, and why, as its detector said it -->
<Popover
	control={tag}
	bind:open={() => true, (opened) => !opened && close()}
	label={heading}
	{heading}
	{under}
	placement="below-start"
	width="wide"
	testId="finding-card"
>
	<ul class="flex flex-col divide-y divide-base-300 px-3">
		{#each found as finding (finding.fingerprint)}
			<li class="flex flex-col gap-1 py-3">
				{#if rules.length > 1}
					<div class="flex items-center justify-between gap-2">
						<Heading tag="h3" heads="list" testId="finding-rule">{finding.title}</Heading>
						{#if finding.goes}
							<Tag tone="reader" title="Its rule sends it with your round" testId="finding-auto">Auto</Tag>
						{/if}
					</div>
				{/if}
				<div data-testid="finding-why">
					<MarkdownRenderer text={finding.message} dense />
				</div>
			</li>
		{/each}
	</ul>
</Popover>
