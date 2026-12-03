<script lang="ts">
	import Icon from './Icon.svelte';
	import type { IconName } from './icons';

	/** What was found at the places counted: where the checks failed, or what the review's rules found. */
	type Found = 'failures' | 'findings';

	// The mark each is drawn with, and the class of its colour in the library's stylesheet
	const MARKS: Record<Found, IconName> = { failures: 'cross', findings: 'warning' };
	const TONES: Record<Found, string> = { failures: 'cr-ui-places-count-failed', findings: 'cr-ui-places-count-found' };

	interface Props {
		found: Found;
		/** How many places it was found in, in what the count stands beside. */
		count: number;
		/** Whether the code changed after every one of them was found: stepped back to ink. */
		outOfDate: boolean;
		/** What the mark says in words, on the pointer and to whoever cannot see it. */
		label: string;
		testId: string;
	}

	let { found, count, outOfDate, label, testId }: Props = $props();
</script>

<!-- A mark of how many places something was found in: a failure's cross or a finding's warning, and a figure, said in
	words to a screen reader. A kind of its own, not a Count: a Count is a figure alone in a tag's box, and this is a
	mark and a figure on the row's ground -->

<span
	data-testid={testId}
	title={label}
	class={['cr-ui-places-count', TONES[found], outOfDate && 'cr-ui-places-count-out-of-date']}
>
	<Icon name={MARKS[found]} size="xs" />
	<span aria-hidden="true">{count}</span>
	<span class="sr-only">{label}</span>
</span>
