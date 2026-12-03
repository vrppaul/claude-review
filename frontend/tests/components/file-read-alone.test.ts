import { beforeEach, describe, it, expect, vi } from 'vitest';
import { flushSync } from 'svelte';
import { render, screen, within } from '@testing-library/svelte';
import { userEvent } from '@testing-library/user-event';
import ReviewScreen from '$lib/components/ReviewScreen.svelte';
import type { Review } from '$lib/review/review.svelte';
import type { Anchor, DiffFile, FileOfTakeResponse, TouchedName } from '$lib/types';
import {
	A_LATER_TAKE,
	addedLine,
	contextLine,
	diffFile,
	diffResponse,
	FIRST_TAKE,
	hunk,
	removedLine,
	sinceRound
} from '../diff';
import { type FakeServer, fakeServer } from '../fake-server';
import { frames } from '../frames';
import { newComment, onAFileGone } from '../new-comment';
import { agentWords, namedFile } from '../pushes';
import { openReview } from '../review';
import { settled } from '../settled';
import { storyResponse } from '../story';

// The change touches a.py; src/caller.py, which calls into it, the change left as it was
const A_PY = diffFile({ path: 'a.py', hunks: [hunk([addedLine(1, 'in a.py')])] });
const CALLER = 'src/caller.py';
const CALLER_OF_THE_TAKE: FileOfTakeResponse = {
	path: CALLER,
	hunks: [
		hunk(
			[
				contextLine(null, 1, 'def caller():'),
				contextLine(null, 2, '    handler()'),
				contextLine(null, 3, '    return')
			],
			{ header: '' }
		)
	],
	unshown: null,
	commentable: true
};
// A file the change did not touch that is not text, and what the take says of it: no line, and why
const LOGO = 'docs/logo.png';
const LOGO_OF_THE_TAKE: FileOfTakeResponse = { path: LOGO, hunks: [], unshown: 'binary', commentable: true };
// What the server says of a file of the take it could not read
const SERVER_FAILED = 500;
// How long a reader takes to read why a file could not be read, in milliseconds
const READING_THE_FAILURE = 10_000;

let review: Review;
let server: FakeServer;

beforeEach(() => {
	server = fakeServer();
	server.answer('GET /api/file-of-take', CALLER_OF_THE_TAKE);
});

/** Open the review of a change to these files, on screen. */
function openedOn(files: DiffFile[]): void {
	review = openReview({ files });
	render(ReviewScreen, { props: { review } });
}

/** Let the page read what it asked for and take the reader where it goes, until they come to rest. */
async function cameToRest(): Promise<void> {
	await settled();
	await frames();
}

/** Press a control by its test id, and let the page come to rest. */
async function press(testId: string): Promise<void> {
	await userEvent.setup({ delay: null }).click(screen.getByTestId(testId));
	await cameToRest();
}

/** Raise a thread on the file the change did not touch, as the agent does, and take the reader to it. */
async function goneToAThreadOnTheCaller(): Promise<void> {
	review.threads.add(newComment({ file: CALLER, startLine: 2, body: 'the agent forgot this call' }));
	const [thread] = review.threads.all;
	review.navigator.reveal(thread);
	await cameToRest();
}

describe('a file the change did not touch, read alone', () => {
	beforeEach(() => {
		openedOn([A_PY]);
	});

	it('is where a thread on it takes the reader: whole, in place of the change, the keyboard on the thread', async () => {
		await goneToAThreadOnTheCaller();

		const alone = screen.getByTestId('file-alone-view');
		expect(within(alone).getByTestId('file-alone-heading').textContent).toBe(CALLER);
		expect(within(alone).getByTestId('file-alone-header').textContent).toContain('not in this change');
		expect(within(alone).getByTestId('file-lines').textContent).toContain('def caller():');
		expect(within(alone).getByTestId('file-lines').textContent).toContain('return');
		expect(screen.queryByTestId('diff-view')).toBeNull();
		expect(document.activeElement?.textContent).toContain('the agent forgot this call');
	});

	it('heads a thread on it by its line and no side, as its lines are of no change', async () => {
		await goneToAThreadOnTheCaller();

		const bar = within(screen.getByTestId('file-alone-view')).getByTestId('thread-bar');
		expect(bar.textContent).toContain('Line 2');
		expect(bar.textContent).not.toContain('+');
	});

	it('takes a comment on its line, as any line does', async () => {
		const user = userEvent.setup();
		await goneToAThreadOnTheCaller();

		await user.click(screen.getByRole('button', { name: 'Comment on line 3' }));
		await user.type(screen.getByTestId('comment-input'), 'handle the lock here too');
		await user.click(screen.getByTestId('save-comment'));

		expect(review.threads.all.map((thread) => thread.anchor)).toContainEqual(
			expect.objectContaining({ file: CALLER, side: 'new', start_line: 3 })
		);
	});

	it('notes where the reader came into it from, and is put away back there, leaving no way back', async () => {
		await goneToAThreadOnTheCaller();
		expect(screen.getByTestId('go-back').textContent?.trim()).toBe('Back to a.py:1');

		await press('put-file-away');

		expect(screen.queryByTestId('file-alone-view')).toBeNull();
		expect(document.activeElement?.textContent?.trim()).toBe('1');
		expect(screen.queryByTestId('go-back')).toBeNull();
	});

	it('is put away past every place the reader left inside it, back to where they came from', async () => {
		await goneToAThreadOnTheCaller();
		// Left by hand, as jsdom lays nothing out to read a place from: the reader went on from line 3 of the file
		review.wayBack.note({
			view: 'file-alone',
			place: { within: CALLER, line: 'new:3', offset: 0 },
			called: 'caller.py:3',
			calledInFull: `${CALLER}:3`
		});
		flushSync();
		expect(screen.getByTestId('go-back').textContent?.trim()).toBe('Back to caller.py:3');

		await press('put-file-away');

		expect(document.activeElement?.textContent?.trim()).toBe('1');
		expect(screen.queryByTestId('go-back')).toBeNull();
	});

	it('shows Files chosen in the header while it is read, and leaves for the change’s files by it', async () => {
		await goneToAThreadOnTheCaller();
		expect(screen.getByTestId('read-as-files').getAttribute('aria-pressed')).toBe('true');
		expect(screen.getByTestId('base-named').textContent).toBe('uncommitted changes');

		await press('read-as-files');

		expect(screen.queryByTestId('file-alone-view')).toBeNull();
		expect(screen.getByTestId('diff-view').textContent).toContain('in a.py');
	});

	it('is walked into by n from the change’s threads, and out of again to the first of them', async () => {
		const user = userEvent.setup();
		review.threads.add(newComment({ file: 'a.py', startLine: 1, body: 'on the change' }));
		review.threads.add(newComment({ file: CALLER, startLine: 2, body: 'on the caller' }));
		flushSync();

		await user.keyboard('n');
		await cameToRest();
		await user.keyboard('n');
		await cameToRest();
		const second = document.activeElement?.textContent;
		await user.keyboard('n');
		await cameToRest();

		expect(second).toContain('on the caller');
		expect(screen.queryByTestId('file-alone-view')).toBeNull();
		expect(document.activeElement?.textContent).toContain('on the change');
	});

	it('says why it could not be read under its bar, and reads it again at Try again', async () => {
		server.refuse('GET /api/file-of-take', SERVER_FAILED, 'the repository could not be read');
		await goneToAThreadOnTheCaller();
		expect(screen.getByTestId('file-alone-failed').textContent).toBe('the repository could not be read');

		server.answer('GET /api/file-of-take', CALLER_OF_THE_TAKE);
		await press('read-file-again');

		expect(screen.queryByTestId('file-alone-failed')).toBeNull();
		expect(screen.getByTestId('file-lines').textContent).toContain('def caller():');
	});

	it('hands the keyboard to Try again where n takes the reader into it and its read fails', async () => {
		const user = userEvent.setup();
		server.refuse('GET /api/file-of-take', SERVER_FAILED, 'the repository could not be read');
		review.threads.add(newComment({ file: CALLER, startLine: 2, body: 'the agent forgot this call' }));
		flushSync();

		await user.keyboard('n');
		await cameToRest();

		expect(document.activeElement).toBe(screen.getByTestId('read-file-again'));
	});

	it('leaves the keyboard on Put away after Try again where the reader opened the file by its row', async () => {
		server.refuse('GET /api/file-of-take', SERVER_FAILED, 'the repository could not be read');
		await review.navigator.readAlone(CALLER);
		await cameToRest();

		server.answer('GET /api/file-of-take', CALLER_OF_THE_TAKE);
		await press('read-file-again');

		expect(document.activeElement).toBe(screen.getByTestId('put-file-away'));
	});

	it('is where going to a line of it takes the reader: on the line, the keyboard on its number', async () => {
		await review.navigator.goToLine(CALLER, { side: 'new', number: 2 }, null);
		await cameToRest();

		expect(within(screen.getByTestId('file-alone-view')).getByTestId('file-alone-heading').textContent).toBe(CALLER);
		expect(document.activeElement?.textContent?.trim()).toBe('2');
	});

	it('goes on at Try again to the thread n asked for, the keyboard on it', async () => {
		const user = userEvent.setup();
		server.refuse('GET /api/file-of-take', SERVER_FAILED, 'the repository could not be read');
		review.threads.add(newComment({ file: CALLER, startLine: 2, body: 'the agent forgot this call' }));
		flushSync();
		await user.keyboard('n');
		await cameToRest();
		// The reader reads why before pressing Try again: longer than the page waits for a thread's rows to be built
		const aWhileLater = performance.now() + READING_THE_FAILURE;
		vi.spyOn(performance, 'now').mockReturnValue(aWhileLater);

		server.answer('GET /api/file-of-take', CALLER_OF_THE_TAKE);
		await press('read-file-again');

		expect(document.activeElement?.textContent).toContain('the agent forgot this call');
	});
});

describe('a file the agent names that the change did not touch', () => {
	it('is opened alone at a press on its chip, where the review’s base holds it, noting where the reader came from', async () => {
		review = openReview({ files: [A_PY], facts: { answerer_attached: true } });
		render(ReviewScreen, { props: { review } });
		review.conversation.receive(
			agentWords('It is called from here.', { files: [namedFile(CALLER, { held_by_base: true })] })
		);
		flushSync();

		await press('answer-file');

		expect(within(screen.getByTestId('file-alone-view')).getByTestId('file-alone-heading').textContent).toBe(CALLER);
		expect(screen.getByTestId('go-back').textContent?.trim()).toBe('Back to a.py:1');
	});

	it('is opened with no line where it is not text, saying so under its bar, with nothing to try again', async () => {
		server.answer('GET /api/file-of-take', LOGO_OF_THE_TAKE);
		review = openReview({ files: [A_PY], facts: { answerer_attached: true } });
		render(ReviewScreen, { props: { review } });
		review.conversation.receive(agentWords('See the logo.', { files: [namedFile(LOGO, { held_by_base: true })] }));
		flushSync();

		await press('answer-file');

		const alone = within(screen.getByTestId('file-alone-view'));
		expect(alone.getByTestId('file-alone-heading').textContent).toBe(LOGO);
		expect(alone.getByText('Binary file — no preview')).toBeTruthy();
		expect(screen.queryByTestId('read-file-again')).toBeNull();
	});
});

describe('a file read alone, come to from nowhere', () => {
	it('is put away to the change’s files, with no way back offered', async () => {
		// A change of no file: there is no line to read, and so no place left as the reader is taken in
		openedOn([]);
		await goneToAThreadOnTheCaller();
		expect(screen.queryByTestId('go-back')).toBeNull();

		await press('put-file-away');

		expect(screen.queryByTestId('file-alone-view')).toBeNull();
		expect(screen.getByTestId('no-changes').textContent?.trim()).toBe('No changes found.');
	});
});

describe('a file read alone, as the change is taken again', () => {
	/** Take the change again, as a round landing does: the threads followed to these anchors, the diff these files. */
	async function retakenWith(files: DiffFile[], anchors: Anchor[]): Promise<void> {
		server.answer('POST /api/anchors/follow', { anchors });
		server.answer('GET /api/diff', diffResponse({ files, take: A_LATER_TAKE }));
		server.answer('GET /api/story', storyResponse());
		await review.takeRetakenDiff();
		await cameToRest();
	}

	beforeEach(async () => {
		openedOn([A_PY]);
		await goneToAThreadOnTheCaller();
	});

	it('gives way to the change’s files once the change touches it', async () => {
		const callerChanged = diffFile({ path: CALLER, hunks: [hunk([addedLine(1, 'import lock')])] });

		await retakenWith([A_PY, callerChanged], [review.threads.all[0].anchor]);

		expect(screen.queryByTestId('file-alone-view')).toBeNull();
		expect(screen.getAllByTestId('file-section').map((section) => section.dataset.path)).toEqual(['a.py', CALLER]);
	});

	it('leaves the keyboard on the line that held it, once the change touches the file', async () => {
		const callerChanged = diffFile({
			path: CALLER,
			hunks: [
				hunk([
					contextLine(1, 1, 'def caller():'),
					contextLine(2, 2, '    handler()'),
					contextLine(3, 3, '    return'),
					addedLine(4, 'lock()')
				])
			]
		});
		screen.getByRole('button', { name: 'Comment on line 3' }).focus();

		await retakenWith([A_PY, callerChanged], [review.threads.all[0].anchor]);

		// The change's files in its order: a.py, then the caller
		const [, caller] = screen.getAllByTestId('file-section');
		expect(document.activeElement).toBe(within(caller).getByRole('button', { name: 'Comment on line 3' }));
	});
});

describe('the tree, beside the change’s files and a file read alone', () => {
	beforeEach(() => {
		openedOn([A_PY]);
	});

	/** The rows the tree lists under "Not in this change", by what each says. */
	function listedOutside(): string[] {
		return screen.queryAllByTestId('outside-file').map((row) => row.textContent?.replace(/\s+/g, ' ').trim());
	}

	it('lists each file a thread is read alone in, with its threads, and none whose file is gone', () => {
		review.threads.add(newComment({ file: CALLER, startLine: 2, body: 'the agent forgot this call' }));
		review.threads.add(onAFileGone({ file: 'gone.py', body: 'on a file removed again' }));
		flushSync();

		expect(within(screen.getByTestId('sidebar')).getByText('Not in this change')).toBeTruthy();
		expect(listedOutside()).toEqual(['caller.py 1 src/']);
	});

	it('opens a file it lists alone at a press on its row, the row the current one', async () => {
		review.threads.add(newComment({ file: CALLER, startLine: 2, body: 'the agent forgot this call' }));
		flushSync();

		await press('outside-file');

		expect(screen.getByTestId('file-alone-heading').textContent).toBe(CALLER);
		expect(screen.getByTestId('outside-file').getAttribute('aria-current')).toBe('true');
	});

	it('keeps a file put away listed while a thread is read in it', async () => {
		await goneToAThreadOnTheCaller();

		await press('put-file-away');

		expect(listedOutside()).toEqual(['caller.py 1 src/']);
	});

	it('lists a file put away no more where nothing of the reader’s hangs on it', async () => {
		review.threads.add(newComment({ file: CALLER, startLine: 2, body: 'the agent forgot this call' }));
		flushSync();
		await press('outside-file');
		review.threads.remove(review.threads.all[0].id);
		await cameToRest();
		expect(listedOutside()).toEqual(['caller.py src/']);

		await press('put-file-away');

		expect(listedOutside()).toEqual([]);
	});

	it('keeps a file put away listed while a comment is being written on its line', async () => {
		const user = userEvent.setup();
		await goneToAThreadOnTheCaller();
		await user.click(screen.getByRole('button', { name: 'Comment on line 3' }));
		await user.type(screen.getByTestId('comment-input'), 'not sent yet');
		review.threads.remove(review.threads.all[0].id);
		await cameToRest();

		await press('put-file-away');

		expect(listedOutside()).toEqual(['caller.py src/']);
	});

	it('leaves the file read alone for the change’s files at a press on a file of the change', async () => {
		await goneToAThreadOnTheCaller();

		await press('file-item');

		expect(screen.queryByTestId('file-alone-view')).toBeNull();
		expect(screen.getByTestId('diff-view').textContent).toContain('in a.py');
	});
});

// A file of the change whose diff hides lines of it: above its first change, between its two, and below its last
const SESSION = 'src/session.py';
const SESSION_CHANGED = diffFile({
	path: SESSION,
	hunks: [
		hunk([removedLine(3, 'x = 1'), addedLine(3, 'x = 2')], { header: '@@ -3 +3 @@', old_start: 3, new_start: 3 }),
		hunk([contextLine(7, 7, 'def stop():'), addedLine(8, '    lock()'), contextLine(8, 9, '    pass')], {
			header: '@@ -7,2 +7,3 @@ def stop():',
			old_start: 7,
			new_start: 7
		})
	]
});
// The file as the take holds it, from its first line to its last
const SESSION_OF_THE_TAKE: FileOfTakeResponse = {
	path: SESSION,
	hunks: [
		hunk(
			[
				'import os',
				'import sys',
				'x = 2',
				'def run():',
				'    serve()',
				'',
				'def stop():',
				'    lock()',
				'    pass',
				'END = 1'
			].map((content, index) => contextLine(null, index + 1, content)),
			{ header: '' }
		)
	],
	unshown: null,
	commentable: true
};

/** A function the change touched in the file, defined on a line of its new side and standing on that line alone. */
function touchedName(name: string, line: number): TouchedName {
	return {
		name,
		defined_as: 'function',
		change: 'modified',
		side: 'new',
		line,
		column: 5,
		stands_on: [{ side: 'new', first: line, last: line }]
	};
}

describe('a file of the change, read whole', () => {
	beforeEach(() => {
		server.answer('GET /api/file-of-take', SESSION_OF_THE_TAKE);
		server.answer('GET /api/names-touched', {
			take: FIRST_TAKE,
			files: [{ path: SESSION, names: [touchedName('run', 4), touchedName('stop', 7)] }]
		});
		openedOn([A_PY, SESSION_CHANGED]);
	});

	/** The section the change's file is drawn in among the change's files. */
	function sessionInTheChange(): HTMLElement {
		const [, session] = screen.getAllByTestId('file-section');
		return session;
	}

	/** Open the change's file whole at the icon on its bar. */
	async function openedWhole(): Promise<void> {
		await userEvent.setup({ delay: null }).click(within(sessionInTheChange()).getByTestId('read-whole-file'));
		await cameToRest();
	}

	it('opens at the icon on its bar: every line, its change in it, read at once, with no gap or hunk header', async () => {
		await openedWhole();

		const alone = within(screen.getByTestId('file-alone-view'));
		expect(alone.getByTestId('file-alone-heading').textContent).toBe(SESSION);
		expect(alone.getByTestId('file-alone-header').textContent).toContain('modified');
		const lines = alone.getByTestId('file-lines').textContent;
		expect(lines).toContain('import os');
		expect(lines).toContain('x = 1');
		expect(lines).toContain('x = 2');
		expect(lines).toContain('    serve()');
		expect(lines).toContain('    lock()');
		expect(lines).toContain('END = 1');
		expect(alone.queryAllByTestId('hunk-gap')).toEqual([]);
		expect(alone.queryAllByTestId('hunk-header')).toEqual([]);
		expect(server.requestsTo('GET /api/file-of-take')).toHaveLength(1);
	});

	it('opens at o on the file the reader is at, the keyboard on its first line', async () => {
		const user = userEvent.setup();
		review.threads.add(newComment({ file: SESSION, startLine: 3, body: 'why two' }));
		flushSync();
		await user.keyboard('n');
		await cameToRest();

		await user.keyboard('o');
		await cameToRest();

		const alone = within(screen.getByTestId('file-alone-view'));
		expect(alone.getByTestId('file-lines').textContent).toContain('END = 1');
		expect(document.activeElement).toBe(alone.getByRole('button', { name: 'Comment on line 1' }));
	});

	it('opens at Enter on the icon on its bar, the keyboard on its first line', async () => {
		const user = userEvent.setup();
		within(sessionInTheChange()).getByTestId('read-whole-file').focus();

		await user.keyboard('{Enter}');
		await cameToRest();

		const alone = within(screen.getByTestId('file-alone-view'));
		expect(document.activeElement).toBe(alone.getByRole('button', { name: 'Comment on line 1' }));
	});

	it('is drawn as it stands under a narrower base that leaves its change out, and stands under Read whole', async () => {
		await openedWhole();
		server.answer(
			'GET /api/diff',
			diffResponse({ files: [A_PY], own_paths: [A_PY.path, SESSION], base: sinceRound(1) })
		);

		await review.diff.setBase('round:1');
		await cameToRest();

		const alone = within(screen.getByTestId('file-alone-view'));
		expect(alone.getByTestId('file-alone-header').textContent).toContain('no changes since round 1');
		expect(alone.getByTestId('file-lines').textContent).not.toContain('x = 1');
		expect(within(screen.getByTestId('read-whole')).getByTestId('file-item').getAttribute('aria-current')).toBe('true');
		expect(screen.queryByTestId('not-in-this-change')).toBeNull();
	});

	it('lists under Read whole the names of it the tree’s filter finds', async () => {
		await openedWhole();

		review.layout.fileTree.setFilter('stop');
		await cameToRest();

		const names = within(screen.getByTestId('read-whole')).getAllByTestId('name-item');
		expect(names.map((row) => row.textContent?.includes('stop'))).toEqual([true]);
	});

	it('hangs a thread on a line its diff hid under that line', async () => {
		review.threads.add(newComment({ file: SESSION, startLine: 5, quote: ['    serve()'], body: 'serve what' }));
		flushSync();

		await openedWhole();

		const alone = within(screen.getByTestId('file-alone-view'));
		expect(alone.getByTestId('raw-view').textContent).toContain('serve what');
		expect(alone.queryByTestId('unplaced-threads')).toBeNull();
	});

	it('is walked by n to a thread on it, in it, the keyboard on the thread', async () => {
		const user = userEvent.setup();
		review.threads.add(newComment({ file: SESSION, startLine: 5, quote: ['    serve()'], body: 'serve what' }));
		await openedWhole();

		await user.keyboard('n');
		await cameToRest();

		expect(screen.getByTestId('file-alone-view')).toBeTruthy();
		expect(document.activeElement?.textContent).toContain('serve what');
	});

	it('leaves the gaps of the change’s files as they were once put away', async () => {
		const gapsBefore = within(sessionInTheChange()).getAllByTestId('hunk-gap').length;
		await openedWhole();

		await press('put-file-away');

		expect(screen.queryByTestId('file-alone-view')).toBeNull();
		expect(within(sessionInTheChange()).getAllByTestId('hunk-gap')).toHaveLength(gapsBefore);
	});

	it('is left at b for where the reader was', async () => {
		const user = userEvent.setup();
		await openedWhole();

		await user.keyboard('b');
		await cameToRest();

		expect(screen.queryByTestId('file-alone-view')).toBeNull();
		expect(screen.getByTestId('diff-view').textContent).toContain('x = 2');
	});

	it('stands in the tree under Read whole, current, while no row of the change’s files is', async () => {
		await openedWhole();

		const readWhole = within(screen.getByTestId('read-whole'));
		expect(readWhole.getByText('Read whole')).toBeTruthy();
		expect(readWhole.getByTestId('file-item').textContent).toContain('session.py');
		expect(screen.getAllByTestId('file-item').map((row) => row.getAttribute('aria-current'))).toEqual([
			null,
			null,
			'true'
		]);
	});

	it('is not listed among the files the change did not touch', async () => {
		await openedWhole();

		expect(screen.queryByTestId('not-in-this-change')).toBeNull();
	});

	it('is read again, and stays whole, as the change is taken again', async () => {
		// The take after it changes the file's first line too, which its diff hides
		const retaken = {
			...SESSION_CHANGED,
			hunks: [hunk([removedLine(1, 'import os'), addedLine(1, 'import re')], { old_start: 1, new_start: 1 })]
		};
		await openedWhole();
		server.answer('GET /api/file-of-take', {
			...SESSION_OF_THE_TAKE,
			hunks: [hunk([contextLine(null, 1, 'import re'), contextLine(null, 2, 'END = 2')], { header: '' })]
		});
		server.answer('POST /api/anchors/follow', { anchors: [] });
		server.answer('GET /api/diff', diffResponse({ files: [A_PY, retaken], take: A_LATER_TAKE }));
		server.answer('GET /api/story', storyResponse());

		await review.takeRetakenDiff();
		await cameToRest();

		expect(within(screen.getByTestId('file-alone-view')).getByTestId('file-lines').textContent).toContain('END = 2');
	});
});
