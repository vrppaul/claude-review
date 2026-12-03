<script lang="ts">
	import { useReview } from '$lib/review/context';
	import type { DiffLine } from '$lib/types';
	import BreathingDots from '$lib/ui/BreathingDots.svelte';
	import Button from '$lib/ui/Button.svelte';
	import CodeFrame from '$lib/ui/CodeFrame.svelte';
	import CodeFrameLines from '$lib/ui/CodeFrameLines.svelte';
	import CodeFramePath from '$lib/ui/CodeFramePath.svelte';
	import Failure from '$lib/ui/Failure.svelte';
	import Icon from '$lib/ui/Icon.svelte';
	import { highlightHunk, languageOf } from '$lib/utils/highlight';
	import { ageOf, calendarDate } from '$lib/utils/time';
	import { counted, type CountedWords } from '$lib/utils/words';
	import type { LineHistoryShown } from './line-history.svelte';

	interface Props {
		/** The file as the diff names it. */
		path: string;
		/** The history the pane shows, and the change it stands at. */
		shown: LineHistoryShown;
	}

	let { path, shown }: Props = $props();
	const review = useReview();

	// What the pane says while the review reads the repository
	const READING = 'Reading the history of these lines';
	// How much of a commit's id names it to a reader, as git's own short ids do
	const SHORT_SHA_LENGTH = 8;
	// The sign a diff writes before each kind of line, and how its row is tinted for the change on it
	const SIGNS: Record<DiffLine['kind'], string> = { add: '+', delete: '-', context: ' ' };
	const TINTS: Record<DiffLine['kind'], string | null> = { add: 'cr-row-add', delete: 'cr-row-del', context: null };
	// The changes older than the history goes back, counted at its oldest
	const OLDER_CHANGES: CountedWords = { one: 'older change is', many: 'older changes are' };

	const read = $derived(shown.reading);
	const change = $derived(shown.change);
	const readAt = $derived(read.kind === 'read' ? read.readAt : 0);
	const older = $derived(read.kind === 'read' ? read.history.older : 0);
	const shortSha = $derived(change?.commit.sha.slice(0, SHORT_SHA_LENGTH) ?? '');
	// What the commit did to the lines, highlighted as the file is
	const drawn = $derived(
		change === null
			? []
			: highlightHunk(
					change.hunks.flatMap((hunk) => hunk.lines),
					languageOf(review.mode, path)
				)
	);
	let tryAgainButton: HTMLButtonElement | undefined = $state();

	// A failure's act takes the keyboard as the failure is said: the pane holds nothing else to act on
	$effect(() => {
		tryAgainButton?.focus({ preventScroll: true });
	});
</script>

<!-- One change of a run of lines' history, newest first: who made it and when, why, and what it did to the lines.
	While the history is read, that it is; a read that failed says why, with the act to read it again -->
<div class="flex flex-col gap-3 p-3" data-testid="line-history">
	{#if read.kind === 'reading'}
		<p data-testid="blame-history-reading" class="cr-muted flex items-center gap-2 text-xs">
			<BreathingDots tone="quiet" testId="blame-history-dots" />
			{READING}
		</p>
	{:else if read.kind === 'failed'}
		<div class="flex flex-col items-start gap-2">
			<Failure stands="apart" testId="blame-history-failed" said={read.why} />
			<Button
				bind:element={tryAgainButton}
				tone="secondary"
				size="xs"
				testId="read-history-again"
				onclick={() => void shown.read()}
			>
				Try again
			</Button>
		</div>
	{:else if change !== null}
		<div class="flex flex-col gap-1">
			<p class="cr-muted flex flex-wrap items-baseline gap-x-2 text-xs">
				<span class="font-mono">{shortSha}</span>
				<span>{change.commit.author}</span>
				<span class="cr-faint">{calendarDate(change.commit.at)} · {ageOf(change.commit.at, readAt)} ago</span>
			</p>
			<p data-testid="blame-history-summary" class="text-sm font-semibold">{change.commit.summary}</p>
			{#if change.body !== ''}
				<p
					data-testid="blame-history-body"
					class={['cr-muted text-sm whitespace-pre-line', !shown.wholeMessage && 'cr-message-folded']}
				>
					{change.body}
				</p>
				<div class="cr-message-fold">
					<Button
						tone="quiet"
						size="xs"
						testId="blame-whole-message"
						aria-expanded={shown.wholeMessage}
						onclick={() => shown.toggleMessage()}
					>
						<Icon name="chevron" size="xs" pointing={shown.wholeMessage ? 'up' : 'down'} />
						{shown.wholeMessage ? 'Fold the message' : 'Whole message'}
					</Button>
				</div>
			{/if}
		</div>
		<CodeFrame testId="blame-history-code">
			<CodeFramePath {path} said="in {shortSha}" testId="blame-history-path" />
			<CodeFrameLines reads="running" testId="blame-history-lines">
				{#each drawn as line, position (position)}
					<tr data-testid="blame-history-line" class={['cr-row', TINTS[line.line.kind]]}>
						<td class="cr-gutter cr-place-number">{SIGNS[line.line.kind]}</td>
						<td class="cr-code-cell cr-run-code">{@html line.markup}</td>
					</tr>
				{/each}
			</CodeFrameLines>
		</CodeFrame>
		{#if shown.atOldest && older > 0}
			<p data-testid="blame-history-older" class="cr-faint text-xs">
				{counted(older, OLDER_CHANGES)} not shown
			</p>
		{/if}
	{/if}
</div>
