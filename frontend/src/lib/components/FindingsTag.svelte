<script lang="ts">
	import type { Finding } from '$lib/types';
	import LineTag from '$lib/ui/LineTag.svelte';
	import type { FileDrawing } from './file-drawing.svelte';
	import { rulesBroken } from './findings-said';

	interface Props {
		drawing: FileDrawing;
		/** The line's number as the file stands. */
		line: number;
		/** What the rules found on the line, in the order the review says them: never none. */
		found: readonly [Finding, ...Finding[]];
		/** How much it says in words: all the code area has room for, or how many alone in half the room. */
		says: 'words' | 'count';
	}

	let { drawing, line, found, says }: Props = $props();

	let tag = $state<HTMLButtonElement>();
	const rules = $derived(rulesBroken(found));
	const goes = $derived(found.filter((finding) => finding.sends).length);
	const said = $derived(saidOf(rules, found.length, goes));

	// It announces itself to the drawing, which opens the card by it however the line was pressed
	$effect(() => (tag ? drawing.holdTag(line, tag) : undefined));

	/** All the tag says, in words: each rule broken by name, and how many go with the reader's round by themselves. */
	function saidOf([first, ...more]: [string, ...string[]], count: number, byThemselves: number): string {
		const named = [first, ...more.map((title) => title.toLowerCase())].join(', ');
		if (byThemselves === 0) return named;
		if (count === 1) return `${named}; it goes with your round by itself`;
		return `${named}; ${byThemselves} of ${count} go with your round by themselves`;
	}
</script>

<!-- What the rules found on a line, at the code's right edge: pressed, the card of them opens by it, or closes -->
<LineTag
	bind:element={tag}
	first={rules[0]}
	more={rules.length - 1}
	count={found.length}
	{goes}
	{said}
	{says}
	open={drawing.findingsAskedOn(line)}
	testId="finding-tag"
	onpress={(pressed: HTMLElement) => drawing.pressTag(line, pressed)}
/>
