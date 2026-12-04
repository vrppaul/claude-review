<script lang="ts">
	import { useReview } from '$lib/review/context';
	import type { RoundTurn } from '$lib/types';
	import BreathingDots from '$lib/ui/BreathingDots.svelte';
	import Standing from '$lib/ui/Standing.svelte';
	import { commentsAndFindings } from '$lib/utils/words';
	import { IN_THE_QUEUE, workingThrough } from './agent-waits';

	interface Props {
		/** The round the agent has still to answer. */
		round: RoundTurn;
	}

	let { round }: Props = $props();
	const review = useReview();

	// What the agent says it is doing on the round once it took it; until it says anything of it, that it works
	// through it
	const work = $derived(review.answerer.work);
	const doing = $derived(work?.message_id === round.id && work.text ? work.text : workingThrough(round.round));
	const went = $derived(commentsAndFindings(round.threads.length, round.findingCount));
</script>

<!-- Where a round stands with the agent, on one line: the round, at work; in the agent's queue, or what the agent
	does with it, cut short to the room left; and how many comments and findings went with it -->
<Standing tone="agent" stands="on-a-bar" testId="round-with-agent">
	<BreathingDots tone="quiet" testId="round-with-agent-standing-dots" />
	<span class="font-medium">Round {round.round}</span>
</Standing>
{#if round.takenAt === undefined}
	<span class="cr-muted min-w-0 flex-1 truncate">{IN_THE_QUEUE}</span>
{:else}
	<span class="min-w-0 flex-1 truncate">{doing}</span>
{/if}
<span class="cr-faint shrink-0">{went}</span>
