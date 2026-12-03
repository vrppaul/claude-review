<script lang="ts">
	import Icon from './Icon.svelte';

	/**
	 * How much of what was found it says in words: the first in words and how many more, where the code area has
	 * room; how many alone, in half the room, a side of two columns.
	 */
	type Says = 'words' | 'count';

	// The class of each in the library's stylesheet
	const SAYS: Record<Says, string | null> = { words: null, count: 'cr-ui-line-tag-count-only' };

	interface Props {
		/** What the first kind of thing found on the line is called. */
		first: string;
		/** How many more kinds of thing were found on it, said beside the first's name. */
		more: number;
		/** How many things were found on the line: all it says where the code leaves it no room for words. */
		count: number;
		/** How many of them go with the reader's round by themselves: on the reader's chip, where any do. */
		goes: number;
		/** All it says in words, on the pointer and to whoever cannot see it. */
		said: string;
		says: Says;
		/** Whether the card it opens is open. */
		open: boolean;
		testId: string;
		/** Pressed: the card of what was found opens by the tag, or closes. */
		onpress: (tag: HTMLElement) => void;
		/** The tag itself, for whoever opens its card by it however its line was pressed. */
		element?: HTMLButtonElement | undefined;
	}

	let { first, more, count, goes, said, says, open, testId, onpress, element = $bindable() }: Props = $props();
</script>

<!-- What was found on a line, at the code's right edge on every line alike: drawn before the line's code in its cell
	and floated right, so the code runs beside it and wraps under it, never under the tag. Two tags of the library
	joined: the warning's says what was found, the reader's how many go with their round by themselves. Where the code
	area leaves it no room, how many were found alone. It opens a card, and says so -->
<button
	bind:this={element}
	type="button"
	class={['cr-ui-line-tag cr-pressable', SAYS[says]]}
	title={said}
	aria-label={said}
	aria-haspopup="dialog"
	aria-expanded={open}
	data-testid={testId}
	onclick={(event) => onpress(event.currentTarget)}
>
	<span class="cr-ui-tag cr-ui-tag-warning cr-ui-tag-joined" aria-hidden="true">
		<Icon name="warning" size="xs" />
		<span class="cr-ui-line-tag-words">{first}</span>
		{#if more > 0}
			<span class="cr-ui-line-tag-more">+{more}</span>
		{/if}
		<span class="cr-ui-line-tag-count">{count}</span>
	</span>
	{#if goes > 0}
		<span class="cr-ui-tag cr-ui-tag-reader cr-ui-tag-joined cr-ui-tag-figure" aria-hidden="true"
			><Icon name="round" size="xs" />{goes}</span
		>
	{/if}
</button>
