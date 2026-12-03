<script lang="ts">
	import type { Snippet } from 'svelte';
	import ListSection from '$lib/ui/ListSection.svelte';

	interface Props {
		/** The file of the change read whole, apart from the change's files. */
		path: string;
		/** Its row, and its names under it, as the tree draws them. */
		children: Snippet;
	}

	let { path, children }: Props = $props();

	// Where the section is brought to in the column: amid what stands round it, the tree above
	const INTO_SIGHT: ScrollIntoViewOptions = { block: 'center' };

	// Brought into the column's sight as the reader comes into the file: drawn after the tree, the section mounts once
	// what stands above it is drawn
	let section: HTMLElement | undefined = $state();
	$effect(() => section?.scrollIntoView(INTO_SIGHT));
</script>

<!-- The file of the change read whole, under the change's files as what the change did not touch is -->
{#key path}
	<ListSection
		bind:element={section}
		heading="Read whole"
		testIds={{ section: 'read-whole', heading: 'read-whole-heading' }}
	>
		<ul>
			{@render children()}
		</ul>
	</ListSection>
{/key}
