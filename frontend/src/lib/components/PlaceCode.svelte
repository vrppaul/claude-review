<script lang="ts">
	import { type CodeRead, linesRound } from '$lib/review/places-code.svelte';
	import type { NamePlace } from '$lib/types';
	import CodeFrameLines from '$lib/ui/CodeFrameLines.svelte';
	import ReadingOrFailed from '$lib/ui/ReadingOrFailed.svelte';
	import { markedSought } from '$lib/ui/sought';
	import { stretchOfName } from '$lib/utils/code-words';

	interface Props {
		/** The place chosen, whose code this is. */
		place: NamePlace;
		/** The name it stands for there, marked on its line. */
		name: string;
		/** What reading its file came to. */
		read: CodeRead;
		/** Read its file again, after a read that failed. */
		readAgain: () => void;
	}

	let { place, name, read, readAgain }: Props = $props();

	// What stands in place of the code while its file is read
	const READING = 'Reading the file';
</script>

<!-- The code round the place chosen: the place's line lit as the change drew it, in its tint and edge, or else as
	the line the reader is at, the name marked on it. While its file is read, that it is; a read that failed says why
	where the code would stand, with the act to read it again -->
{#if read.kind === 'read'}
	<CodeFrameLines reads="running" testId="name-window-lines">
		{#each linesRound(read.lines, place.line) as drawn (drawn.line.new_number)}
			{@const isThePlace = drawn.line.new_number === place.line}
			<tr data-testid="name-window-line" class={['cr-row', isThePlace && (place.added ? 'cr-row-add' : 'cr-row-at')]}>
				<td class="cr-gutter cr-place-number">{drawn.line.new_number}</td>
				<td class="cr-code-cell cr-run-code"
					>{@html isThePlace
						? markedSought(drawn.markup, stretchOfName(drawn.line.content, place.column, name))
						: drawn.markup}</td
				>
			</tr>
		{/each}
	</CodeFrameLines>
{:else}
	<!-- Its act to read again goes as the code comes: whoever reads again hands the keyboard on to what remains -->
	<div class="p-3">
		<ReadingOrFailed {read} reading={READING} {readAgain} takesTheKeyboard={false} testId="name-window" />
	</div>
{/if}
