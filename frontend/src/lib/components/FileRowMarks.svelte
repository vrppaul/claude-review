<script lang="ts">
	import { useReview } from '$lib/review/context';
	import Dot from '$lib/ui/Dot.svelte';
	import Icon from '$lib/ui/Icon.svelte';
	import PlacesCount from '$lib/ui/PlacesCount.svelte';
	import { counted, type CountedWords } from '$lib/utils/words';

	// What each mark of places on a file's row says, counted, and that every one of them is out of date
	const THINGS_FOUND: CountedWords = { one: 'thing the rules found', many: 'things the rules found' };
	const PLACES_FAILED: CountedWords = { one: 'place the checks failed', many: 'places the checks failed' };
	const OUT_OF_DATE_SAID = ', out of date';

	interface Props {
		/** The file the row is of, as the diff names it. */
		path: string;
		/** Whether the reader marked it read. */
		viewed: boolean;
	}

	let { path, viewed }: Props = $props();
	const review = useReview();

	const found = $derived(review.findings.inFile(path));
	const failed = $derived(review.checks.failuresIn(path));
</script>

<!-- What stands on a file's row of the tree after its name: what the review's rules found on the lines the change
	added to it, where the checks failed in it, that it changed since the last round, and that it was read -->
{#if found.length > 0}
	<PlacesCount
		found="findings"
		count={found.length}
		outOfDate={false}
		label={counted(found.length, THINGS_FOUND)}
		testId="file-findings"
	/>
{/if}
{#if failed.length > 0}
	<!-- In ink once every check that found them is out of date -->
	{@const outOfDate = failed.every((failure) => failure.outOfDate)}
	<PlacesCount
		found="failures"
		count={failed.length}
		{outOfDate}
		label="{counted(failed.length, PLACES_FAILED)}{outOfDate ? OUT_OF_DATE_SAID : ''}"
		testId="file-failures"
	/>
{/if}
{#if !review.diff.narrowed && review.lastRetake.isChanged(path)}
	<!-- The same fact the file header spells out, where there is no room to spell it -->
	<Dot tone="reader" title="Changed since round {review.lastRetake.changedSince}" testId="file-changed-mark" />
	<span class="sr-only">changed since round {review.lastRetake.changedSince}</span>
{/if}
{#if viewed}
	<Icon name="check" size="xs" tone="done" label="Viewed" testId="file-viewed-mark" />
{/if}
