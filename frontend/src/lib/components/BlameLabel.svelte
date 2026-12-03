<script lang="ts">
	import { untrack } from 'svelte';
	import type { BlameStretch } from '$lib/utils/blame-stretches';
	import { ageOf, calendarDate } from '$lib/utils/time';
	import type { FileBlame } from './file-blame.svelte';

	interface Props {
		/** Who changed the file's lines last, whose section draws the pane of a run's history. */
		blame: FileBlame;
		/** The stretch of drawn rows the label stands on the first of. */
		stretch: BlameStretch;
		/** When the blame was read, which the commit's age is said against. */
		readAt: number;
	}

	let { blame, stretch, readAt }: Props = $props();

	const commit = $derived(stretch.run.commit);

	/**
	 * The pane goes with its label, as the lines are drawn again or put away: told to the blame the label was drawn
	 * for, which its section may have put away by the time the label goes.
	 */
	function goneWithItsPane(label: HTMLElement): () => void {
		const drawnFor = untrack(() => blame);
		return () => drawnFor.labelGone(label);
	}
</script>

<!-- The age and summary of the commit that changed a stretch of lines last, on its first row: a button, which opens
	the history of those lines in the pane its section draws by it, apart from the lines, which would cut it -->
<button
	type="button"
	data-testid="blame-label"
	class="cr-blame-label cr-pressable"
	title="{commit.summary} · {commit.author}, {calendarDate(commit.at)}"
	aria-haspopup="dialog"
	aria-expanded={blame.isOpen(stretch)}
	onclick={(event: MouseEvent & { currentTarget: HTMLButtonElement }) =>
		blame.toggleHistory(stretch, event.currentTarget)}
	{@attach goneWithItsPane}
>
	<span class="cr-blame-age">{ageOf(commit.at, readAt)}</span>
	<span class="cr-blame-summary">{commit.summary}</span>
</button>
