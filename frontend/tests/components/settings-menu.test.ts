import { describe, it, expect, beforeEach } from 'vitest';
import { render, within } from '@testing-library/svelte';
import { userEvent } from '@testing-library/user-event';
import ReviewHeader from '$lib/components/ReviewHeader.svelte';
import type { Review } from '$lib/review/review.svelte';
import { diffResponse } from '../diff';
import type { RuleStanding } from '$lib/types';
import { languageStanding, ruleStanding, sourceStanding } from '../findings';
import { keepingSettings, takingStoryAskings, type FakeServer } from '../fake-server';
import { inReview, openReview, settingsWritingStories } from '../review';
import { settled } from '../settled';

describe('the settings', () => {
	let review: Review;
	let server: FakeServer;

	beforeEach(() => {
		// A server that answers the diff of one repository, takes any setting, and any story asked for or stopped
		server = takingStoryAskings();
		server.answer('GET /api/diff', diffResponse());
		keepingSettings(server);
		server.answer('GET /api/rules', { languages: [] });
		review = openReview();
	});

	it('keep the choices made once out of the header, behind the gear', async () => {
		const user = userEvent.setup();
		const { getByTestId, queryByTestId } = render(ReviewHeader, inReview(review));
		expect(queryByTestId('layout-split')).toBeNull();

		await user.click(getByTestId('settings-toggle'));
		await user.click(getByTestId('layout-split'));

		expect(review.settings.current.diff_layout).toBe('split');
	});

	it('say in the header that whitespace is hidden, and show it again when that is pressed', async () => {
		const user = userEvent.setup();
		await review.settings.change({ ignore_whitespace: true });
		const { getByTestId, queryByTestId } = render(ReviewHeader, inReview(review));
		expect(getByTestId('whitespace-hidden').textContent).toContain('No whitespace');

		await user.click(getByTestId('whitespace-hidden'));

		expect(review.settings.current.ignore_whitespace).toBe(false);
		expect(queryByTestId('whitespace-hidden')).toBeNull();
	});

	it('name the button that says whitespace is hidden by what pressing it does, for whoever cannot see it', async () => {
		await review.settings.change({ ignore_whitespace: true });
		const { getByRole } = render(ReviewHeader, inReview(review));

		expect(getByRole('button', { name: 'Show whitespace changes again' })).toBeTruthy();
	});

	it('write stories without asking once it is chosen behind the gear, here and for every later review', async () => {
		const user = userEvent.setup();
		const { getByTestId } = render(ReviewHeader, inReview(review));

		await user.click(getByTestId('settings-toggle'));
		await user.click(getByTestId('write-without-asking'));

		expect(review.settings.current.story_writing).toBe('without_asking');
		expect(server.bodiesSentTo('PUT /api/settings')).toEqual([{ story_writing: 'without_asking' }]);
	});

	it('choose nothing at a press on writing as the review opens while every story is asked first: it is locked', async () => {
		const user = userEvent.setup();
		const { getByTestId } = render(ReviewHeader, inReview(review));

		await user.click(getByTestId('settings-toggle'));
		await user.click(getByTestId('write-as-the-review-opens'));

		expect(server.bodiesSentTo('PUT /api/settings')).toEqual([]);
	});

	it('hide whitespace changes behind the gear, taking the diff again without them', async () => {
		const user = userEvent.setup();
		const { getByTestId } = render(ReviewHeader, inReview(review));

		await user.click(getByTestId('settings-toggle'));
		await user.click(getByTestId('ignore-whitespace'));
		await settled();

		expect(server.requestsTo('GET /api/diff').map((request) => request.query.ignore_whitespace)).toEqual(['true']);
	});

	it('tick on a new reply once it is chosen behind the gear', async () => {
		const user = userEvent.setup();
		const { getByTestId } = render(ReviewHeader, inReview(review));

		await user.click(getByTestId('settings-toggle'));
		await user.click(getByTestId('reply-sound'));

		expect(review.settings.current.sound_on_replies).toBe(true);
	});

	it("write each review's story as it opens once it is chosen behind the gear, stories being written unasked", async () => {
		const user = userEvent.setup();
		review = openReview({ settings: await settingsWritingStories(server, 'without_asking') });
		const { getByTestId } = render(ReviewHeader, inReview(review));

		await user.click(getByTestId('settings-toggle'));
		await user.click(getByTestId('write-as-the-review-opens'));

		expect(server.bodiesSentTo('PUT /api/settings')).toEqual([{ story_writing: 'as_the_review_opens' }]);
	});

	it('ask before every story again once writing unasked is unticked, writing as the review opens going with it', async () => {
		const user = userEvent.setup();
		review = openReview({ settings: await settingsWritingStories(server, 'as_the_review_opens') });
		const { getByTestId } = render(ReviewHeader, inReview(review));

		await user.click(getByTestId('settings-toggle'));
		await user.click(getByTestId('write-without-asking'));

		expect(server.bodiesSentTo('PUT /api/settings')).toEqual([{ story_writing: 'ask_first' }]);
		expect((getByTestId('write-as-the-review-opens') as HTMLInputElement).checked).toBe(false);
	});

	it('say beside the choice of stories what each one costs', async () => {
		const user = userEvent.setup();
		const { getByTestId, getByText } = render(ReviewHeader, inReview(review));

		await user.click(getByTestId('settings-toggle'));

		expect(getByText("Each story spends the agent's tokens")).toBeTruthy();
	});

	it('offer stories in a review no story can be told of too: the choice is for every review', async () => {
		const user = userEvent.setup();
		review = openReview({ facts: { takes_a_story: false } });
		const { getByTestId } = render(ReviewHeader, inReview(review));

		await user.click(getByTestId('settings-toggle'));

		expect(getByTestId('write-without-asking')).toBeTruthy();
	});
});

const SCRIPT_NESTED = ruleStanding({ id: 'builtin/script/nested-function', choice: 'show' });
const NESTED = ruleStanding();
const PASSES_ON = ruleStanding({ id: 'builtin/python/pass-through', title: 'Passes its call on', choice: 'show' });
const SHORT_NAME = ruleStanding({ id: 'ruff/python/short-name', title: 'Short name' });
// Scripts' rules enough, with the others, for a filter to head the list
const MORE_SCRIPT_RULES = ['first', 'second', 'third', 'fourth'].map((name) =>
	ruleStanding({ id: `builtin/script/${name}`, title: `The ${name} rule`, catches: 'What the test says it finds' })
);
// A linter's rules besides the review's own, by the name the review gives it
const RUFF = { id: 'ruff', name: 'Ruff' };
const SCRIPT = { id: 'script', name: 'JavaScript and TypeScript' };

/** The rules as the review sends them, by language: one source for scripts, two for Python. */
function rulesWith(nested: RuleStanding, scriptRules: RuleStanding[] = [SCRIPT_NESTED]) {
	return {
		languages: [
			languageStanding([sourceStanding(scriptRules)], SCRIPT),
			languageStanding([sourceStanding([nested, PASSES_ON]), sourceStanding([SHORT_NAME], RUFF)])
		]
	};
}

describe('the rules on added lines', () => {
	let server: FakeServer;

	beforeEach(() => {
		server = takingStoryAskings();
		server.answer('GET /api/diff', diffResponse());
		keepingSettings(server);
		server.answer('GET /api/rules', rulesWith(NESTED));
	});

	/** Open Settings in the header of a review of a change, and let the rules be read. */
	async function settingsOpened() {
		const user = userEvent.setup();
		const drawn = render(ReviewHeader, inReview(openReview()));
		await user.click(drawn.getByTestId('settings-toggle'));
		await settled();
		return { user, ...drawn };
	}

	it('say in Settings how many send by themselves, and list each on their page under its language', async () => {
		const { user, getByTestId, getAllByTestId } = await settingsOpened();
		expect(getByTestId('rules-setting').textContent).toContain('2 of 4 send by themselves');

		await user.click(getByTestId('set-up-rules'));

		expect(getAllByTestId('rules-language').map((language) => language.textContent.trim())).toEqual([
			'JavaScript and TypeScript',
			'Python'
		]);
		expect(getAllByTestId('rule-setting').map((rule) => rule.textContent.replace(/\s+/g, ' ').trim())).toEqual([
			'Function inside a function SendShowOff',
			'Function inside a function SendShowOff',
			'Passes its call on SendShowOff',
			'Short name SendShowOff'
		]);
		expect(
			within(getByTestId('rules-page'))
				.getAllByRole('button', { pressed: true })
				.map((choice) => choice.textContent.trim())
		).toEqual(['Show', 'Send', 'Show', 'Send']);
	});

	it('answer a filter by the name of a language or a source, and name a source while filtered as when not', async () => {
		server.answer('GET /api/rules', rulesWith(NESTED, [SCRIPT_NESTED, ...MORE_SCRIPT_RULES]));
		const { user, getByTestId, getAllByTestId } = await settingsOpened();
		await user.click(getByTestId('set-up-rules'));

		await user.type(getByTestId('rules-filter'), 'typescript');
		const languagesFound = getAllByTestId('rules-language').map((language) => language.textContent.trim());
		await user.clear(getByTestId('rules-filter'));
		await user.type(getByTestId('rules-filter'), 'built in');

		expect([
			languagesFound,
			getAllByTestId('rule-setting').length,
			getAllByTestId('rules-source').map((source) => source.textContent.trim())
		]).toEqual([['JavaScript and TypeScript'], 7, ['Built in']]);
	});

	it('name the sources of a language only where it has more than one', async () => {
		const { user, getByTestId, getAllByTestId } = await settingsOpened();

		await user.click(getByTestId('set-up-rules'));

		expect(getAllByTestId('rules-source').map((source) => source.textContent.trim())).toEqual(['Built in', 'Ruff']);
	});

	it('keep what the reader chose a rule’s findings do, and say it as the review then does', async () => {
		server.answerWith('PUT /api/rules', () => rulesWith({ ...NESTED, choice: 'off' }));
		const { user, getByTestId, getAllByTestId } = await settingsOpened();
		await user.click(getByTestId('set-up-rules'));
		const nestedInPython = within(getAllByTestId('rule-setting')[1]);

		await user.click(nestedInPython.getByTestId('rule-off'));
		await settled();

		expect(server.requestsTo('PUT /api/rules').map((request) => request.body)).toEqual([
			{ rule: NESTED.id, choice: 'off' }
		]);
		expect(nestedInPython.getByTestId('rule-off').getAttribute('aria-pressed')).toBe('true');
	});

	it('go back from their page to the settings', async () => {
		const { user, getByTestId, queryByTestId } = await settingsOpened();
		await user.click(getByTestId('set-up-rules'));

		await user.click(getByTestId('settings-menu-back'));

		expect(queryByTestId('rules-page')).toBeNull();
		expect(getByTestId('rules-section')).toBeTruthy();
	});

	it('give the keyboard to the way back on their page, and to the button that led there on the way back', async () => {
		const { user, getByTestId } = await settingsOpened();
		await user.click(getByTestId('set-up-rules'));
		await settled();
		expect(document.activeElement).toBe(getByTestId('settings-menu-back'));

		await user.click(getByTestId('settings-menu-back'));
		await settled();

		expect(document.activeElement).toBe(getByTestId('set-up-rules'));
	});

	it('open on the settings again after Settings was closed on their page', async () => {
		const { user, getByTestId, queryByTestId } = await settingsOpened();
		await user.click(getByTestId('set-up-rules'));

		await user.keyboard('{Escape}');
		await user.click(getByTestId('settings-toggle'));
		await settled();

		expect([queryByTestId('rules-page'), queryByTestId('rules-section') !== null]).toEqual([null, true]);
	});

	it('say under a rule that its choice could not be kept, the list and its choices staying', async () => {
		server.refuse('PUT /api/rules', 500, 'the rules file could not be written');
		const { user, getByTestId, getAllByTestId } = await settingsOpened();
		await user.click(getByTestId('set-up-rules'));

		await user.click(getAllByTestId('rule-off')[0]);
		await settled();

		expect(getAllByTestId('rule-setting')).toHaveLength(4);
		expect(getByTestId('rule-choice-failed').textContent).toContain('the rules file could not be written');
	});
});
