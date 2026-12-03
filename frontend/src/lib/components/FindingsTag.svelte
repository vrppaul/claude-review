<script lang="ts">
	import type { Finding } from '$lib/types';
	import LineTag from '$lib/ui/LineTag.svelte';
	import type { FileDrawing } from './file-drawing.svelte';

	interface Props {
		drawing: FileDrawing;
		/** The line's number as the file stands. */
		line: number;
		/** What the rules found on the line, in the order the review says them: never none. */
		found: readonly [Finding, ...Finding[]];
		/** How much it says in words: all it has room for, or how many alone in half the room. */
		says: 'words' | 'count';
	}

	let { drawing, line, found, says }: Props = $props();

	const goes = $derived(found.filter((finding) => finding.sends).length);
	const said = $derived(saidOf(found, goes));

	/** All the tag says, in words: each rule broken by name, and how many go with the reader's round by themselves. */
	function saidOf(broken: readonly [Finding, ...Finding[]], byThemselves: number): string {
		const [first, ...more] = broken;
		const named = [first.title, ...more.map((finding) => finding.title.toLowerCase())].join(', ');
		if (byThemselves === 0) return named;
		if (broken.length === 1) return `${named}; it goes with your round by itself`;
		return `${named}; ${byThemselves} of them go with your round by themselves`;
	}
</script>

<!-- What the rules found on a line, at the code's right edge: pressed, the card of them opens by it -->
<LineTag
	first={found[0].title}
	count={found.length}
	{goes}
	{said}
	{says}
	open={drawing.findingsAskedOn(line)}
	testId="finding-tag"
	onpress={(tag: HTMLElement) => drawing.askFindings(line, tag)}
/>
