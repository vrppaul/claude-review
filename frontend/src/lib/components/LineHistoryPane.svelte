<script lang="ts">
	import Icon from '$lib/ui/Icon.svelte';
	import IconButton from '$lib/ui/IconButton.svelte';
	import Popover from '$lib/ui/Popover.svelte';
	import type { FileBlame, HistoryAsked } from './file-blame.svelte';
	import LineHistory from './LineHistory.svelte';

	interface Props {
		/** Who changed the file's lines last, and the run whose history the pane shows. */
		blame: FileBlame;
		/** The run asked about: its stretch, the label pressed and the history. */
		asked: HistoryAsked;
		/** The file as the diff names it. */
		path: string;
	}

	let { blame, asked, path }: Props = $props();

	const shown = $derived(asked.shown);
	const lines = $derived(
		asked.stretch.firstShown === asked.stretch.lastShown
			? `line ${asked.stretch.firstShown}`
			: `lines ${asked.stretch.firstShown}–${asked.stretch.lastShown}`
	);
	const heading = $derived(`History of ${lines}`);
</script>

<!-- Which of the changes read the pane stands at, and the ways to the one before and the one after, while any are -->
{#snippet aside()}
	{#if shown.count > 0}
		<span data-testid="blame-history-position" class="cr-faint text-xs tabular-nums">
			{shown.position} of {shown.count}
		</span>
		<span class="flex">
			<IconButton
				tone="quiet"
				size="xs"
				shape="square"
				label="Older change"
				testId="blame-older"
				disabled={shown.atOldest}
				onclick={() => shown.older()}
			>
				<Icon name="chevron" size="xs" pointing="left" />
			</IconButton>
			<IconButton
				tone="quiet"
				size="xs"
				shape="square"
				label="Newer change"
				testId="blame-newer"
				disabled={shown.atNewest}
				onclick={() => shown.newer()}
			>
				<Icon name="chevron" size="xs" pointing="right" />
			</IconButton>
		</span>
	{/if}
{/snippet}

<!-- The history of a run of lines, in a pane by the label pressed: drawn apart from the lines, whose undrawn room
	off screen would cut it, and over the bars of the files below. It is the section's one pane, open while a run
	is asked about, and opens the way it has more room, as what it holds comes after it opens -->
<Popover
	control={asked.label}
	pressedAt={asked.pressedAt}
	bind:open={() => true, (opened) => !opened && blame.closeHistory()}
	label={heading}
	{heading}
	{aside}
	placement="roomier-start"
	width="code"
	testId="blame-history"
>
	<LineHistory {path} {shown} readAgain={() => blame.readHistoryAgain()} />
</Popover>
