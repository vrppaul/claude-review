<script lang="ts">
	import Actions from './Actions.svelte';
	import Button from './Button.svelte';
	import Icon from './Icon.svelte';
	import IconButton from './IconButton.svelte';
	import type { Placement } from './pane';
	import PassingNote from './PassingNote.svelte';

	interface Props {
		/** The control that leads to what arrived, which the note stands under and points at. */
		pointsAt: HTMLElement | undefined;
		/** What the note is called, said to whoever cannot see it. */
		label: string;
		/** Which of the control's edges it lines up with. */
		placement: Placement;
		/** What it says arrived. */
		words: string;
		/** What its one act is called, which leads to what arrived. */
		act: string;
		actTestId: string;
		/** What the act does; the note is put away after it. */
		onAct: () => void;
		testId: string;
		/** Called once the note goes, by itself or as it is put away, for whoever drew it to stop drawing it. */
		onGone: () => void;
	}

	let { pointsAt, label, placement, words, act, actTestId, onAct, testId, onGone }: Props = $props();

	/** Do the act, and put the note away: the keyboard it held goes to the control it stands under. */
	function actAndPutAway(putAway: () => void) {
		onAct();
		putAway();
	}
</script>

<!-- Said under a control once something the agent brought has arrived there: pointing at it in the colour of what
	is not read yet, with a bar along its foot running out as it waits -->
<PassingNote {pointsAt} {label} {placement} arrow edge="unread" fades={false} {testId} {onGone}>
	{#snippet children(putAway: () => void)}
		<!-- What it says, then its ways: put away for now, as any row of acts puts it off, and the way to what arrived -->
		<div class="py-2 pr-2 pl-3 text-sm">
			<Actions testId="{testId}-actions">
				{#snippet aside()}
					<span>{words}</span>
				{/snippet}
				{#snippet others()}
					<IconButton tone="quiet" size="sm" shape="square" label="Close" testId="{testId}-close" onclick={putAway}>
						<Icon name="cross" size="xs" />
					</IconButton>
				{/snippet}
				{#snippet main()}
					<Button tone="primary" size="sm" testId={actTestId} onclick={() => actAndPutAway(putAway)}>{act}</Button>
				{/snippet}
			</Actions>
		</div>
	{/snippet}
</PassingNote>
