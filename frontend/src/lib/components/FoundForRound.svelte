<script lang="ts">
	import { lineRangeLabel, placeInFile } from '$lib/anchors/line-label';
	import { useReview } from '$lib/review/context';
	import type { Finding } from '$lib/types';
	import Chip from '$lib/ui/Chip.svelte';
	import Heading from '$lib/ui/Heading.svelte';
	import Icon from '$lib/ui/Icon.svelte';
	import ItemCard from '$lib/ui/ItemCard.svelte';
	import { counted, FINDINGS } from '$lib/utils/words';
	import type { FoundForRound } from './round-findings';

	interface Props {
		/** What went with one round, or goes with the next. */
		found: FoundForRound;
		/** Whether it stands folded to how many, as the reader left it. */
		folded: boolean;
		onToggle: () => void;
	}

	let { found, folded, onToggle }: Props = $props();
	const review = useReview();

	// What the rules found goes on new lines of the change, numbered as it stands
	const NEW_SIDE = 'new';

	/** Put the pane away and go to the line of something the rules found. */
	function jump(place: Finding) {
		review.submission.setFinishing(false);
		void review.navigator.goToLine(place.path, { side: NEW_SIDE, number: place.line }, null);
	}
</script>

<!-- What the rules found that went with one round or goes with the next, in the pane a round is sent from, as the
	reader chose it on the lines and never here: folded to how many, opened to each rule broken and the places it was,
	each a way to its line; waiting on a dashed edge, or stepped back saying the round it went with -->
<ItemCard testId="finish-findings" waits={found.round === null} {folded} {onToggle}>
	{#snippet place()}
		<Icon name="warning" size="xs" tone={found.round === null ? 'warning' : undefined} />
		<span>{counted(found.count, FINDINGS)} by the rules</span>
	{/snippet}
	{#snippet trailing()}
		{#if found.round !== null}
			<span>round {found.round}</span>
		{/if}
	{/snippet}
	{#snippet below()}
		<ul class="flex flex-col gap-3">
			{#each found.rules as broken (broken.rule)}
				<li>
					<div data-testid="finish-findings-rule" class="flex items-center justify-between gap-2">
						<!-- Its language after its name, quieter and in the heading, so the two heard tell the rules apart, where
							the same rule of another stands in the round too -->
						<Heading tag="h3" heads="list" testId="finish-findings-rule-name">
							{broken.title}
							{#if broken.languageSaid}
								<span class="cr-faint font-normal" data-testid="finish-findings-rule-language">{broken.language}</span>
							{/if}
						</Heading>
						<span class="cr-faint text-xs tabular-nums">{broken.places.length}</span>
					</div>
					<ul class="mt-1.5 flex flex-wrap gap-1.5">
						{#each broken.places as place (place.fingerprint)}
							{@const named = placeInFile(place.path, lineRangeLabel(NEW_SIDE, place.line, place.line))}
							<li class="flex min-w-0">
								<Chip
									voice="reader"
									names="place"
									title={named}
									testId="finish-finding-place"
									onclick={() => jump(place)}>{named}</Chip
								>
							</li>
						{/each}
					</ul>
				</li>
			{/each}
		</ul>
	{/snippet}
</ItemCard>
