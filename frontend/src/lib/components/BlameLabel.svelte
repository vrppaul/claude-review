<script lang="ts">
	import { useReview } from '$lib/review/context';
	import Icon from '$lib/ui/Icon.svelte';
	import IconButton from '$lib/ui/IconButton.svelte';
	import Popover from '$lib/ui/Popover.svelte';
	import type { BlameStretch } from '$lib/utils/blame-stretches';
	import { ageOf, calendarDate } from '$lib/utils/time';
	import { LineHistoryShown } from './line-history.svelte';
	import LineHistory from './LineHistory.svelte';

	interface Props {
		/** The file as the diff names it. */
		path: string;
		/** The stretch of drawn rows the label stands on the first of. */
		stretch: BlameStretch;
		/** When the blame was read, which the commit's age is said against. */
		readAt: number;
	}

	let { path, stretch, readAt }: Props = $props();
	const review = useReview();

	const commit = $derived(stretch.run.commit);
	const lines = $derived(
		stretch.firstShown === stretch.lastShown
			? `line ${stretch.firstShown}`
			: `lines ${stretch.firstShown}–${stretch.lastShown}`
	);
	const heading = $derived(`History of ${lines}`);

	let open = $state(false);
	// The history its pane shows, read anew each time the pane opens
	let shown = $state.raw<LineHistoryShown | null>(null);

	/** Open or close the pane: opening it reads the history of the stretch's lines, from the newest change. */
	function setOpen(opened: boolean) {
		open = opened;
		if (!opened) return;
		const history = new LineHistoryShown(() => review.diff.blame.history(path, stretch.first, stretch.last));
		shown = history;
		void history.read();
	}
</script>

<!-- Which of the changes read the pane stands at, and the ways to the one before and the one after, while any are -->
{#snippet aside()}
	{#if shown !== null && shown.count > 0}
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
				onclick={() => shown?.older()}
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
				onclick={() => shown?.newer()}
			>
				<Icon name="chevron" size="xs" pointing="right" />
			</IconButton>
		</span>
	{/if}
{/snippet}

<!-- The age and summary of the commit that changed a stretch of lines last, on its first row: a button, which opens
	the history of those lines in a pane by it -->
<Popover
	bind:open={() => open, setOpen}
	label={heading}
	{heading}
	{aside}
	placement="below-start"
	width="code"
	testId="blame-history"
>
	{#snippet trigger(control)}
		<button
			{...control}
			type="button"
			data-testid="blame-label"
			class="cr-blame-label cr-pressable"
			title="{commit.summary} · {commit.author}, {calendarDate(commit.at)}"
		>
			<span class="cr-blame-age">{ageOf(commit.at, readAt)}</span>
			<span class="cr-blame-summary">{commit.summary}</span>
		</button>
	{/snippet}
	{#if shown !== null}
		<LineHistory {path} {shown} />
	{/if}
</Popover>
