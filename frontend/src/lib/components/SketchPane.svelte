<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		/** Its rows, a hairline between each two. */
		children: Snippet;
	}

	let { children }: Props = $props();
</script>

<!-- A pane a news sketch opens, as the page draws one: its arrow out of its top edge where the sketch says -->
<div class="cr-sketch-pane">
	<svg class="cr-sketch-pane-arrow" width="12" height="7" viewBox="-6 -0.5 12 7">
		<path class="cr-sketch-pane-arrow-ground" d="M -5.5 6 L 0 0.5 L 5.5 6 Z" />
		<path class="cr-sketch-pane-arrow-edge" d="M -5.5 6 L 0 0.5 L 5.5 6" />
	</svg>
	{@render children()}
</div>
