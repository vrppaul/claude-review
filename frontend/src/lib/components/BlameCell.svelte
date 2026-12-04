<script lang="ts">
	import type { BlameColumnHolds } from '$lib/utils/blame-stretches';
	import BlameLabel from './BlameLabel.svelte';
	import type { FileBlame } from './file-blame.svelte';

	interface Props {
		/** Who changed the file's lines last. */
		blame: FileBlame;
		/** What the column holds on the row: none where no run holds it. */
		cell: BlameColumnHolds | undefined;
		/** When the blame was read, which a commit's age is said against. */
		readAt: number;
	}

	let { blame, cell, readAt }: Props = $props();
</script>

<!-- The row's cell of the column of who changed each line last: a run's label down every row it spans, from the first;
	nothing on a row the label above spans; an empty cell on a row no run holds -->
{#if cell === undefined}
	<td class="cr-blame-cell"></td>
{:else if cell.kind === 'label'}
	<td rowspan={cell.stretch.rows} class={['cr-blame-cell', cell.stretch.ruledOff && 'cr-blame-cell-ruled-off']}>
		<BlameLabel {blame} stretch={cell.stretch} {readAt} />
	</td>
{/if}
