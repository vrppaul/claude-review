import { describe, it, expect, beforeEach } from 'vitest';
import { render } from '@testing-library/svelte';
import { userEvent } from '@testing-library/user-event';
import FinishReview from '$lib/components/FinishReview.svelte';
import { said } from '../elements';
import { fakeServer } from '../fake-server';
import { finding, takeFindings } from '../findings';
import { settled } from '../settled';
import { newComment } from '../new-comment';
import { SEND_LIMITS } from '../pasted-images';
import { handedPush, handOverNext } from '../pushes';
import type { Review } from '$lib/review/review.svelte';
import { inReview, openReview } from '../review';

// The longest text a test's server takes, short enough to type past
const SHORTEST = 5;
// What the server says once a review is sent for good
const SENT_FOR_GOOD = { markdown: '## Comments', comment_count: 1, round: 1, ended: true };

/** A review, opened with what its server says, whose pane the reader finishes it from is open. */
function openToFinish(...told: Parameters<typeof openReview>): Review {
	const opened = openReview(...told);
	opened.submission.setFinishing(true);
	return opened;
}

describe('finishing a review', () => {
	let review: Review;

	beforeEach(() => {
		review = openToFinish();
	});

	it('counts the comments about to go', () => {
		review.threads.add(newComment({ file: 'file.ts', startLine: 1, body: 'fix this' }));
		review.threads.add(newComment({ file: 'file.ts', startLine: 5, body: 'and this' }));

		const { getByTestId } = render(FinishReview, inReview(review));

		expect(said(getByTestId('finish-count'))).toBe('2 comments');
	});

	it('says one comment, not one comments', () => {
		review.threads.add(newComment({ file: 'file.ts', startLine: 1, body: 'fix' }));

		const { getByTestId } = render(FinishReview, inReview(review));

		expect(said(getByTestId('finish-count'))).toBe('1 comment');
	});

	it('says a summary alone is a review when nothing is written', () => {
		const { queryByTestId, getByText } = render(FinishReview, inReview(review));

		expect(queryByTestId('finish-comment')).toBeNull();
		expect(getByText(/A summary on its own is a review too/)).toBeTruthy();
	});

	it('counts what is still unsent once rounds are being sent', () => {
		review.answerer.setAttached(true);
		review.threads.add(newComment({ file: 'file.ts', startLine: 1, body: 'fix' }));

		const { getByTestId } = render(FinishReview, inReview(review));

		expect(said(getByTestId('finish-count'))).toBe('1 unsent of 1');
		expect(getByTestId('modal-submit').textContent).toContain('Send round');
		expect(getByTestId('end-review')).toBeTruthy();
	});

	it('says the round a thread went in only of one the agent has whole', () => {
		review.answerer.setAttached(true);
		review.threads.add(newComment({ file: 'file.ts', startLine: 1, body: 'kept as it went' }));
		const saidMore = review.threads.add(newComment({ file: 'file.ts', startLine: 2, body: 'said more since' }));
		handOverNext(review, handedPush(review.threads.all));
		review.threads.addTurn(saidMore, { author: 'reader', body: 'and this', images: [] });

		const { getAllByTestId } = render(FinishReview, inReview(review));

		expect(getAllByTestId('finish-comment').map((card) => said(card).includes('round 1'))).toEqual([true, false]);
	});

	it('sends a round only with something new in it', async () => {
		review.answerer.setAttached(true);
		review.threads.add(newComment({ file: 'file.ts', startLine: 1, body: 'fix' }));
		handOverNext(review, handedPush(review.threads.all));

		const { getByTestId } = render(FinishReview, inReview(review));
		const send = getByTestId('modal-submit') as HTMLButtonElement;
		expect(send.disabled).toBe(true);

		await userEvent.type(getByTestId('review-body'), 'And one more thing');
		expect(send.disabled).toBe(false);
	});

	it('offers only the final send once the agent has gone', () => {
		review.answerer.setAttached(true);
		review.answerer.setAttached(false);
		review.threads.add(newComment({ file: 'file.ts', startLine: 1, body: 'fix' }));

		const { getByTestId, queryByTestId } = render(FinishReview, inReview(review));

		expect(getByTestId('modal-submit').textContent).not.toContain('Send round');
		expect(queryByTestId('end-review')).toBeNull();
	});

	it('shows each comment in full before it is sent', () => {
		const long =
			'This reads the clock twice per call, so a sweep can see two different ' +
			'instants and drop a session that was alive when it started.';
		review.threads.add(newComment({ file: 'src/app.ts', startLine: 42, body: long }));

		const { getByText, getByTestId } = render(FinishReview, inReview(review));

		// The last screen before sending is the wrong place to truncate
		expect(getByText(long)).toBeTruthy();
		expect(getByTestId('modal-comment-ref').textContent).toContain('src/app.ts');
	});

	it('takes the reader to a comment from a press on its words, as from the line it hangs on', async () => {
		review.threads.add(newComment({ file: 'file.ts', startLine: 1, body: 'Rename this' }));
		const { getByText } = render(FinishReview, inReview(review));

		await userEvent.setup().click(getByText('Rename this'));

		expect(review.submission.finishing).toBe(false);
	});

	it('shows a suggestion as the change it makes, never as its fence', () => {
		review.threads.add(
			newComment({
				file: 'src/app.ts',
				startLine: 42,
				quote: ['const limit = 3;'],
				body: 'Name it:\n\n```suggestion\nconst limit = MAX_LINES;\n```'
			})
		);

		const { getByTestId, getAllByTestId } = render(FinishReview, inReview(review));

		expect(getByTestId('finish-comment-below').textContent).not.toContain('```');
		expect(getByTestId('finish-comment-below').textContent).toContain('Name it:');
		expect(getAllByTestId('suggestion-line').map((line) => line.textContent)).toEqual([
			'−const limit = 3;',
			'+const limit = MAX_LINES;'
		]);
	});

	it('cannot be sent with nothing written', () => {
		const { getByTestId } = render(FinishReview, inReview(review));

		expect((getByTestId('modal-submit') as HTMLButtonElement).disabled).toBe(true);
	});

	it('takes no longer a summary than the server takes', async () => {
		review = openToFinish({ facts: { limits: { ...SEND_LIMITS, max_text_length: SHORTEST } } });
		const { getByTestId } = render(FinishReview, inReview(review));

		await userEvent.type(getByTestId('review-body'), 'Longer than that');

		expect(review.submission.body).toBe('Longe');
	});

	it('can be sent with only a summary', async () => {
		const { getByTestId } = render(FinishReview, inReview(review));

		await userEvent.type(getByTestId('review-body'), 'General feedback');

		expect((getByTestId('modal-submit') as HTMLButtonElement).disabled).toBe(false);
	});

	it('sends the review when asked', async () => {
		const server = fakeServer();
		server.answer('POST /api/submit', SENT_FOR_GOOD);
		review.threads.add(newComment({ file: 'file.ts', startLine: 1, body: 'fix' }));

		const { getByTestId } = render(FinishReview, inReview(review));
		await userEvent.click(getByTestId('modal-submit'));

		expect(server.requestsTo('POST /api/submit')).toHaveLength(1);
		expect(review.link.ending).toBe('finished');
	});
});

describe('what the rules found, as the review is finished', () => {
	/** Two functions inside others and a short name go with the round; a short name a round sent went with round 1. */
	const FOUND = takeFindings({
		findings: [
			finding({ fingerprint: 'nested-in-app', path: 'src/app.py', line: 21 }),
			finding({ fingerprint: 'nested-in-shop', path: 'src/shop.py', line: 13 }),
			finding({
				fingerprint: 'short-in-app',
				rule: 'builtin/python/short-name',
				title: 'Short name',
				path: 'src/app.py',
				line: 3
			}),
			finding({
				fingerprint: 'short-sent',
				rule: 'builtin/python/short-name',
				title: 'Short name',
				path: 'src/app.py',
				line: 9,
				goes: false,
				sent_in_round: 1
			})
		]
	});

	it('counts what goes with the round on Send, and sends a round of it alone', () => {
		const review = openToFinish({ findings: FOUND });
		review.answerer.setAttached(true);

		const { getByTestId } = render(FinishReview, inReview(review));

		expect(said(getByTestId('unsent-count'))).toBe('3');
		expect(said(getByTestId('finish-count'))).toBe('3 unsent of 4');
		expect((getByTestId('modal-submit') as HTMLButtonElement).disabled).toBe(false);
	});

	it('folds what goes to how many, and opens it by rule, each place a way to its line', async () => {
		const review = openToFinish({ findings: FOUND });
		review.answerer.setAttached(true);
		const { getAllByTestId } = render(FinishReview, inReview(review));
		const [sentWithRoundOne, going] = getAllByTestId('finish-findings-toggle');
		expect([said(sentWithRoundOne), said(going)]).toEqual([
			'1 finding by the rules round 1',
			'3 findings by the rules'
		]);

		await userEvent.click(going);

		expect(getAllByTestId('finish-findings-rule').map(said)).toEqual(['Function inside a function 2', 'Short name 1']);
		expect(getAllByTestId('finish-finding-place').map(said)).toEqual([
			'src/app.py · Line 21',
			'src/shop.py · Line 13',
			'src/app.py · Line 3'
		]);

		await userEvent.click(getAllByTestId('finish-finding-place')[0]);

		expect(review.submission.finishing).toBe(false);
	});

	it('names the language of a rule whose name another rule of the round shares', async () => {
		const ofTwoLanguages = takeFindings({
			findings: [
				finding({ fingerprint: 'nested-in-app', path: 'src/app.py', line: 21 }),
				finding({
					fingerprint: 'nested-in-view',
					rule: 'builtin/script/nested-function',
					language: 'JavaScript and TypeScript',
					path: 'src/view.ts',
					line: 4
				}),
				finding({
					fingerprint: 'short-in-app',
					rule: 'builtin/python/short-name',
					title: 'Short name',
					path: 'src/app.py',
					line: 3
				})
			]
		});
		const review = openToFinish({ findings: ofTwoLanguages });
		review.answerer.setAttached(true);
		const { getAllByTestId } = render(FinishReview, inReview(review));

		await userEvent.click(getAllByTestId('finish-findings-toggle')[0]);

		expect(getAllByTestId('finish-findings-rule').map(said)).toEqual([
			'Function inside a function Python 1',
			'Function inside a function JavaScript and TypeScript 1',
			'Short name 1'
		]);
	});

	it('stays open as the reader left it while the pane is put away and opened again', async () => {
		const review = openToFinish({ findings: FOUND });
		review.answerer.setAttached(true);
		const { getAllByTestId } = render(FinishReview, inReview(review));
		await userEvent.click(getAllByTestId('finish-findings-toggle')[1]);

		review.submission.setFinishing(false);
		await settled();
		review.submission.setFinishing(true);
		await settled();

		expect(getAllByTestId('finish-findings-toggle').map((head) => head.getAttribute('aria-expanded'))).toEqual([
			'false',
			'true'
		]);
	});
});

describe('the line a comment sits on, before it is sent', () => {
	let review: Review;

	beforeEach(() => {
		review = openToFinish();
	});

	it('marks a comment that sits on a removed line', () => {
		review.threads.add(newComment({ file: 'src/app.ts', side: 'old', startLine: 42, body: 'why was this dropped' }));

		const { getByTestId } = render(FinishReview, inReview(review));

		expect(said(getByTestId('modal-comment-ref'))).toBe('src/app.ts · Removed line 42');
	});

	it('leaves a comment on the current version unmarked', () => {
		review.threads.add(newComment({ file: 'src/app.ts', startLine: 42, endLine: 47, body: 'tighten this' }));

		const { getByTestId } = render(FinishReview, inReview(review));

		expect(said(getByTestId('modal-comment-ref'))).toBe('src/app.ts · Lines 42-47');
	});
});

describe('a comment still open in its field as the review is finished', () => {
	// Where the reader started a comment and left it open
	const PICKED = { side: 'new' as const, startLine: 3, endLine: 4, opensBelow: { side: 'new' as const, number: 4 } };
	let review: Review;

	beforeEach(() => {
		review = openToFinish();
	});

	/** Start a comment on lines of a file and type into it, without adding it. */
	function leftOpen(text: string): void {
		review.threads.writing.pickLines('file.ts', PICKED, ['a', 'b']);
		const [field] = review.threads.writing.onLinesOf('file.ts');
		if (!field) throw new Error('No field was opened');
		field.text = text;
	}

	it('is listed in the pane as going with the review, where it is and what it says', () => {
		leftOpen('half a thought');

		const { getByTestId, queryByText } = render(FinishReview, inReview(review));

		expect(said(getByTestId('open-fields'))).toContain('1 comment still open goes with the review');
		expect(said(getByTestId('open-field'))).toContain('file.ts · Lines 3-4');
		expect(said(getByTestId('open-field'))).toContain('half a thought');
		expect(queryByText(/Nothing written yet/)).toBeNull();
	});

	it('goes with a round, rather than being left behind', async () => {
		const server = fakeServer();
		server.answer('POST /api/submit', { markdown: '## Round', comment_count: 1, round: 1, ended: false });
		review.answerer.setAttached(true);
		leftOpen('half a thought');

		await review.submission.send();

		expect(server.bodiesSentTo('POST /api/submit')).toMatchObject([{ threads: [{ body: 'half a thought' }] }]);
		expect(review.threads.writing.onLinesOf('file.ts')).toEqual([]);
	});

	it('goes with the final review, rather than being forgotten with the draft', async () => {
		const server = fakeServer();
		server.answer('POST /api/submit', SENT_FOR_GOOD);
		leftOpen('half a thought');

		await review.submission.send();

		expect(server.bodiesSentTo('POST /api/submit')).toMatchObject([
			{ threads: [{ body: 'half a thought' }], end: true }
		]);
	});

	it('is not a field opened and left empty', () => {
		leftOpen('   ');

		const { queryByTestId, getByText } = render(FinishReview, inReview(review));

		expect(queryByTestId('open-fields')).toBeNull();
		expect(getByText(/Nothing written yet/)).toBeTruthy();
		expect(review.submission.canSend).toBe(false);
	});

	it('is an edit that changed the weight alone, which goes with the send', async () => {
		const server = fakeServer();
		server.answer('POST /api/submit', { markdown: '## x', comment_count: 1, round: 1, ended: false });
		review.threads.add(newComment({ body: 'as it was', severity: 'note' }));
		const [thread] = review.threads.all;
		if (!thread) throw new Error('No thread');
		review.answerer.setAttached(true);
		review.threads.writing.openEdit(thread, thread.id);
		const field = review.threads.writing.edit(thread.id, thread.id);
		if (!field) throw new Error('No edit');
		field.severity = 'blocker';

		await review.submission.send();

		const [sent] = server.requestsTo('POST /api/submit');
		expect(sent.body).toMatchObject({ threads: [{ body: 'as it was', severity: 'blocker' }] });
	});

	it('is not an edit left open as it was, which would send the thread again', () => {
		const id = review.threads.add(newComment({ body: 'as it was' }));
		const [thread] = review.threads.all;
		if (!thread) throw new Error('No thread');
		handOverNext(review, handedPush([thread]));
		review.answerer.setAttached(true);
		review.threads.writing.openEdit(thread, thread.id);

		const { queryByTestId } = render(FinishReview, inReview(review));

		expect(queryByTestId('open-fields')).toBeNull();
		expect(review.submission.canSend).toBe(false);
		expect(review.threads.unsent.map((unsent) => unsent.id)).not.toContain(id);
	});
});
