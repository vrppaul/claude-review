<script lang="ts">
	import { SvelteMap } from 'svelte/reactivity';
	import { callFindingNotUseful, chooseFindingGoes } from '$lib/api/review-api';
	import { useReview } from '$lib/review/context';
	import type { Finding } from '$lib/types';
	import Button from '$lib/ui/Button.svelte';
	import Failure from '$lib/ui/Failure.svelte';
	import Heading from '$lib/ui/Heading.svelte';
	import Icon from '$lib/ui/Icon.svelte';
	import type { UnderHead } from '$lib/ui/pane';
	import Popover from '$lib/ui/Popover.svelte';
	import Tag from '$lib/ui/Tag.svelte';
	import TakenBackWords from '$lib/ui/TakenBackWords.svelte';
	import { messageOf } from '$lib/utils/errors';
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

	const goes = $derived(found.filter((finding) => finding.goes).length);
	// The round each finding a round sent went with
	const sentIn = $derived(found.flatMap((finding) => (finding.sent_in_round === null ? [] : [finding.sent_in_round])));
	// One rule broken, however often, is named; more are counted
	const rules = $derived(rulesBroken(found));
	const heading = $derived(rules.length === 1 ? rules[0] : `${rules.length} rules broken on this line`);
	const under = $derived<UnderHead>({ voice: 'reader', says: goingWithTheRound });
	// Why the review could not keep what the reader last chose for a finding, by its fingerprint, until they choose again
	const failed = new SvelteMap<string, string>();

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

	/**
	 * Ask the review to keep what the reader chose for a finding; it tells every page the findings as they then stand,
	 * and this card draws them. Why it could not is said under the finding until the reader chooses again.
	 */
	async function keepChoice(finding: Finding, choosing: Promise<void>): Promise<void> {
		failed.delete(finding.fingerprint);
		try {
			await choosing;
		} catch (error) {
			failed.set(finding.fingerprint, messageOf(error));
		}
	}

	/** Which round sent what was found, in words, once one did: the latest, where rounds sent it at different times. */
	function sentSaid(count: number, rounds: readonly number[]): string {
		const sent = rounds.length === count ? 'Sent' : `${rounds.length} of ${count} sent`;
		return `${sent} with round ${Math.max(...rounds)}`;
	}

	/** How many of what was found go with the reader's round, as they chose or its rules say, in words. */
	function goingSaid(count: number, going: number): string {
		if (count === 1) return going === 1 ? 'Goes with your round' : 'Stays out of your round';
		if (going === 0) return 'None go with your round';
		if (going === count) return 'All go with your round';
		return `${going} of ${count} go with your round`;
	}
</script>

<!-- Under the card's head, held while what the rules found scrolls under it: how many go with the reader's round -->
{#snippet goingWithTheRound()}
	<Icon name="round" size="xs" />
	<span class="min-w-0 flex-1">
		{sentIn.length === 0 ? goingSaid(found.length, goes) : sentSaid(found.length, sentIn)}
	</span>
	<Button tone="quiet" size="xs" testId="finding-set-up-rules" onclick={toRules}>Set up rules</Button>
{/snippet}

<!-- What the reader may do with one finding, under why it was found: send it with their round or keep it back, unless
	a round sent it; call it not useful, which hides it from the line once the card closes, or take that back -->
{#snippet acts(finding: Finding)}
	<div class="mt-1 flex items-center gap-2">
		{#if finding.not_useful}
			<span class="cr-faint min-w-0 flex-1 text-xs">Hidden from this review once the card closes</span>
		{:else if finding.sent_in_round !== null}
			<!-- Where the card holds this finding alone, the line under its head says the round -->
			{#if found.length > 1}
				<span class="cr-faint text-xs">Sent with round {finding.sent_in_round}</span>
			{/if}
		{:else}
			<Button
				tone="secondary"
				size="xs"
				testId="finding-send"
				aria-pressed={finding.goes}
				onclick={() => keepChoice(finding, chooseFindingGoes(finding.fingerprint, !finding.goes))}
			>
				<Icon name={finding.goes ? 'check' : 'round'} size="xs" />
				{finding.goes ? 'Goes with round' : 'Send with round'}
			</Button>
		{/if}
		<Button
			tone="quiet"
			size="xs"
			testId="finding-not-useful"
			aria-pressed={finding.not_useful}
			onclick={() => keepChoice(finding, callFindingNotUseful(finding.fingerprint, !finding.not_useful))}
		>
			Not useful
		</Button>
	</div>
	{@const why = failed.get(finding.fingerprint)}
	{#if why !== undefined}
		<Failure stands="apart" testId="finding-act-failed" said={why} />
	{/if}
{/snippet}

<!-- What the rules found on a line, in a card by the line's tag, opened by it or by the words underlined: drawn apart
	from the lines, whose room left undrawn off screen would cut it. Each rule by its name where there are more than
	one, and why, as its detector said it; then what the reader may do with it -->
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
						{#if finding.rule_sends}
							<Tag tone="reader" title="Its rule sends it with your round" testId="finding-auto">Auto</Tag>
						{/if}
					</div>
				{/if}
				<TakenBackWords takenBack={finding.not_useful} testId="finding-why">
					<MarkdownRenderer text={finding.message} dense />
				</TakenBackWords>
				{@render acts(finding)}
			</li>
		{/each}
	</ul>
</Popover>
