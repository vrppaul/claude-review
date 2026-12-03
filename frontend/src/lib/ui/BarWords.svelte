<script lang="ts">
	interface Props {
		/** What they say: "modified", "no changes since round 1". */
		said: string;
		testId: string;
	}

	let { said, testId }: Props = $props();
</script>

<!-- Words on a section's bar beside what it heads, quieter than its name: the first of the bar to give way as it
	narrows, shrinking to nothing before the name beside them is cut, and kept whole for a screen reader -->
<span data-testid={testId} class="cr-ui-bar-words">{said}</span>
