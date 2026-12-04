<script lang="ts">
	import { SvelteSet } from 'svelte/reactivity';
	import { lineRangeLabel, placeInFile } from '$lib/anchors/line-label';
	import { useReview } from '$lib/review/context';
	import type { Finding } from '$lib/types';
	import Chip from '$lib/ui/Chip.svelte';
	import Icon from '$lib/ui/Icon.svelte';
	import ItemCard from '$lib/ui/ItemCard.svelte';
	import { counted, FINDINGS } from '$lib/utils/words';
	import { foundByRound } from './round-findings';

	interface Props {
		/** Whether comments stand above it in the pane, which it stands apart from as they do from each other. */
		followsComments: boolean;
	}

	let { followsComments }: Props = $props();
	const review = useReview();

	// What the rules found goes on new lines of the change, numbered as it stands
	const NEW_SIDE = 'new';

	// What the rules found, by the round it went with and what goes with the next
	const foundForRounds = $derived(foundByRound([...review.findings.sent, ...review.findings.going]));
	// The rounds whose findings the reader opened, the next one as null
	const opened = new SvelteSet<number | null>();

	/** Put the pane away and go to the line of something the rules found. */
	function jump(found: Finding) {
		review.submission.setFinishing(false);
		void review.navigator.goToLine(found.path, { side: NEW_SIDE, number: found.line }, null);
	}

	/** Fold what the rules found with a round away, or open it. */
	function toggle(round: number | null) {
		if (opened.has(round)) opened.delete(round);
		else opened.add(round);
	}
</script>

<!-- What the rules found, in the pane a round is sent from: a card to each round, as the reader chose it on the lines
	and never here; folded to how many, opened to each rule broken and the places it was, each a way to its line; what
	waits for this round on a dashed edge, what a round carried stepped back, saying which -->
<ul data-testid="finish-found" class={['flex flex-col gap-1.5', followsComments && 'mt-1.5']}>
	{#each foundForRounds as found (found.round)}
		<li>
			<ItemCard
				testId="finish-findings"
				waits={found.round === null}
				folded={!opened.has(found.round)}
				onToggle={() => toggle(found.round)}
			>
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
								<p data-testid="finish-findings-rule" class="flex items-center gap-2 font-semibold">
									<span class="min-w-0 flex-1 truncate">{broken.title}</span>
									<span class="cr-faint text-xs font-normal tabular-nums">{broken.places.length}</span>
								</p>
								<ul class="mt-1.5 flex flex-wrap gap-1.5">
									{#each broken.places as place (place.fingerprint)}
										{@const named = placeInFile(place.path, lineRangeLabel(NEW_SIDE, place.line, place.line))}
										<li class="min-w-0">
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
		</li>
	{/each}
</ul>
