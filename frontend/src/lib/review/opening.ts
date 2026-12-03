/** What a review on the page opens on, and what of the reader it is handed. */

import type { Draft } from '$lib/drafts/draft-shapes';
import type { PageLayout } from '$lib/reader/page-layout.svelte';
import type { PageTheme } from '$lib/reader/page-theme.svelte';
import type { ReplySound } from '$lib/reader/reply-sound';
import type { Settings } from '$lib/reader/settings.svelte';
import type { DiffResponse, HeldInPanel, ReviewResponse, StoryHeld, TakeFindings, ThreadsResponse } from '$lib/types';

/**
 * What a review opens on: what the server says it is, its first diff, any
 * unsent draft, and the threads and the panel's conversation it holds.
 */
export interface Opening {
	facts: ReviewResponse;
	firstDiff: DiffResponse;
	draft: Draft | null;
	/** Whether a draft this browser kept could not be read, and was set aside rather than opened from. */
	draftSetAside: boolean;
	/** What the review holds of its threads, and what the agent has of each: taken in only with no draft to open from. */
	held: ThreadsResponse;
	/** What the review holds in the panel: drawn whatever the draft holds, which adds what it does not. */
	said: HeldInPanel[];
	/** The story the review holds, if the agent told one. */
	story: StoryHeld | null;
	/** What the review's rules found on the lines the take it opened on added, as far as their reading had got. */
	findings: TakeFindings;
}

/** What belongs to the reader rather than to the review, and outlives it. */
export interface ReaderParts {
	settings: Settings;
	layout: PageLayout;
	sound: ReplySound;
	theme: PageTheme;
}
