<script lang="ts">
	import { untrack } from 'svelte';
	import type { DiffFile, ReviewMode } from '$lib/types';
	import { STANDS_FOR_ITS_SECTION_ROLE } from '$lib/dom/file-sections';
	import { messageOf } from '$lib/utils/errors';
	import { fileStats } from '$lib/utils/file-stats';
	import { languageOf } from '$lib/utils/highlight';
	import { isRenderable } from '$lib/utils/renderable';
	import { useReview } from '$lib/review/context';
	import { fileSectionKey } from '$lib/review/reading-view';
	import Bar from '$lib/ui/Bar.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Checkbox from '$lib/ui/Checkbox.svelte';
	import Failure from '$lib/ui/Failure.svelte';
	import FoldToggle from '$lib/ui/FoldToggle.svelte';
	import Icon from '$lib/ui/Icon.svelte';
	import IconButton from '$lib/ui/IconButton.svelte';
	import ContentViewToggle from './ContentViewToggle.svelte';
	import FileTitle from './FileTitle.svelte';
	import { EVERY_LINE, type Extent, type FileView, linesView, showsAChange } from './file-drawing.svelte';
	import { chordName, WHOLE_FILE_CHORD } from './keymap';
	import LinesSection from './LinesSection.svelte';
	import { offersTheWholeFile } from './whole-file';
	import { offersBlame, showsBlame } from './blame-shown';

	interface Props {
		file: DiffFile;
	}

	// Whether a file of each kind of review is drawn as the change made to it: a diff's is, and the files of a plan
	// or the messages of a transcript are read as they are
	const DRAWN_AS_A_CHANGE: Record<ReviewMode, boolean> = { diff: true, files: false, transcript: false };
	// What the button that reads the file whole says it does, and its key
	const READ_WHOLE = `Read the whole file (${chordName(WHOLE_FILE_CHORD)})`;
	// What the toggle of the file's blame does, pressed or not: its pressed state says whether it is shown
	const SHOW_BLAME = 'Show who changed each line last';

	let { file }: Props = $props();
	const review = useReview();

	const language = $derived(languageOf(review.mode, file.path));
	const hasRenderablePreview = $derived(isRenderable(language));
	// A diff's file as the change made to it, its lines numbered as the diff on screen was taken; a plain file or a
	// transcript's entry as it is read, whole
	const extent = $derived<Extent>(
		DRAWN_AS_A_CHANGE[review.mode]
			? { kind: 'of-the-diff', numbering: review.diff.numbering, revealed: review.diff.revealed }
			: EVERY_LINE
	);
	const showsChange = $derived(showsAChange(extent));
	const view = $derived(viewOf());

	const commentCount = $derived(review.threads.onLinesOf(file.path).length);
	const collapsed = $derived(review.reading.isFolded(file.path));
	const viewed = $derived(review.reading.isViewed(file.path));
	const offersWhole = $derived(offersTheWholeFile(review, file));
	const offersItsBlame = $derived(offersBlame(review, file));
	const blamed = $derived(showsBlame(review, file));
	const blame = $derived(blamed ? review.diff.blame.drawnOf(file.path) : null);
	const blameFailed = $derived(blamed ? review.diff.blame.failureOf(file.path) : null);

	let changedSinceFailed = $state<string | null>(null);

	// Who changed the file's lines last is read as it is shown: the first time, and again after a failure once the
	// reader shows it anew. What the read writes is not followed, or a failure would ask again at once
	$effect(() => {
		const path = file.path;
		if (blamed) untrack(() => void review.diff.blame.read(path));
	});

	/**
	 * How the file is drawn, as the reader chose: content with nothing to
	 * render shows its lines whatever the preference, and only a change with
	 * lines in it reads across two columns.
	 */
	function viewOf(): FileView {
		const contentView = review.layout.contentView.mode;
		if (hasRenderablePreview && contentView !== 'raw') return contentView;
		return showsChange ? linesView(review.settings.current.diff_layout, file) : 'raw';
	}

	async function showChangesSince() {
		changedSinceFailed = null;
		try {
			await review.showChangesSinceRetake();
		} catch (error) {
			changedSinceFailed = messageOf(error);
		}
	}
</script>

<!-- A file of the review in a section of its own, under a rule that parts it from the next -->
<LinesSection
	sectionKey={fileSectionKey(file.path)}
	{file}
	{language}
	{view}
	{extent}
	folded={collapsed}
	{blame}
	testId="file-section"
	class="border-b border-base-300"
>
	{#snippet header()}
		<Bar heads="section" {viewed} testId="file-header">
			<!-- A heading each, so a file can be reached by its name as well as scrolled to -->
			<FileTitle
				path={file.path}
				formerPath={file.old_path}
				element="h2"
				testId="file-heading"
				became={showsChange ? file.status : null}
				changed={showsChange ? fileStats(file) : null}
				threads={commentCount}
			>
				{#snippet beside()}
					{#if !review.diff.narrowed && review.lastRetake.isChanged(file.path)}
						<Button
							tone="marked"
							size="xs"
							testId="file-changed-since"
							title="Show only what changed since then"
							onclick={showChangesSince}
						>
							changed since round {review.lastRetake.changedSince}
						</Button>
						{#if changedSinceFailed}
							<Failure stands="inline" testId="changed-since-error" said={changedSinceFailed} />
						{/if}
					{/if}
				{/snippet}
			</FileTitle>

			<div class="flex-1"></div>

			{#if hasRenderablePreview && !collapsed}
				<ContentViewToggle />
			{/if}

			{#if blameFailed !== null}
				<Failure stands="inline" testId="blame-failed" said={blameFailed} />
			{/if}

			{#if offersItsBlame}
				<!-- Who changed each line last, in a column before the lines' numbers: pressed while it is shown -->
				<IconButton
					tone="quiet"
					size="xs"
					shape="square"
					label={SHOW_BLAME}
					testId="toggle-blame"
					aria-pressed={blamed}
					onclick={() => review.reading.chooseBlame(file.path, !blamed)}
				>
					<Icon name="commit" size="xs" />
				</IconButton>
			{/if}

			{#if offersWhole}
				<!-- The file from its first line to its last, read alone, its change drawn in it -->
				<IconButton
					tone="quiet"
					size="xs"
					shape="square"
					label={READ_WHOLE}
					testId="read-whole-file"
					onclick={() => void review.navigator.readAlone(file.path)}
				>
					<Icon name="file" size="xs" />
				</IconButton>
			{/if}

			<Checkbox
				drawn="chip"
				checked={viewed}
				testId="viewed-toggle"
				onToggle={() => review.reading.toggleViewed(file.path)}
			>
				<!-- One box per file, so the box says which file it is about -->
				Viewed<span class="sr-only">: {file.path}</span>
			</Checkbox>

			<!-- Its lines fold under the chevron at the header's far end, as everything on the page folds -->
			<FoldToggle
				folded={collapsed}
				subject={file.path}
				foundAs={STANDS_FOR_ITS_SECTION_ROLE}
				testId="collapse-file"
				onToggle={() => review.reading.toggleFolded(file.path)}
			/>
		</Bar>
	{/snippet}
</LinesSection>
