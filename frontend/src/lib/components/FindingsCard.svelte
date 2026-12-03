<script lang="ts">
	import type { Finding } from '$lib/types';
	import Icon from '$lib/ui/Icon.svelte';
	import type { UnderHead } from '$lib/ui/pane';
	import Popover from '$lib/ui/Popover.svelte';
	import Tag from '$lib/ui/Tag.svelte';
	import MarkdownRenderer from './MarkdownRenderer.svelte';

	interface Props {
		/** What the rules found on the line, in the order the review says them. */
		found: [Finding, ...Finding[]];
		/** What was pressed on the line: its tag, or the words underlined. */
		pressed: HTMLElement;
		/** Called once the card closes, by Escape, a press outside it or its close. */
		close: () => void;
	}

	let { found, pressed, close }: Props = $props();

	const goes = $derived(found.filter((finding) => finding.sends).length);
	const heading = $derived(found.length === 1 ? found[0].title : `${found.length} rules broken by ${found[0].words}`);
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

<!-- What the rules found on a line, in a card by what was pressed: the tag at the code's edge or the words underlined,
	drawn apart from the lines, whose room left undrawn off screen would cut it. Each rule by its name where there are
	more than one, and why, as its detector said it -->
<Popover
	control={pressed}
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
				{#if found.length > 1}
					<p class="flex items-center justify-between gap-2 text-sm font-semibold">
						{finding.title}
						{#if finding.sends}
							<Tag tone="reader" title="Its rule sends it with your round" testId="finding-auto">Auto</Tag>
						{/if}
					</p>
				{/if}
				<div data-testid="finding-why">
					<MarkdownRenderer text={finding.message} dense />
				</div>
			</li>
		{/each}
	</ul>
</Popover>
