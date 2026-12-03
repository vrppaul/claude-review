<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		/** What the setting is called: "Theme". */
		label: string;
		/** What it is in full, on the pointer over its name, where its name is short of that. */
		title?: string | undefined;
		testId: string;
		/** Its control, at the far end of the line: a track of segments. */
		children: Snippet;
	}

	let { label, title, testId, children }: Props = $props();
</script>

<!-- A setting of a pane, as every one is laid out, a box ticked or not too (Checkbox): what it is called first, and
	its control at the far end of the line -->
<div data-testid={testId} class="cr-ui-setting">
	<span {title}>{label}</span>
	{@render children()}
</div>
