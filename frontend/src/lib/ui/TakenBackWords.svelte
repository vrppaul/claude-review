<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		/** Whether the reader took back what the words say: they stand muted and struck through. */
		takenBack: boolean;
		testId: string;
		/** The words. */
		children: Snippet;
	}

	let { takenBack, testId, children }: Props = $props();
</script>

<!-- Words of something the reader took back, which stay seen where it happened, struck through, as a turn's words do
	in a conversation (Turn's takenBack): what the rules found, called not useful while its card still shows it -->
<div data-testid={testId} class={[takenBack && 'cr-ui-taken-back-words']}>
	{@render children()}
</div>
