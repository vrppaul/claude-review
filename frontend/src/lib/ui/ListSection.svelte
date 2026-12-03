<script lang="ts">
	import type { Snippet } from 'svelte';
	import Heading from './Heading.svelte';

	/** What it and its heading are known by to a test. */
	interface TestIds {
		section: string;
		heading: string;
	}

	interface Props {
		/** What its heading says. */
		heading: string;
		testIds: TestIds;
		/** The section itself, for whoever brings it into sight. */
		element?: HTMLElement | undefined;
		/** The lists it holds. */
		children: Snippet;
	}

	let { heading, testIds, element = $bindable(), children }: Props = $props();
</script>

<!-- A list of its own under a column's own rows, headed as a list is: what the change did not touch under the
	change's files, say -->
<div bind:this={element} data-testid={testIds.section} class="cr-ui-list-section">
	<Heading tag="h3" heads="list" testId={testIds.heading}>{heading}</Heading>
	{@render children()}
</div>
