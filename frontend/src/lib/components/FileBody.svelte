<script lang="ts">
	import { untrack } from 'svelte';
	import type { FileToDraw } from '$lib/types';
	import { useNamesInTheCode, useReview } from '$lib/review/context';
	import CodeMark from '$lib/ui/CodeMark.svelte';
	import ReadFailed from '$lib/ui/ReadFailed.svelte';
	import type { FileBlame } from './file-blame.svelte';
	import type { FindingsAsked } from './findings-asked.svelte';
	import { type Extent, FileDrawing, type FileView } from './file-drawing.svelte';
	import FileNotes from './FileNotes.svelte';
	import PreviewView from './PreviewView.svelte';
	import RawView from './RawView.svelte';
	import SideBySideView from './SideBySideView.svelte';
	import SplitView from './SplitView.svelte';

	interface Props {
		/** The section it is drawn in, by the key its view knows it by. */
		sectionKey: string;
		file: FileToDraw;
		/** What it is highlighted and rendered as, if anything. */
		language: string | null;
		view: FileView;
		/** How much of a file is given: the whole of it, or a piece cut out of one for a story. */
		extent: Extent;
		/** Who changed its lines last, drawn in a column beside them; none where it is not shown. */
		blame: FileBlame | null;
		/** The line whose findings the reader asked to see, held by the section it is drawn in. */
		findingsAsked: FindingsAsked;
	}

	let { sectionKey, file, language, view, extent, blame, findingsAsked }: Props = $props();
	const review = useReview();
	const names = useNamesInTheCode();

	// Made once, whichever way the lines are laid out: switching layout prepares nothing again
	const drawing = new FileDrawing(review, names, {
		section: () => sectionKey,
		file: () => file,
		language: () => language,
		extent: () => extent,
		blame: () => blame,
		findingsAsked: () => findingsAsked
	});

	// Its sides are read whole as it is first built, near the screen, and again where a diff put on screen dropped
	// them while it is drawn: its lines draw hunk by hunk until they come
	$effect(() => review.diff.highlightedSides.read(file, language));

	const blameRead = $derived(drawing.blame?.outcome ?? null);

	// Who changed its lines last is read as they are built and it is shown, never for lines not built: the first
	// time, and again once it is shown anew after a read that failed. What the read writes is not followed, or a
	// failure would read again at once
	$effect(() => {
		const shown = drawing.blame;
		if (shown !== null) untrack(() => void shown.read());
	});
</script>

<!-- On the window, so a drag let go anywhere — above the sticky header, say — still ends -->
<svelte:window onmouseup={() => drawing.commenting.release()} />

<!-- Why who changed its lines last could not be read, under its bar, with the act to read it again -->
{#if drawing.blame !== null && blameRead?.kind === 'failed'}
	{@const failedBlame = drawing.blame}
	<div class="p-3">
		<ReadFailed
			why={blameRead.why}
			readAgain={() => void failedBlame.readAgain()}
			takesTheKeyboard={false}
			testId="blame"
		/>
	</div>
{/if}
<!-- A file drawn as whoever draws it says: everything it is drawn by comes in here. A
	rendered preview draws no lines, and says how many comments it leaves out instead. -->
<FileNotes {file} unplaced={view === 'preview' ? [] : drawing.commenting.unplaced} />
{#if view === 'preview'}
	<PreviewView {file} />
{:else if view === 'side-by-side'}
	<SideBySideView {file} {drawing} />
{:else if view === 'split'}
	<SplitView {drawing} />
{:else}
	<RawView {drawing} />
{/if}
<!-- The name the reader was taken to, marked on the line arrived at while the line is lit -->
{#if names && drawing.arrivedName}
	<CodeMark stretch={drawing.arrivedName.stretch} mark="arrived" marks={names.marks} testId="name-arrived" />
{/if}
