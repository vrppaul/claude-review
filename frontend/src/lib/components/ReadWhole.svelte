<script lang="ts">
	import type { Snippet } from 'svelte';
	import { clippingRound } from '$lib/dom/in-sight';
	import { useReview } from '$lib/review/context';
	import type { FileReadWhole } from '$lib/review/reading-views.svelte';
	import type { DiffFile } from '$lib/types';
	import ListSection from '$lib/ui/ListSection.svelte';
	import { fileName } from '$lib/utils/paths';
	import FileRow from './FileRow.svelte';

	interface Props {
		/** The file of the change read whole, apart from the change's files. */
		file: FileReadWhole;
		/** Its row, and its names under it, as the tree draws them, where the diff on screen changes it. */
		changedRow: Snippet<[DiffFile]>;
	}

	let { file, changedRow }: Props = $props();

	const review = useReview();

	// Where the section is brought to in the column as it comes: amid what stands round it, the tree above
	const INTO_SIGHT: ScrollIntoViewOptions = { block: 'center' };
	// Where it is kept as what it is seen in changes size: as little moved as keeps it in sight
	const KEPT_IN_SIGHT: ScrollIntoViewOptions = { block: 'nearest' };

	let section: HTMLElement | undefined = $state();

	// Brought into the column's sight as the reader comes into the file: drawn after the tree, the section mounts once
	// what stands above it is drawn
	$effect(() => section?.scrollIntoView(INTO_SIGHT));

	// And kept there while it stands, as any box it is seen in changes size: the column's foot taking room under the
	// list as the way back comes, the window resized. The reader scrolling the column moves no box, and is left alone
	$effect(() => {
		if (!section) return;
		const kept = section;
		const seenInChanging = new ResizeObserver(() => kept.scrollIntoView(KEPT_IN_SIGHT));
		for (const box of clippingRound(kept)) seenInChanging.observe(box);
		return () => seenInChanging.disconnect();
	});
</script>

<!-- The file of the change read whole, under the change's files as what the change did not touch is. Its row is the
	tree's where the diff on screen changes it; one a narrower base, or whitespace left out, draws no change in is a
	file's row with nothing to say of a change, as a file outside the change has. A press on it takes the reader to
	its head -->
{#key file.path}
	<ListSection
		bind:element={section}
		heading="Read whole"
		testIds={{ section: 'read-whole', heading: 'read-whole-heading' }}
	>
		<ul>
			{#if file.change}
				{@render changedRow(file.change)}
			{:else}
				<FileRow
					testId="file-item"
					status={null}
					current
					viewed={review.reading.isViewed(file.path)}
					threads={review.threads.onLinesOf(file.path).length}
					title={file.path}
					onclick={() => void review.navigator.readAlone(file.path)}
				>
					{#snippet name()}
						{fileName(file.path)}
					{/snippet}
				</FileRow>
			{/if}
		</ul>
	</ListSection>
{/key}
