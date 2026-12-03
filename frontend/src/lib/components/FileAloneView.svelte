<script lang="ts">
	import { focusWhatRemains } from '$lib/dom/keyboard';
	import { provideScrollArea } from '$lib/dom/scroll-area';
	import { provideNamesInTheCode, useReview } from '$lib/review/context';
	import { fileSectionKey } from '$lib/review/reading-view';
	import Bar from '$lib/ui/Bar.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Failure from '$lib/ui/Failure.svelte';
	import { fileStats } from '$lib/utils/file-stats';
	import { languageOf } from '$lib/utils/highlight';
	import { EVERY_LINE, type Extent, type FileView, linesView } from './file-drawing.svelte';
	import FileTitle from './FileTitle.svelte';
	import LinesSection from './LinesSection.svelte';
	import CodeNameLookup from './CodeNameLookup.svelte';

	// What the bar says of a file the change did not touch, where a file of the change says what became of it
	const NOT_IN_THIS_CHANGE = 'not in this change';

	const review = useReview();
	const alone = review.views.fileAlone;

	const path = $derived(alone.path);
	const outcome = $derived(alone.outcome);
	// The change's file, as the diff on screen has it: its change is drawn in it, in the layout the reader chose for
	// a change; any other file is drawn as it stands, in one column
	const change = $derived(alone.change);
	const extent = $derived<Extent>(
		change === null ? EVERY_LINE : { kind: 'whole-of-the-diff', numbering: review.diff.numbering }
	);
	const view = $derived<FileView>(change === null ? 'raw' : linesView(review.settings.current.diff_layout, change));
	const threads = $derived(path === null ? 0 : review.threads.onLinesOf(path).length);

	let container: HTMLElement | undefined = $state();
	// The file's section scrolls in this area, and builds its rows as it comes near it
	provideScrollArea(() => container ?? null);
	// A name pressed in the file is looked up in this area, its pane standing by it
	const names = provideNamesInTheCode(review);
	// What takes the keyboard once a read asked for again is done and nothing else took it, the button that asked
	// for it gone
	let putAwayButton: HTMLButtonElement | undefined = $state();
	// The act a failed read offers, which takes the keyboard as the failure is said: the reader came to read the file
	let tryAgainButton: HTMLButtonElement | undefined = $state();

	// Where the reader reads is the section at the top of this area
	$effect(() => {
		if (!container) return;
		return review.sections.watchInView(container);
	});

	// A failure's act takes the keyboard as the failure is said: a file is read only where the reader asked for it
	$effect(() => {
		tryAgainButton?.focus();
	});

	/** Read the file again after a read that failed, going on to where the reader was being taken in it. */
	async function readAgain(failed: string) {
		await review.navigator.readAgain(failed);
		focusWhatRemains(() => putAwayButton);
	}
</script>

<!-- The file's bar: its path, what the change made of it or that the change did not touch it, its threads, and at
	its far end the way out of it, where a file among the change's files is marked viewed and folded -->
{#snippet bar(shown: string)}
	<Bar heads="section" testId="file-alone-header">
		<FileTitle
			path={shown}
			formerPath={change?.old_path ?? null}
			element="h2"
			testId="file-alone-heading"
			became={change?.status ?? NOT_IN_THIS_CHANGE}
			changed={change === null ? null : fileStats(change)}
			{threads}
		/>
		<div class="flex-1"></div>
		<Button
			bind:element={putAwayButton}
			tone="quiet"
			size="xs"
			testId="put-file-away"
			onclick={() => void review.navigator.putAway(shown)}
		>
			<!-- The button says which file it puts away -->
			Put away<span class="sr-only">: {shown}</span>
		</Button>
	</Bar>
{/snippet}

<!-- A file read alone in place of the change's files: whole, from its first line to its last, so scrolling never
	leads into another file. One the change did not touch is drawn as it stands; one of the change with its change
	in it, as one body, no gap or hunk between its lines -->
<main bind:this={container} data-testid="file-alone-view" class="cr-diff-area bg-(--cr-ground-reading)">
	{#if path !== null && outcome !== null}
		{#key path}
			{#if outcome.kind === 'read'}
				<LinesSection
					sectionKey={fileSectionKey(path)}
					file={outcome.file}
					language={languageOf(review.mode, path)}
					{view}
					{extent}
					folded={false}
					testId="file-alone"
				>
					{#snippet header()}
						{@render bar(path)}
					{/snippet}
				</LinesSection>
			{:else}
				<!-- On its way, or not read: the bar stands all the same, with the way out of the file -->
				<section data-testid="file-alone">
					{@render bar(path)}
					{#if outcome.kind === 'failed'}
						<!-- Why, under the bar, and the act to read it again -->
						<div class="flex flex-wrap items-center gap-2 px-4 py-3">
							<Failure stands="inline" testId="file-alone-failed" said={outcome.why} />
							<Button
								bind:element={tryAgainButton}
								tone="quiet"
								size="xs"
								testId="read-file-again"
								onclick={() => readAgain(path)}
							>
								Try again
							</Button>
						</div>
					{/if}
				</section>
			{/if}
		{/key}
	{/if}
	{#if names}
		<CodeNameLookup {names} />
	{/if}
</main>
