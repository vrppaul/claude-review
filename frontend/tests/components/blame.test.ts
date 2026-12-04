import { describe, it, expect } from 'vitest';
import { render, waitFor, within } from '@testing-library/svelte';
import { userEvent } from '@testing-library/user-event';
import FileSection from '$lib/components/FileSection.svelte';
import { Settings } from '$lib/reader/settings.svelte';
import { lineAnchor } from '$lib/anchors/line';
import type {
	BlameResponse,
	Check,
	Commit,
	DiffLayout,
	HeldThread,
	LineHistoryResponse,
	LinesChange
} from '$lib/types';
import { failedCheck, failure } from '../checks';
import { addedLine, contextLine, diffFile, hunk, removedLine, sinceRound } from '../diff';
import { fakeServer, keepingSettings, SERVER_ERROR, type FakeServer } from '../fake-server';
import { inReview, leavePage, openReview } from '../review';
import { scriptTheScroll, scrollTo } from '../scripted-scroll';

const PATH = 'src/core/session.py';
const WROTE_IT = commit('a1b2c3d4e5', 'feat: a session of its own');
const RENAMED_IT = commit('f6e5d4c3b2', 'refactor: one name for the session');

/** A commit as the server says it, made a month before the test runs. */
function commit(sha: string, summary: string): Commit {
	return { sha: `${sha}0000000000000000000000000000000`, author: 'Ada', at: Date.now() - 2_678_400_000, summary };
}

// A file whose first two lines one commit wrote, a line added between them and the third, and its fourth, which
// another commit wrote last, removed
const file = diffFile({
	path: PATH,
	hunks: [
		hunk([
			contextLine(1, 1, 'import os'),
			contextLine(2, 2, 'import sys'),
			addedLine(3, 'import re'),
			contextLine(3, 4, 'import json'),
			removedLine(4, 'session = None')
		])
	]
});
const BLAME: BlameResponse = {
	runs: [
		{ first: 1, last: 3, commit: WROTE_IT },
		{ first: 4, last: 4, commit: RENAMED_IT }
	]
};

/** A thread on the file's first line, which its first run of blame holds. */
const THREAD_ON_LINE_ONE: HeldThread = {
	thread_id: 'comment-1',
	anchor: lineAnchor(PATH, 'new', 1, 1, ['import os']),
	severity: 'note',
	body: 'Why both?',
	images: [],
	turns: [],
	raised_by: 'reader',
	resolved: false
};
const CHECK_FAILING_ON_LINE_ONE = failedCheck([failure({ path: PATH, line: 1, held_by_base: true })]);

/** What hangs under the file's first line, in each layout. */
const HUNG_UNDER_LINE_ONE: Record<string, { layout: DiffLayout; held: HeldThread[]; checks: Check[] }> = {
	'unified, a thread': { layout: 'unified', held: [THREAD_ON_LINE_ONE], checks: [] },
	'unified, a check failing': { layout: 'unified', held: [], checks: [CHECK_FAILING_ON_LINE_ONE] },
	'split, a thread': { layout: 'split', held: [THREAD_ON_LINE_ONE], checks: [] },
	'split, a check failing': { layout: 'split', held: [], checks: [CHECK_FAILING_ON_LINE_ONE] }
};

/** A change to the lines a history is asked of, with a message whose body runs past its first lines. */
function change(made: Commit, body: string): LinesChange {
	return { commit: made, body, hunks: [hunk([removedLine(1, 'import os'), addedLine(1, 'import os, sys')])] };
}

const HISTORY: LineHistoryResponse = {
	changes: [change(RENAMED_IT, 'One name\nfor the\nsession\neverywhere'), change(WROTE_IT, '')],
	older: 0
};

/** A server that says who changed the file's lines, and how its first two came to be. */
function blamingServer(): FakeServer {
	const server = fakeServer();
	server.answer('GET /api/blame', BLAME);
	server.answer('GET /api/line-history', HISTORY);
	return server;
}

describe('who changed each line of a file last', () => {
	it('shows in a column beside its lines once its toggle is pressed, and goes once it is pressed again', async () => {
		const user = userEvent.setup();
		const server = blamingServer();
		const review = openReview({ files: [file] });
		const { getByTestId, findAllByTestId, queryAllByTestId } = render(FileSection, inReview(review, { file }));
		expect(queryAllByTestId('blame-label')).toEqual([]);

		await user.click(getByTestId('toggle-blame'));

		expect(await findAllByTestId('blame-label')).not.toEqual([]);
		expect(server.requestsTo('GET /api/blame')).toMatchObject([{ query: { path: PATH } }]);

		await user.click(getByTestId('toggle-blame'));

		expect(queryAllByTestId('blame-label')).toEqual([]);
	});

	it('shows on every file while the reader sets it so, each toggle pressed', async () => {
		const server = blamingServer();
		keepingSettings(server);
		const other = { ...file, path: 'src/core/store.py' };
		const settings = new Settings();
		const review = openReview({ files: [file, other], settings });
		await settings.change({ blame_every_file: true });

		const first = within(render(FileSection, inReview(review, { file })).container);
		const second = within(render(FileSection, inReview(review, { file: other })).container);

		expect(await first.findAllByTestId('blame-label')).not.toEqual([]);
		expect(await second.findAllByTestId('blame-label')).not.toEqual([]);
		expect(first.getByTestId('toggle-blame').getAttribute('aria-pressed')).toBe('true');
		expect(second.getByTestId('toggle-blame').getAttribute('aria-pressed')).toBe('true');
	});

	it('is read, on every file, only for those whose lines the reader comes near', async () => {
		scriptTheScroll();
		const server = blamingServer();
		keepingSettings(server);
		const other = { ...file, path: 'src/core/store.py' };
		const settings = new Settings();
		const review = openReview({ files: [file, other], settings });
		await settings.change({ blame_every_file: true });
		const near = within(render(FileSection, inReview(review, { file })).container);
		render(FileSection, inReview(review, { file: other }));

		scrollTo(near.getByTestId('file-section'));

		expect(await near.findAllByTestId('blame-label')).not.toEqual([]);
		expect(server.requestsTo('GET /api/blame')).toMatchObject([{ query: { path: PATH } }]);
	});

	it('says why it could not be read under the bar, and reads it again at Try again', async () => {
		const user = userEvent.setup();
		const server = blamingServer();
		server.refuse('GET /api/blame', SERVER_ERROR, 'git could not say');
		const review = openReview({ files: [file] });
		const { getByTestId, findByTestId, findAllByTestId } = render(FileSection, inReview(review, { file }));
		await user.click(getByTestId('toggle-blame'));
		expect((await findByTestId('blame-failed')).textContent).toContain('git could not say');

		server.answer('GET /api/blame', BLAME);
		await user.click(getByTestId('blame-again'));

		expect(await findAllByTestId('blame-label')).not.toEqual([]);
		expect(server.requestsTo('GET /api/blame')).toHaveLength(2);
	});

	it('hands the keyboard to the first run once Try again reads it', async () => {
		const user = userEvent.setup();
		const server = blamingServer();
		server.refuse('GET /api/blame', SERVER_ERROR, 'git could not say');
		const review = openReview({ files: [file] });
		const { getByTestId, findByTestId, getAllByTestId } = render(FileSection, inReview(review, { file }));
		await user.click(getByTestId('toggle-blame'));
		await findByTestId('blame-failed');
		server.answer('GET /api/blame', BLAME);

		await user.click(getByTestId('blame-again'));

		await waitFor(() => expect(document.activeElement).toBe(getAllByTestId('blame-label')[0]));
	});

	it("is not offered while the diff is read against a base narrower than the review's own", () => {
		blamingServer();
		const review = openReview({ files: [file], diff: { base: sinceRound(1) } });
		const { queryByTestId } = render(FileSection, inReview(review, { file }));

		expect(queryByTestId('toggle-blame')).toBeNull();
	});

	it('stays as the reader chose it on a file once the page opens again', async () => {
		const user = userEvent.setup();
		blamingServer();
		const before = render(FileSection, inReview(openReview({ files: [file] }), { file }));
		await user.click(before.getByTestId('toggle-blame'));
		before.unmount();

		const reopened = render(FileSection, inReview(openReview({ files: [file] }), { file }));

		expect(reopened.getByTestId('toggle-blame').getAttribute('aria-pressed')).toBe('true');
	});

	it('follows the setting again on a file the reader turned back to what it says', async () => {
		const user = userEvent.setup();
		const server = blamingServer();
		keepingSettings(server);
		const settings = new Settings();
		const review = openReview({ files: [file], settings });
		const { getByTestId } = render(FileSection, inReview(review, { file }));
		await user.click(getByTestId('toggle-blame'));
		await user.click(getByTestId('toggle-blame'));

		await settings.change({ blame_every_file: true });

		expect(getByTestId('toggle-blame').getAttribute('aria-pressed')).toBe('true');
	});

	it("labels each run on its first row, again past a line the change added, and leaves the change's own lines bare", async () => {
		const user = userEvent.setup();
		blamingServer();
		const review = openReview({ files: [file] });
		const { getByTestId, findAllByTestId } = render(FileSection, inReview(review, { file }));

		await user.click(getByTestId('toggle-blame'));

		const labels = await findAllByTestId('blame-label');
		expect(labels.map((label) => label.textContent)).toEqual([
			expect.stringContaining(WROTE_IT.summary),
			expect.stringContaining(WROTE_IT.summary),
			expect.stringContaining(RENAMED_IT.summary)
		]);
	});

	it('labels a run again past what hangs under one of its lines, in either layout', async () => {
		keepingSettings(blamingServer());
		const labelled: Record<string, (string | null)[]> = {};
		for (const [name, hung] of Object.entries(HUNG_UNDER_LINE_ONE)) {
			// Each case on a page that keeps nothing of the case before: a thread its draft kept would hang there too
			leavePage();
			localStorage.clear();
			const review = openReview({ files: [file], held: hung.held, facts: { checks: hung.checks } });
			await review.settings.change({ diff_layout: hung.layout, blame_every_file: true });
			const drawn = render(FileSection, inReview(review, { file }));
			labelled[name] = (await drawn.findAllByTestId('blame-label')).map((label) => label.textContent);
			drawn.unmount();
		}

		const wroteTwiceThenRenamed = [
			expect.stringContaining(WROTE_IT.summary),
			expect.stringContaining(WROTE_IT.summary),
			expect.stringContaining(WROTE_IT.summary),
			expect.stringContaining(RENAMED_IT.summary)
		];
		expect(labelled).toEqual({
			'unified, a thread': wroteTwiceThenRenamed,
			'unified, a check failing': wroteTwiceThenRenamed,
			'split, a thread': wroteTwiceThenRenamed,
			'split, a check failing': wroteTwiceThenRenamed
		});
	});
});

describe('the history of a run of lines', () => {
	/** The file's blame shown, its first run's history opened. */
	async function historyOpened() {
		const user = userEvent.setup();
		const server = blamingServer();
		const review = openReview({ files: [file] });
		const drawn = render(FileSection, inReview(review, { file }));
		await user.click(drawn.getByTestId('toggle-blame'));
		const [first] = await drawn.findAllByTestId('blame-label');
		await user.click(first!);
		return { user, server, ...drawn };
	}

	it('closes at a press on the label it opened by', async () => {
		const { user, findByTestId, getAllByTestId, queryByTestId } = await historyOpened();
		await findByTestId('blame-history-summary');

		await user.click(getAllByTestId('blame-label')[0]!);

		expect(queryByTestId('blame-history')).toBeNull();
	});

	it('goes with its label as the setting puts who changed the lines away, and stays gone once it shows them again', async () => {
		const user = userEvent.setup();
		const server = blamingServer();
		keepingSettings(server);
		const settings = new Settings();
		const review = openReview({ files: [file], settings });
		await settings.change({ blame_every_file: true });
		const { findAllByTestId, findByTestId, queryByTestId } = render(FileSection, inReview(review, { file }));
		await user.click((await findAllByTestId('blame-label'))[0]!);
		await findByTestId('blame-history-summary');
		await settings.change({ blame_every_file: false });

		await settings.change({ blame_every_file: true });

		await findAllByTestId('blame-label');
		expect(queryByTestId('blame-history')).toBeNull();
	});

	it('opens by its label at the newest change, asking for the lines of the run drawn', async () => {
		const { server, findByTestId, getByText } = await historyOpened();

		expect((await findByTestId('blame-history-summary')).textContent).toBe(RENAMED_IT.summary);
		expect(getByText('History of lines 1–2')).toBeTruthy();
		expect(server.requestsTo('GET /api/line-history')).toMatchObject([
			{ query: { path: PATH, first: '1', last: '2' } }
		]);
	});

	it('steps to the older change and back, each end its way off', async () => {
		const { user, findByTestId, getByTestId } = await historyOpened();
		await findByTestId('blame-history-summary');
		expect(getByTestId('blame-newer')).toHaveProperty('disabled', true);

		await user.click(getByTestId('blame-older'));

		expect(getByTestId('blame-history-summary').textContent).toBe(WROTE_IT.summary);
		expect(getByTestId('blame-history-position').textContent?.trim()).toBe('1 of 2');
		expect(getByTestId('blame-older')).toHaveProperty('disabled', true);

		await user.click(getByTestId('blame-newer'));

		expect(getByTestId('blame-history-summary').textContent).toBe(RENAMED_IT.summary);
		expect(getByTestId('blame-history-position').textContent?.trim()).toBe('2 of 2');
	});

	it('says at its oldest how many older changes it leaves out', async () => {
		const server = blamingServer();
		server.answer('GET /api/line-history', { ...HISTORY, older: 12 });
		const user = userEvent.setup();
		const review = openReview({ files: [file] });
		const drawn = render(FileSection, inReview(review, { file }));
		await user.click(drawn.getByTestId('toggle-blame'));
		await user.click((await drawn.findAllByTestId('blame-label'))[0]!);
		await drawn.findByTestId('blame-history-summary');

		await user.click(drawn.getByTestId('blame-older'));

		expect(drawn.getByTestId('blame-history-older').textContent).toContain('12 older changes are not shown');
	});

	it('is read once, and shown again as read when the run is opened again', async () => {
		const { user, server, findByTestId, getAllByTestId } = await historyOpened();
		await findByTestId('blame-history-summary');
		await user.click(getAllByTestId('blame-label')[0]!);

		await user.click(getAllByTestId('blame-label')[0]!);

		expect((await findByTestId('blame-history-summary')).textContent).toBe(RENAMED_IT.summary);
		expect(server.requestsTo('GET /api/line-history')).toHaveLength(1);
	});

	it('reads the whole message once asked, and folds it again', async () => {
		const { user, findByTestId } = await historyOpened();
		const whole = await findByTestId('blame-whole-message');
		expect(whole.getAttribute('aria-expanded')).toBe('false');

		await user.click(whole);

		expect(whole.getAttribute('aria-expanded')).toBe('true');
		expect(whole.textContent?.trim()).toBe('Fold the message');
	});
});
