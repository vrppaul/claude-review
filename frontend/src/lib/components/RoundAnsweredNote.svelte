<script lang="ts">
	import { useReview } from '$lib/review/context';
	import Actions from '$lib/ui/Actions.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Icon from '$lib/ui/Icon.svelte';
	import IconButton from '$lib/ui/IconButton.svelte';
	import PassingNote from '$lib/ui/PassingNote.svelte';

	interface Props {
		/** Send, which carried the round while the agent had it: the note stands under it and points at it. */
		pointsAt: HTMLElement | undefined;
		/** The round the agent answered. */
		round: number;
	}

	let { pointsAt, round }: Props = $props();
	const review = useReview();

	/** Open the agent panel, where the answer is, and put the note away. */
	function readIt(putAway: () => void) {
		review.layout.agentPanel.setOpen(true);
		putAway();
	}
</script>

<!-- Said under Send once the agent answered a round while the page was open, as the note of a story that arrived
	is said under Story: in the colour of what is not read yet, with a bar along its foot running out as it waits -->
<PassingNote
	{pointsAt}
	label="The agent answered"
	placement="below-end"
	arrow
	edge="unread"
	fades={false}
	testId="round-answered"
	onGone={() => review.conversation.putRoundAnsweredAway()}
>
	{#snippet children(putAway: () => void)}
		<!-- What it says, then its ways: put away for now, and the answer read where the agent said it -->
		<div class="py-2 pr-2 pl-3 text-sm">
			<Actions testId="round-answered-actions">
				{#snippet aside()}
					<span>The agent answered round {round}.</span>
				{/snippet}
				{#snippet others()}
					<IconButton
						tone="quiet"
						size="sm"
						shape="square"
						label="Close"
						testId="round-answered-close"
						onclick={putAway}
					>
						<Icon name="cross" size="xs" />
					</IconButton>
				{/snippet}
				{#snippet main()}
					<Button tone="primary" size="sm" testId="read-answer" onclick={() => readIt(putAway)}>Read it</Button>
				{/snippet}
			</Actions>
		</div>
	{/snippet}
</PassingNote>
