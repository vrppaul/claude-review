import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import { userEvent } from '@testing-library/user-event';
import FileBody from '$lib/components/FileBody.svelte';
import { FindingsAsked } from '$lib/components/findings-asked.svelte';
import { addedLine, contextLine, diffFile, diffResponse, hunk, removedLine, sinceRound } from '../diff';
import { fakeServer } from '../fake-server';
import { newComment } from '../new-comment';
import type { Review } from '$lib/review/review.svelte';
import type { Check } from '$lib/types';
import { failedCheck, failure } from '../checks';
import { finding, takeFindings } from '../findings';
import { inReview, openReview } from '../review';

let review: Review;

/** A change to line 30 of a file: nothing above it is in the diff. */
const file = diffFile({
	path: 'src/app.py',
	hunks: [
		hunk([removedLine(30, 'gone = 1'), addedLine(30, 'there = 2'), contextLine(31, 31, 'kept = 3')], {
			old_start: 30,
			new_start: 30
		})
	]
});

/**
 * The file drawn as lines in one column, who changed them last not shown: what is asked for whether the whole of it
 * is drawn, or a piece.
 */
const AS_LINES = {
	sectionKey: 'src/app.py',
	file,
	language: null,
	view: 'raw',
	blame: null,
	findingsAsked: new FindingsAsked()
} as const;

/** How a story step draws a file: a piece cut out of it, of the take the page reads. */
const AS_A_STEP = { ...AS_LINES, extent: { kind: 'piece', shows: 'a-step' } } as const;

/** A piece of the same file that runs over two changes: lines 32 to 39 lie between them, unchanged. */
const overTwoChanges = diffFile({
	path: 'src/app.py',
	hunks: [...file.hunks, hunk([addedLine(40, 'more = 4')], { header: '', old_start: 40, new_start: 40 })]
});
const A_STEP_OVER_TWO_CHANGES = { ...AS_A_STEP, file: overTwoChanges } as const;

/**
 * What no step tells of a file that was added whole: lines 1 and 6, two runs
 * of it. Lines 2 to 5 between them are added too, and told by a step.
 */
const aroundWhatAStepTells = diffFile({
	path: 'src/new.py',
	status: 'added',
	hunks: [
		hunk([addedLine(1, 'first = 1')], { header: '', old_start: 1, new_start: 1 }),
		hunk([addedLine(6, 'sixth = 6')], { header: '', old_start: 1, new_start: 6 })
	]
});
const WHAT_NO_STEP_TELLS = {
	...AS_LINES,
	file: aroundWhatAStepTells,
	extent: { kind: 'piece', shows: 'what-no-step-tells' }
} as const;

beforeEach(() => {
	review = openReview({ files: [file] });
});

/** How the files' own view draws a file: whole, with what lies around its hunks to be read in. */
function asAFile() {
	return {
		...AS_LINES,
		extent: { kind: 'of-the-diff', numbering: 'the-reviews', revealed: review.diff.revealed }
	} as const;
}

describe('a piece cut out of a file', () => {
	it('says how many lines it leaves out between its changes, and offers nothing to show them', () => {
		const { getAllByTestId, queryByTestId } = render(FileBody, inReview(review, A_STEP_OVER_TWO_CHANGES));

		expect(getAllByTestId('hunk-gap').map((gap) => gap.textContent.trim())).toEqual(['⋯ 8 unchanged lines']);
		expect(queryByTestId('expand-up')).toBeNull();
		expect(queryByTestId('expand-all')).toBeNull();
	});

	it('says the same in two columns', () => {
		const step = { ...A_STEP_OVER_TWO_CHANGES, view: 'split' } as const;
		const { getAllByTestId, queryByTestId } = render(FileBody, inReview(review, step));

		expect(getAllByTestId('hunk-gap').map((gap) => gap.textContent.trim())).toEqual(['⋯ 8 unchanged lines']);
		expect(queryByTestId('expand-up')).toBeNull();
		expect(queryByTestId('expand-all')).toBeNull();
	});

	it('says the lines between two runs no step tells are not shown here, never that they are unchanged: a step may tell them', () => {
		const { getAllByTestId } = render(FileBody, inReview(review, WHAT_NO_STEP_TELLS));

		expect(getAllByTestId('hunk-gap').map((gap) => gap.textContent.trim())).toEqual(['⋯ 4 lines not shown here']);
	});

	it('says nothing of the file above its first line or below its last: that is not the piece', () => {
		const { queryByTestId } = render(FileBody, inReview(review, AS_A_STEP));

		expect(queryByTestId('hunk-gap')).toBeNull();
	});

	it('draws no thread on a line it does not show: that hangs in whichever piece shows the line', () => {
		review.threads.add(newComment({ file: 'src/app.py', startLine: 9, quote: ['z = 3'], body: 'on another line' }));

		const { queryByTestId } = render(FileBody, inReview(review, AS_A_STEP));

		expect(queryByTestId('unplaced-threads')).toBeNull();
	});
});

describe('a file drawn whole', () => {
	it('says how many lines the diff leaves out above its first change, and offers to show them', () => {
		const { getAllByTestId, getByTestId } = render(FileBody, inReview(review, asAFile()));

		const [aboveTheChange] = getAllByTestId('hunk-gap');

		expect(aboveTheChange.textContent).toContain('29 hidden lines');
		expect(getByTestId('expand-up')).toBeTruthy();
	});
});

describe("a piece drawn on the review's own removed lines, whatever base is on screen", () => {
	beforeEach(async () => {
		fakeServer().answer('GET /api/diff', diffResponse({ files: [file], base: sinceRound(1) }));
		await review.diff.setBase('round:1');
	});

	it('takes a comment on a removed line', async () => {
		const user = userEvent.setup();
		const { getByTestId } = render(FileBody, inReview(review, AS_A_STEP));

		await user.click(screen.getByRole('button', { name: 'Comment on removed line 30' }));
		await user.type(getByTestId('comment-input'), 'why did this go');
		await user.click(getByTestId('save-comment'));

		expect(review.threads.all[0].anchor).toMatchObject({ side: 'old', start_line: 30 });
	});

	it('draws the threads on removed lines', () => {
		review.threads.add(newComment({ file: file.path, side: 'old', startLine: 30, body: 'why did this go' }));

		const { getByText } = render(FileBody, inReview(review, AS_A_STEP));

		expect(getByText('why did this go')).toBeTruthy();
	});
});

describe('a file drawn as whoever draws it says', () => {
	it("is drawn in two columns when told to, whatever the reader's own layout", () => {
		const { getByTestId, queryByTestId } = render(FileBody, inReview(review, { ...AS_A_STEP, view: 'split' }));

		expect(review.settings.current.diff_layout).toBe('unified');
		expect(getByTestId('split-view')).toBeTruthy();
		expect(queryByTestId('raw-view')).toBeNull();
	});
});

describe('the keyboard in one column', () => {
	it("stops on the number each line shows: a removed line's is on the old side", () => {
		render(FileBody, inReview(review, AS_A_STEP));

		const stops = screen.getAllByTestId('line-gutter');

		expect(stops.map((stop) => stop.textContent?.trim())).toEqual(['30', '30', '31']);
		expect(stops[0].getAttribute('aria-label')).toBe('Comment on removed line 30');
	});
});

describe('a comment no line drawn here can hang under', () => {
	beforeEach(() => {
		// Line 9 is nowhere in the diff, which starts at line 30
		review.threads.add(newComment({ file: 'src/app.py', startLine: 9, quote: ['z = 3'], body: 'off its line' }));
	});

	it('is drawn at the head of the file, where the lines are drawn', () => {
		const { getByTestId } = render(FileBody, inReview(review, asAFile()));

		expect(getByTestId('unplaced-threads').textContent).toContain('off its line');
	});

	it('is left to the count a rendered preview gives, which draws no lines', () => {
		const { queryByTestId } = render(FileBody, inReview(review, { ...asAFile(), view: 'preview' }));

		expect(queryByTestId('unplaced-threads')).toBeNull();
	});
});

describe('where the checks failed', () => {
	/** Make the review one of the file whose test failed on its new line 30, as the check stands otherwise current. */
	function failedOnLine30(standing: Partial<Check> = {}): void {
		const said = failure({ path: 'src/app.py', line: 30, what: 'test_there', why: 'expected 2' });
		review = openReview({ files: [file], facts: { checks: [failedCheck([said], { name: 'pytest', ...standing })] } });
	}

	/** Words as the reader reads them, however the markup breaks them. */
	function read(element: HTMLElement): string {
		return element.textContent.replace(/\s+/g, ' ').trim();
	}

	it.each(['raw', 'split'] as const)(
		'says under the line of the file as it stands which check failed there, what and why, in %s',
		(view) => {
			failedOnLine30();

			render(FileBody, inReview(review, { ...asAFile(), view }));

			expect(screen.getAllByTestId('line-failure').map(read)).toEqual(['pytest test_there expected 2']);
		}
	);

	it('says a failure is out of date once its check is, though its own file did not change', () => {
		failedOnLine30({ changed_since: ['src/other.py'], out_of_date: true });

		render(FileBody, inReview(review, asAFile()));

		expect(read(screen.getByTestId('line-failure'))).toBe('pytest test_there expected 2 out of date');
	});

	it('says it in a piece of a story that draws the line', () => {
		failedOnLine30();

		render(FileBody, inReview(review, AS_A_STEP));

		expect(screen.getAllByTestId('line-failure').map(read)).toEqual(['pytest test_there expected 2']);
	});
});

describe('what the rules found', () => {
	/** A function defined inside another on new line 30, its rule sending it by itself; and one passing its call on. */
	const NESTED = finding({ path: 'src/app.py', line: 30, column: 0, words: 'there', message: 'a helper inside' });
	const PASSES_ON = finding({
		fingerprint: 'b2c3d4e5f6a7b8c9-0',
		rule: 'builtin/pass-through',
		title: 'Passes its call on',
		path: 'src/app.py',
		line: 30,
		column: 0,
		words: 'there',
		message: 'only calls another',
		sends: false
	});

	/** Make the review one whose rules found these on the take it opens on. */
	function foundOnLine30(found: (typeof NESTED)[]): void {
		review = openReview({ files: [file], findings: takeFindings({ findings: found }) });
	}

	/** Words as the reader reads them, however the markup breaks them. */
	function read(element: HTMLElement): string {
		return element.textContent.replace(/\s+/g, ' ').trim();
	}

	it.each(['raw', 'split'] as const)('tags the line a rule found something on with the rule, in %s', (view) => {
		foundOnLine30([NESTED]);

		render(FileBody, inReview(review, { ...asAFile(), view }));

		expect(
			screen.getAllByRole('button', { name: 'Function inside a function; it goes with your round by itself' })
		).toHaveLength(1);
	});

	it('draws nothing the rules found in another take than the one on screen', () => {
		review = openReview({ files: [file], findings: takeFindings({ take: 2, findings: [NESTED] }) });

		render(FileBody, inReview(review, asAFile()));

		expect(screen.queryByTestId('finding-tag')).toBeNull();
	});
});
