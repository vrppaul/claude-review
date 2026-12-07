/**
 * What each release changed, as a reader who last saw an older one is told.
 *
 * Written by hand, one entry per release worth telling about, newest last.
 * A release with no entry says nothing of its own, so a patch that only
 * fixes things stays quiet.
 */

import { REPOSITORY_URL } from '$lib/guide/repository';

/** The drawings an entry can ask for, by name; `NewsIllustration` draws them. */
export type DrawingName = 'pasted-screenshot' | 'story-sketch' | 'name-lookup-sketch' | 'blame-sketch';

/**
 * A picture above the words. Either a file — a screenshot, or a GIF to show
 * something moving — imported beside the entry so the build carries it; or a
 * small drawing in markup, which follows the theme.
 */
export type Illustration = { kind: 'image'; src: string; alt: string } | { kind: 'drawing'; name: DrawingName };

export interface ReleaseNews {
	release: string;
	title: string;
	body: string;
	/** Smaller changes, a line each. */
	also: string[];
	illustration?: Illustration;
	/** The news is Story's introduction: shown, it introduces Story, and its card offers to try it. */
	introducesStory?: true;
}

const RELEASES_URL = `${REPOSITORY_URL}/releases/tag`;

/** The GitHub release a news entry points to for everything else in it. */
export function releaseUrl(release: string): string {
	return `${RELEASES_URL}/v${release}`;
}

export const RELEASE_NEWS: ReleaseNews[] = [
	{
		release: '1.5.0',
		title: 'Paste a screenshot anywhere you write',
		body: 'Ctrl+V puts an image into the panel, or into any comment, reply or edit. The agent gets it as a file it can open, and an image can be the whole question.',
		also: [
			'A short tour of the review, from the ? list whenever you want it.',
			'The panel waits for the agent to join instead of showing you setup commands.'
		],
		illustration: { kind: 'drawing', name: 'pasted-screenshot' }
	},
	{
		release: '1.6.0',
		title: 'Read a change as a story',
		body: "The agent can walk you through what it changed: a short overview, then chapters, with its reason above each piece of code. Story asks first, since a story spends the agent's tokens, until you tell it not to.",
		also: [
			'A new look: the header says which repository and branch you review, Send counts what goes with it, and both side columns can be put away to a rail.',
			'Edit or delete your comment or reply until the agent has read it, and take back a question you asked.',
			'A comment you are writing is never lost: a reload brings it back as it was.',
			'The page says when the review cannot be reached, and catches up once it is back.'
		],
		illustration: { kind: 'drawing', name: 'story-sketch' },
		introducesStory: true
	},
	{
		release: '1.7.1',
		title: 'Alt+Enter asks the agent now',
		body: 'In a comment or a reply you are writing, Alt+Enter (Option+Enter on a Mac) sends your question at once, as Ask agent now does, and the answer comes in its thread.',
		also: ['PHP is highlighted, in a diff and in Files.']
	},
	{
		release: '1.8.0',
		title: 'Where a name is defined and used',
		body: 'Ctrl+click a name in the code (Cmd+click on a Mac), and a pane by it lists where it is defined, where it is used, and where the change uses it. Full reads each place with the code around it.',
		also: [
			'The file tree lists under each file the functions and classes the change touched, and its filter finds names across the whole repository.',
			'The agent reports the checks it ran: a chip says how they stand, a failure is drawn under its line, and a check goes out of date once a file changes after it.',
			'The agent can point at a file the change did not touch, and the page opens it alone.',
			'The review answers every request some 40 ms sooner.'
		],
		illustration: { kind: 'drawing', name: 'name-lookup-sketch' }
	},
	{
		release: '1.9.0',
		title: 'Who changed each line, and why',
		body: "The commit icon on a file's bar shows who changed each line last. Press a run of lines to step through its history, commit by commit, with what each change did to them.",
		also: [
			'The review marks what its rules find on the lines a change added, such as a function inside a function or a name too short, and sends what you choose with your round.',
			'Read a changed file whole, from the file icon on its bar or with o.',
			'A round you sent says whether it waits for the agent or is being worked through, until the agent answers it.'
		],
		illustration: { kind: 'drawing', name: 'blame-sketch' }
	},
	{
		release: '1.9.1',
		title: 'Choose what each finding does',
		body: "A finding's card lets you send it with your round or keep it back, whatever its rule says, or call it not useful to take it off the line. Settings lists the rules by language, so Python's are chosen apart from JavaScript and TypeScript's.",
		also: [
			'Two more rules, off until you choose them: a function that only passes its call on, and a parameter that may be None or null only for the function to return at once.',
			'Send counts the findings that go with it, and its pane folds them into one card a round.'
		]
	}
];
