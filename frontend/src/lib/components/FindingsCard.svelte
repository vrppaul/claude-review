<script lang="ts">
	import type { Finding } from '$lib/types';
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

	const goes = $derived(found.filter((finding) => finding.sends).length);
	// One rule broken, however often, is named; more are counted
	const rules = $derived(rulesBroken(found));
	const heading = $derived(rules.length === 1 ? rules[0] : `${rules.length} rules broken on this line`);
	const under = $derived<UnderHead>({ voice: 'reader', says: goingWithTheRound });

	/** How many of what was found go with the reader's round by their rules, in words. */
	function goingSaid(count: number, byThemselves: number): string {
		if (count === 1) return byThemselves === 1 ? 'Its rule sends it with your round' : 'Its rule only shows it';
		if (byThemselves === 0) return 'Their rules only show them';
		if (byThemselves === count) return 'Their rules send them with your round';
		return `${byThemselves} of ${count} go with your round by their rules`;
	}
</script>

<!-- Under the card's head, held while what the rules found scrolls under it: how many go with the reader's round -->
{#snippet goingWithTheRound()}
	<Icon name="round" size="xs" />
	<span class="min-w-0 flex-1">{goingSaid(found.length, goes)}</span>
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
	<ul class="flex flex-col gap-3 p-3">
		{#each found as finding (finding.fingerprint)}
			<li class="flex flex-col gap-1">
				{#if rules.length > 1}
					<div class="flex items-center justify-between gap-2">
						<Heading tag="h3" heads="list" testId="finding-rule">{finding.title}</Heading>
						{#if finding.sends}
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
