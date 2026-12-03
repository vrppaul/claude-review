<script lang="ts">
	import { useReview } from '$lib/review/context';
	import ArrivalNote from '$lib/ui/ArrivalNote.svelte';
	import Failure from '$lib/ui/Failure.svelte';
	import Icon from '$lib/ui/Icon.svelte';
	import IconButton from '$lib/ui/IconButton.svelte';
	import PassingNote from '$lib/ui/PassingNote.svelte';

	interface Props {
		/** Send, which each note stands under and points at. */
		pointsAt: HTMLElement | undefined;
	}

	let { pointsAt }: Props = $props();
	const review = useReview();
	const submission = review.submission;

	/** Open the agent panel, where the answer to the round is. */
	function readAnswer() {
		review.layout.agentPanel.setOpen(true);
	}
</script>

<!-- What is said under Send while its pane is away: that the agent answered a round, and why a send did not go -->
{#if submission.roundAnswered !== null}
	<ArrivalNote
		{pointsAt}
		label="The agent answered"
		placement="below-end"
		words="The agent answered round {submission.roundAnswered}."
		act="Read it"
		actTestId="read-answer"
		onAct={readAnswer}
		testId="round-answered"
		onGone={() => submission.putRoundAnsweredAway()}
	/>
{/if}
{#if submission.failed}
	{@const failed = submission.failed}
	<!-- As the note of a story that arrived stands under Story: pointing at Send, in the colour of what failed,
		its time running out along its foot, and put away by its cross. Called for whatever the pane did, a send
		or the end, which its words name -->
	<PassingNote
		{pointsAt}
		label="Not done"
		placement="below-end"
		arrow
		edge="failure"
		fades={false}
		testId="send-failed"
		onGone={() => submission.putFailureAway()}
	>
		{#snippet children(putAway: () => void)}
			<!-- Its words and its cross, as a pane's head holds its name and its close: no act to lead to, so no row of
				acts, whose last is always one -->
			<div class="flex items-center gap-2 py-2 pr-2 pl-3">
				<Failure stands="inline" testId="submit-error" said={failed} />
				<IconButton tone="quiet" size="sm" shape="square" label="Close" testId="send-failed-close" onclick={putAway}>
					<Icon name="cross" size="xs" />
				</IconButton>
			</div>
		{/snippet}
	</PassingNote>
{/if}
