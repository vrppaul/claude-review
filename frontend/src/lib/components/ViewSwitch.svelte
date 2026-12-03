<script lang="ts">
	import { focusWhatRemains } from '$lib/dom/keyboard';
	import { tourStop } from '$lib/guide/tour';
	import type { ReadingChoice } from '$lib/reader/page-layout.svelte';
	import { useReview } from '$lib/review/context';
	import ArrivalNote from '$lib/ui/ArrivalNote.svelte';
	import BreathingDots from '$lib/ui/BreathingDots.svelte';
	import Dot from '$lib/ui/Dot.svelte';
	import Icon from '$lib/ui/Icon.svelte';
	import Segment from '$lib/ui/Segment.svelte';
	import Segmented from '$lib/ui/Segmented.svelte';
	import StoryIntroduction from './StoryIntroduction.svelte';
	import StoryOptIn from './StoryOptIn.svelte';
	import { chaptersIn } from './story-words';

	// What each view is called, on its segment and on the pointer, where its words give way first; and what Story
	// adds while the agent writes it, which gives way before its name, to the dots that say it already
	const STORY = 'Story';
	const BEING_WRITTEN = ' · writing';
	const STORY_BEING_WRITTEN = `${STORY}${BEING_WRITTEN}`;
	const FILES = 'Files';

	const review = useReview();

	// The button of each view, as it is drawn: the keyboard goes to the one on screen, and the note of a
	// story's arrival and Story's introduction point at Story's
	const buttons: Partial<Record<ReadingChoice, HTMLButtonElement>> = $state({});

	// The view on screen, and the way of reading it is one of: a file read alone is read as Files
	const onScreen = $derived(review.views.onScreen);
	const readAs = $derived(onScreen.readAs);
	const readingFiles = $derived(readAs === 'files');
	// What Story says beyond its name. It says it only while the files are read, where the story's own view is
	// not there to say it: that the agent is writing the story, or that one arrived and is unread until the
	// reader reads it, whether or not they put its note away
	const storySays = $derived.by(() => {
		if (!readingFiles) return null;
		if (review.story.wait?.kind === 'writing') return 'writing';
		return review.story.arrival === 'none' ? null : 'unread';
	});
	// What stands under the switch, pointing at Story: the note of a story that arrived, while the review says
	// it stands; else Story's introduction, which the guide holds back while the note stands, its ring on Story
	// with it
	const storyOffered = $derived(review.storyOffered);
	// What the note of a story that arrived says of it
	const storyReady = $derived(`The story is ready: ${chaptersIn(review.story.contents.chapters.length)}.`);
	const introducingStory = $derived(review.guide.introducesStory);
	// What draws the reader to Story's segment: its introduction while the page introduces it, else a story unread
	const storyCalling = $derived.by(() => {
		if (introducingStory) return 'introduced';
		return storySays === 'unread' ? 'unread' : undefined;
	});

	// The view on screen changes from elsewhere too — the files brought on screen from where a story
	// will be — and whatever held the keyboard in the view that went goes with it. Looked at before the
	// page redraws: where something held the keyboard, and nothing does once the view is drawn, the
	// button of the view now on screen takes it. As the switch is first drawn nothing has gone
	$effect.pre(() => {
		const shown = onScreen;
		if (document.activeElement !== document.body) focusWhatRemains(() => buttons[shown.readAs]);
	});

	// The note of a story that arrived takes the introduction's place from elsewhere, and whatever held the
	// keyboard in it goes with it. Looked at before the page redraws, as the view is: Story, which both
	// point at, takes it
	$effect.pre(() => {
		if (storyOffered && document.activeElement !== document.body) focusWhatRemains(() => buttons.story);
	});

	/**
	 * The question before a story is written is closed. The browser gives the keyboard back to what held it as it
	 * was asked; where that is gone — the news card's Try Story — Story, which the question was about, takes it.
	 */
	function stopAsking() {
		review.wayIntoStory.stopAskingBeforeWriting();
		focusWhatRemains(() => buttons.story);
	}
</script>

<!-- How the review is read, and where the reader changes it; Try Story, where Story is introduced, is the one
	other place they choose. Offered only where a story can be told: the
	review says, and nothing here asks what kind it is. The story first, as the canvas has it: an open book,
	then a stack of files. While the agent writes the story, dots that breathe stand for its book -->
{#if review.story.canBeTold}
	<div class="relative">
		<!-- As the window narrows, each segment's words give way to its icon, said on the pointer -->
		<Segmented label="How to read this review" size="sm" testId="reading-view" data-tour={tourStop('story-switch')}>
			<Segment
				bind:element={buttons.story}
				testId="read-as-story"
				pressed={readAs === 'story'}
				written={storySays === 'writing'}
				calling={storyCalling}
				title={storySays === 'writing' ? STORY_BEING_WRITTEN : STORY}
				onclick={() => review.wayIntoStory.readAsStory()}
			>
				{#if storySays === 'writing'}
					<BreathingDots tone="agent" testId="story-writing-dots" />
					<span class="max-cr-header-narrower:sr-only"
						>{STORY}<span class="max-cr-header-narrow:sr-only">{BEING_WRITTEN}</span></span
					>
				{:else}
					<Icon name="story" size="sm" />
					<span class="max-cr-header-narrower:sr-only">{STORY}</span>
				{/if}
				{#if storySays === 'unread'}
					<!-- Unsaid to a screen reader, as every dot is: the note under the switch said it -->
					<Dot tone="unread" testId="segment-unread" />
				{/if}
			</Segment>
			<Segment
				bind:element={buttons.files}
				testId="read-as-files"
				pressed={readingFiles}
				title={FILES}
				onclick={() => review.views.choose('files')}
			>
				<Icon name="files" size="sm" />
				<span class="max-cr-header-narrower:sr-only">{FILES}</span>
			</Segment>
		</Segmented>
		{#if storyOffered}
			<ArrivalNote
				pointsAt={buttons.story}
				label="The story is ready"
				placement="below-start"
				words={storyReady}
				act="Open it"
				actTestId="open-story"
				onAct={() => review.wayIntoStory.readAsStory()}
				testId="story-ready"
				onGone={() => review.story.putOfferAway()}
			/>
		{:else}
			<StoryIntroduction
				introducing={introducingStory}
				pointsAt={buttons.story}
				onTry={() => review.wayIntoStory.readAsStory()}
			/>
		{/if}
	</div>
	{#if review.wayIntoStory.askingBeforeWriting}
		<StoryOptIn
			onWrite={(withoutAskingFromNowOn: boolean) => review.wayIntoStory.writeAndRead(withoutAskingFromNowOn)}
			onClose={stopAsking}
		/>
	{/if}
{/if}
