<script lang="ts">
	import type { Snippet } from 'svelte';
	import FoldChevron from './FoldChevron.svelte';
	import Unfolding from './Unfolding.svelte';

	/**
	 * What pressing it does: takes the reader to what it lists, which waits for the next round on a dashed edge, on the
	 * reader's wash, and steps back once the agent has it whole; folds what it lists away under its head, or opens it,
	 * many things that go with one round counted on the head; or nothing yet, for a comment still being written, which
	 * is drawn as the card it becomes, on a dashed edge and no ground.
	 */
	type Standing =
		| {
				onclick: () => void;
				/** Whether what it lists waits for the next round, or the agent has it whole. */
				waits: boolean;
		  }
		| {
				folded: boolean;
				onToggle: () => void;
				/** Whether what it lists waits for the next round, or the agent has it whole. */
				waits: boolean;
		  }
		| { beingWritten: true };

	type Props = Standing & {
		testId: string;
		/** Where what it lists stands: a thread's place, as a chip; or, folding, what it holds, counted. */
		place: Snippet;
		/** What stands at the end of its place's line: what a comment asks for, whose it is, the round it went with. */
		trailing?: Snippet | undefined;
		/** What it holds under its place, cut where two lines end: a comment's words; or, folding, all it holds. */
		below: Snippet;
	};

	let { testId, place, trailing, below, ...standing }: Props = $props();

	// Whether the reader opened what it folds with a press just now, so it comes down rather than stands at once
	let openedByReader = $state(false);

	/** The press on a folding card's head: what it holds comes down where the press opens it. */
	function toggle(onToggle: () => void, folded: boolean): void {
		openedByReader = folded;
		onToggle();
	}

	// What the agent does not have whole waits for the next round; what it has steps back
	const WAITING = 'cr-ui-item-card-waiting';
	const SENT = 'cr-ui-item-card-sent';
</script>

<!-- Its place and what is said of it, on one line -->
{#snippet line()}
	<span class="cr-ui-item-card-line">
		{@render place()}
		{#if trailing}
			<span class="cr-ui-item-card-end">{@render trailing()}</span>
		{/if}
	</span>
{/snippet}

<!-- What either kind that leads to what it lists holds: its line, and its words under it -->
{#snippet held()}
	{@render line()}
	<span data-testid="{testId}-below" class="cr-ui-item-card-below">{@render below()}</span>
{/snippet}

<!-- An item of a list that holds words, boxed apart as a card of one room, type and height whatever it lists: one
	press to it; a head that folds all it holds away or opens it, the same head either way, its chevron at its end; or
	the card a comment still being written becomes -->
{#if 'onclick' in standing}
	<button
		type="button"
		data-testid={testId}
		class={['cr-ui-item-card cr-pressable', standing.waits ? WAITING : SENT]}
		onclick={standing.onclick}
	>
		{@render held()}
	</button>
{:else if 'onToggle' in standing}
	<div data-testid={testId} class={['cr-ui-item-card cr-ui-item-card-folding', standing.waits ? WAITING : SENT]}>
		<button
			type="button"
			data-testid="{testId}-toggle"
			class="cr-ui-item-card-head cr-pressable"
			aria-expanded={!standing.folded}
			onclick={() => toggle(standing.onToggle, standing.folded)}
		>
			{@render line()}
			<FoldChevron folded={standing.folded} />
		</button>
		{#if !standing.folded}
			<Unfolding byReader={openedByReader} testId="{testId}-unfolding">
				<div data-testid="{testId}-below" class="cr-ui-item-card-opened">{@render below()}</div>
			</Unfolding>
		{/if}
	</div>
{:else}
	<div data-testid={testId} class="cr-ui-item-card cr-ui-item-card-being-written">
		{@render held()}
	</div>
{/if}
