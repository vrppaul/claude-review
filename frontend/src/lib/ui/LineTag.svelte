<script lang="ts">
	import Icon from './Icon.svelte';

	/**
	 * How much of what was found it says in words: the first in words and how many more, where the line has room;
	 * how many alone, in half the room, a side of two columns.
	 */
	type Says = 'words' | 'count';

	// The class of each in the library's stylesheet
	const SAYS: Record<Says, string | null> = { words: null, count: 'cr-ui-line-tag-count-only' };

	interface Props {
		/** What the first thing found on the line is called. */
		first: string;
		/** How many things were found on the line, the first among them. */
		count: number;
		/** How many of them go with the reader's round by themselves: on the reader's chip, where any do. */
		goes: number;
		/** All it says in words, on the pointer and to whoever cannot see it. */
		said: string;
		says: Says;
		/** Whether the card it opens is open. */
		open: boolean;
		testId: string;
		/** Pressed: the card of what was found opens by the tag. */
		onpress: (tag: HTMLElement) => void;
	}

	let { first, count, goes, said, says, open, testId, onpress }: Props = $props();
	const more = $derived(count - 1);
</script>

<!-- What was found on a line, at the code's right edge on every line alike: drawn before the line's code in its cell
	and floated right, so the code runs beside it and wraps under it, never under the tag. The warning's chip says what
	was found; the reader's chip, joined to it, how many go with their round by themselves -->
<button
	type="button"
	class={['cr-ui-line-tag cr-pressable', SAYS[says]]}
	title={said}
	aria-label={said}
	aria-expanded={open}
	data-testid={testId}
	onclick={(event) => onpress(event.currentTarget)}
>
	<span class="cr-ui-line-tag-found" aria-hidden="true">
		<Icon name="warning" size="xs" />
		<span class="cr-ui-line-tag-words">{first}</span>
		{#if more > 0}
			<span class="cr-ui-line-tag-more">+{more}</span>
		{/if}
		<span class="cr-ui-line-tag-count">{count}</span>
	</span>
	{#if goes > 0}
		<span class="cr-ui-line-tag-goes" aria-hidden="true"><Icon name="round" size="xs" />{goes}</span>
	{/if}
</button>
