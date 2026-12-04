import { describe, it, expect, beforeEach, vi } from 'vitest';
import { work } from '../agent-work';
import { fireEvent, render } from '@testing-library/svelte';
import { flushSync, tick } from 'svelte';
import { userEvent } from '@testing-library/user-event';
import AgentPanel from '$lib/components/AgentPanel.svelte';
import { AGENT_STOPPED_LISTENING, inTheQueue, TAKE_BACK } from '$lib/components/agent-waits';
import { chordName, FIELD_CHORD } from '$lib/components/keymap';
import type { HeldThread, Thread, ReviewResponse, RoundInPanel } from '$lib/types';
import { addedLine, diffFile, diffResponse, hunk, REVIEW_BASE, sinceRound } from '../diff';
import { fakeServer, listeningToThePanel, SERVER_ERROR, UNPROCESSABLE } from '../fake-server';
import { newComment } from '../new-comment';
import { lineAnchor } from '$lib/anchors/line';
import type { Review } from '$lib/review/review.svelte';
import { inReview, openReview } from '../review';
import { settled } from '../settled';
import { SEND_LIMITS, KEPT_AS, keepingImages, oversizedScreenshot, paste, screenshot } from '../pasted-images';
import { agentWords, chatPush, handOverNext, heldPush, namedFile, readersMessage, roundSent } from '../pushes';

const TITLE = 'claude-review: uncommitted changes';
// The longest text a test's server takes, short enough to type past
const SHORTEST = 5;
// jsdom lays nothing out, so the panel is given a height to scroll in: this
// much on screen out of this much said. No browser test holds the panel
// following a new turn over a real layout.
const VISIBLE_HEIGHT = 100;
const FULL_HEIGHT = 500;
// How long ago a message said in another browser was taken back, in milliseconds
const TAKEN_BACK_AGO = 40_000;

const file = diffFile({ path: 'src/routes.py', hunks: [hunk([addedLine(2, 'y = 3')])] });

/** Write a message in the panel and send it, the way the composer does. */
function say(review: Review, text: string, threads: Thread[] = []): Promise<boolean> {
	review.conversation.composer.setText(text);
	return review.conversation.send(threads);
}

function givenTall(element: HTMLElement) {
	Object.defineProperty(element, 'clientHeight', { value: VISIBLE_HEIGHT, configurable: true });
	Object.defineProperty(element, 'scrollHeight', { value: FULL_HEIGHT, configurable: true });
}

function painted(): Promise<void> {
	return new Promise((resolve) => requestAnimationFrame(() => resolve()));
}

/** Have the review say an agent took the reader's last message from its inbox, as it does before any work on it. */
function takenByTheAgent(review: Review): void {
	const [sent] = review.conversation.turns.slice(-1);
	handOverNext(review, heldPush(readersMessage(sent.id, sent.body, Date.now())));
}

/** A review an agent is answering, opened afresh as a page — or a reload — opens it. */
function answeredReview(facts: Partial<ReviewResponse> = {}): Review {
	return openReview({ files: [file], facts: { title: TITLE, answerer_attached: true, ...facts } });
}

describe('the agent panel', () => {
	let review: Review;

	beforeEach(() => {
		review = answeredReview();
	});

	it('holds a message back while the review cannot be reached', () => {
		review.conversation.composer.setText('Run the tests');
		const { getByTestId } = render(AgentPanel, inReview(review));

		review.link.lost();
		flushSync();

		expect((getByTestId('send-message') as HTMLButtonElement).disabled).toBe(true);
	});

	it('takes the cursor when the reader asks to talk to the agent', () => {
		const { getByTestId } = render(AgentPanel, inReview(review));

		review.layout.agentPanel.askForInput();
		flushSync();

		expect(document.activeElement).toBe(getByTestId('panel-input'));
	});

	it('says what it is for before anything has been said', () => {
		const { getByTestId } = render(AgentPanel, inReview(review));

		expect(getByTestId('panel-empty')).toBeTruthy();
		expect(getByTestId('panel-input')).toBeTruthy();
	});

	it('offers nothing to type into when nobody is listening', () => {
		// Nobody attached after all
		review.answerer.setAttached(false);

		const { getByTestId, queryByTestId } = render(AgentPanel, inReview(review));

		expect(getByTestId('panel-unattached')).toBeTruthy();
		expect(getByTestId('panel-read-only')).toBeTruthy();
		expect(queryByTestId('panel-input')).toBeNull();
	});

	it('keeps the commands for attaching by hand folded away until they are asked for', async () => {
		const user = userEvent.setup();
		// Nobody attached after all
		review.answerer.setAttached(false);

		const { getByTestId, queryByTestId } = render(AgentPanel, inReview(review));

		// An agent that opened the review is about to attach; the reader
		// should not be met with setup instructions meant for somebody else
		expect(queryByTestId('attach-commands')).toBeNull();

		await user.click(getByTestId('panel-attach-by-hand'));

		expect(getByTestId('attach-commands')).toBeTruthy();
	});

	it('folds the commands for attaching by hand away again once an agent has come and gone', async () => {
		const user = userEvent.setup();
		review.answerer.setAttached(false);
		const { getByTestId, queryByTestId } = render(AgentPanel, inReview(review));
		await user.click(getByTestId('panel-attach-by-hand'));

		review.answerer.setAttached(true);
		flushSync();
		review.answerer.setAttached(false);
		flushSync();

		expect(queryByTestId('attach-commands')).toBeNull();
	});

	it('takes no longer a message than the server takes', async () => {
		review = answeredReview({ limits: { ...SEND_LIMITS, max_text_length: SHORTEST } });
		const { getByTestId } = render(AgentPanel, inReview(review));

		await userEvent.type(getByTestId('panel-input'), 'Longer than that');

		expect((getByTestId('panel-input') as HTMLTextAreaElement).value).toBe('Longe');
	});

	it('sends what was typed and empties the field', async () => {
		const user = userEvent.setup({ delay: null });
		const server = listeningToThePanel();

		const { getByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Run the tests');
		await user.click(getByTestId('send-message'));

		expect(server.bodiesSentTo('POST /api/message')).toMatchObject([{ body: 'Run the tests' }]);
		expect((getByTestId('panel-input') as HTMLTextAreaElement).value).toBe('');
	});

	it('points at a thread by picking it, not by retyping which line it was', async () => {
		const user = userEvent.setup({ delay: null });
		review.threads.add(newComment({ file: 'src/routes.py', startLine: 2, body: 'Why catch here?' }));

		const { getByTestId, getAllByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Look at @');
		await user.click(getAllByTestId('thread-option')[0]);

		expect((getByTestId('panel-input') as HTMLTextAreaElement).value).toBe('Look at @src/routes.py:2-2 ');
		expect(getByTestId('pointed-thread').textContent).toContain('routes.py');
	});

	it('takes a thread out of the message by the cross on its chip', async () => {
		const user = userEvent.setup({ delay: null });
		review.threads.add(newComment({ file: 'src/routes.py', startLine: 2, body: 'Why catch here?' }));
		const { getByTestId, getAllByTestId, queryByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Look at @');
		await user.click(getAllByTestId('thread-option')[0]);

		await user.click(getByTestId('pointed-thread-remove'));

		expect((getByTestId('panel-input') as HTMLTextAreaElement).value).not.toContain('@src/routes.py:2-2');
		expect(queryByTestId('pointed-thread')).toBeNull();
	});

	it('points at a file nobody has commented on', async () => {
		const user = userEvent.setup({ delay: null });

		const { getByTestId, getAllByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'What is in @');
		await user.click(getAllByTestId('file-option')[0]);

		expect((getByTestId('panel-input') as HTMLTextAreaElement).value).toBe('What is in @src/routes.py ');
	});

	it('offers what it can point at as a list the field steers from the keyboard', async () => {
		const user = userEvent.setup({ delay: null });
		review.threads.add(newComment({ file: 'src/routes.py', startLine: 2, body: 'Why catch here?' }));

		const { getByTestId, getByRole, getAllByRole } = render(AgentPanel, inReview(review));
		const field = getByTestId('panel-input');
		await user.type(field, 'Look at @');
		const list = getByRole('listbox');
		const [first, second] = getAllByRole('option');
		expect(field.getAttribute('aria-controls')).toBe(list.id);
		expect(field.getAttribute('aria-activedescendant')).toBe(first.id);

		await user.keyboard('{ArrowDown}');
		expect(second.getAttribute('aria-selected')).toBe('true');
		expect(field.getAttribute('aria-activedescendant')).toBe(second.id);
		await user.keyboard('{Enter}');

		expect((field as HTMLTextAreaElement).value).toBe('Look at @src/routes.py ');
		expect(document.activeElement).toBe(field);
	});

	it('puts the list away by the cross at its head, the keyboard left in the field', async () => {
		const user = userEvent.setup({ delay: null });
		const { getByTestId, queryByRole } = render(AgentPanel, inReview(review));
		const field = getByTestId('panel-input');
		await user.type(field, 'Look at @');

		await user.click(getByTestId('thread-picker-close'));

		expect(queryByRole('listbox')).toBeNull();
		expect(document.activeElement).toBe(field);
	});

	it('puts the list away by Escape from its cross, the keyboard back in the field', async () => {
		const user = userEvent.setup({ delay: null });
		const { getByTestId, queryByRole } = render(AgentPanel, inReview(review));
		const field = getByTestId('panel-input');
		await user.type(field, 'Look at @');
		getByTestId('thread-picker-close').focus();

		await user.keyboard('{Escape}');

		expect(queryByRole('listbox')).toBeNull();
		expect(document.activeElement).toBe(field);
	});

	it('keeps the keyboard in the field at a press on the list’s own words', async () => {
		const user = userEvent.setup({ delay: null });
		const { getByTestId, getByRole } = render(AgentPanel, inReview(review));
		const field = getByTestId('panel-input');
		await user.type(field, 'Look at @');

		await user.click(getByTestId('thread-picker-files-heading'));

		expect(getByRole('listbox')).toBeTruthy();
		expect(document.activeElement).toBe(field);
	});

	it('keeps the list while the reader presses in the field', async () => {
		const user = userEvent.setup({ delay: null });
		const { getByTestId, getByRole } = render(AgentPanel, inReview(review));
		const field = getByTestId('panel-input');
		await user.type(field, 'Look at @');

		await user.click(field);

		expect(getByRole('listbox')).toBeTruthy();
	});

	it('puts the list away at a press outside it', async () => {
		const user = userEvent.setup({ delay: null });
		const { getByTestId, queryByRole } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Look at @');

		await user.click(getByTestId('panel-empty'));

		expect(queryByRole('listbox')).toBeNull();
	});

	it('keeps the option the arrow keys move to in view in the list', async () => {
		const user = userEvent.setup({ delay: null });
		review.threads.add(newComment({ file: 'src/routes.py', startLine: 2, body: 'Why catch here?' }));

		const { getByTestId, getAllByRole } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Look at @');
		const [first, second] = getAllByRole('option');
		const firstShown = vi.fn();
		const secondShown = vi.fn();
		first.scrollIntoView = firstShown;
		second.scrollIntoView = secondShown;

		await user.keyboard('{ArrowDown}');

		expect(secondShown).toHaveBeenCalledWith({ block: 'nearest' });
		expect(firstShown).not.toHaveBeenCalled();
	});

	it('leaves Enter and Escape to an input method composing a word in the field', async () => {
		const user = userEvent.setup({ delay: null });
		review.threads.add(newComment({ file: 'src/routes.py', startLine: 2, body: 'Why catch here?' }));
		const { getByTestId, getByRole } = render(AgentPanel, inReview(review));
		const field = getByTestId('panel-input');
		await user.type(field, 'Look at @');

		await fireEvent.keyDown(field, { key: 'Enter', isComposing: true });
		await fireEvent.keyDown(field, { key: 'Escape', isComposing: true });

		expect((field as HTMLTextAreaElement).value).toBe('Look at @');
		expect(getByRole('listbox')).toBeTruthy();
	});

	it('sends the message on the chord the help lists, and says so beside it', async () => {
		const user = userEvent.setup({ delay: null });
		const server = listeningToThePanel();
		const { getByTestId, getByText } = render(AgentPanel, inReview(review));

		await user.type(getByTestId('panel-input'), 'Run the tests');
		await user.keyboard('{Control>}{Enter}{/Control}');

		expect(server.bodiesSentTo('POST /api/message')).toMatchObject([{ body: 'Run the tests' }]);
		expect(getByText((said) => said.includes(chordName(FIELD_CHORD)))).toBeTruthy();
	});

	it('sends the thread the message points at', async () => {
		const user = userEvent.setup({ delay: null });
		const server = listeningToThePanel();
		review.threads.add(newComment({ file: 'src/routes.py', startLine: 2, body: 'Why catch here?' }));

		const { getByTestId, getAllByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Look at @');
		await user.click(getAllByTestId('thread-option')[0]);
		await user.type(getByTestId('panel-input'), 'again');
		await user.click(getByTestId('send-message'));

		expect(server.bodiesSentTo('POST /api/message')).toMatchObject([{ threads: [{ body: 'Why catch here?' }] }]);
	});

	it('asks first before it takes back a message the agent is still working on', async () => {
		const user = userEvent.setup({ delay: null });
		const server = listeningToThePanel();
		const { getByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Never mind');
		await user.click(getByTestId('send-message'));

		await user.click(getByTestId('panel-working-take-back'));

		expect(getByTestId('panel-working-take-back-dialog-question').textContent).toBe('Take it back?');
		expect(server.bodiesSentTo('POST /api/cancel')).toEqual([]);
	});

	it('keeps waiting on the message when the reader says so', async () => {
		const user = userEvent.setup({ delay: null });
		const server = listeningToThePanel();
		const { getByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Never mind');
		await user.click(getByTestId('send-message'));
		await user.click(getByTestId('panel-working-take-back'));

		await user.click(getByTestId('confirm-keep'));

		expect(server.bodiesSentTo('POST /api/cancel')).toEqual([]);
		expect(getByTestId('panel-working')).toBeTruthy();
	});

	it('takes the message back once the reader says so, and says under it that it was, and when', async () => {
		const user = userEvent.setup({ delay: null });
		const server = listeningToThePanel();
		const { getByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Never mind');
		await user.click(getByTestId('send-message'));
		await user.click(getByTestId('panel-working-take-back'));

		await user.click(getByTestId('confirm-go-ahead'));

		expect(server.bodiesSentTo('POST /api/cancel')).toEqual([{ message_id: review.conversation.turns[0].id }]);
		expect(getByTestId('panel-taken-back').textContent).toContain('Taken back 0s ago. The agent was asked to drop it.');
	});

	it('leaves the keyboard on the conversation once the message is taken back and the turn at work goes', async () => {
		const user = userEvent.setup({ delay: null });
		listeningToThePanel();
		const { getByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Never mind');
		await user.click(getByTestId('send-message'));
		await user.click(getByTestId('panel-working-take-back'));

		await user.keyboard('{Tab}{Enter}');
		await tick();

		expect(document.activeElement).toBe(getByTestId('panel-turns'));
	});

	it('says under the turn why it could not take the message back, and keeps the cross to try again', async () => {
		const user = userEvent.setup({ delay: null });
		const server = listeningToThePanel();
		server.fail('POST /api/cancel', SERVER_ERROR);
		const { getByTestId, findByTestId, queryByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Never mind');
		await user.click(getByTestId('send-message'));
		await user.click(getByTestId('panel-working-take-back'));

		await user.click(getByTestId('confirm-go-ahead'));

		expect((await findByTestId('panel-working-take-back-error')).textContent).toContain('Could not take it back');
		expect(getByTestId('panel-working-take-back')).toBeTruthy();
		expect(queryByTestId('panel-taken-back')).toBeNull();
	});

	it('keeps the line breaks of what the reader wrote', async () => {
		const user = userEvent.setup({ delay: null });
		listeningToThePanel();
		const { getByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'First line{Shift>}{Enter}{/Shift}second line');
		await user.click(getByTestId('send-message'));

		expect(getByTestId('panel-said').querySelectorAll('br')).toHaveLength(1);
	});

	it('says, once the agent stops listening, that it left the message unanswered, and still offers to take it back', async () => {
		const user = userEvent.setup({ delay: null });
		listeningToThePanel();
		const { getByTestId, getByRole } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Run the tests');
		await user.click(getByTestId('send-message'));

		review.answerer.setAttached(false);
		flushSync();

		const row = getByTestId('panel-working').textContent;
		expect(row).toContain(AGENT_STOPPED_LISTENING);
		expect(row).not.toContain('working');
		expect(getByRole('button', { name: TAKE_BACK })).toBe(getByTestId('panel-working-take-back'));
	});

	it('brings a new turn into view', async () => {
		listeningToThePanel();
		const { getByTestId } = render(AgentPanel, inReview(review));
		const stream = getByTestId('panel-turns');
		givenTall(stream);

		await say(review, 'Run the tests');
		review.conversation.receive(
			agentWords('One failed; fixed and green.', { message_id: review.conversation.turns[0].id })
		);
		await painted();

		expect(stream.scrollTop).toBe(FULL_HEIGHT);
	});

	it('leaves the reader where they are reading', async () => {
		listeningToThePanel();
		await say(review, 'Run the tests');

		const { getByTestId } = render(AgentPanel, inReview(review));
		const stream = getByTestId('panel-turns');
		givenTall(stream);
		// Scrolled up into what was said earlier
		stream.scrollTop = 0;
		stream.dispatchEvent(new Event('scroll'));

		review.conversation.receive(
			agentWords('One failed; fixed and green.', { message_id: review.conversation.turns[0].id })
		);
		await painted();

		expect(stream.scrollTop).toBe(0);
	});

	it('says what is being done, not only that something is', async () => {
		const user = userEvent.setup({ delay: null });
		listeningToThePanel();

		const { getByTestId, getAllByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Fix the scroll');
		await user.click(getByTestId('send-message'));
		takenByTheAgent(review);

		review.answerer.showWork(
			work({ text: 'rewriting the answer handler', files: [namedFile('src/lib/components/AgentPanel.svelte')] })
		);
		await tick();

		expect(getByTestId('panel-progress').textContent).toContain('rewriting the answer handler');
		expect(getAllByTestId('progress-file')[0].textContent).toContain('AgentPanel.svelte');
	});

	it('draws what the work branched into, and what is finished', async () => {
		const user = userEvent.setup({ delay: null });
		listeningToThePanel();

		const { getByTestId, getAllByTestId } = render(AgentPanel, inReview(review));
		await user.type(getByTestId('panel-input'), 'Find every caller');
		await user.click(getByTestId('send-message'));
		takenByTheAgent(review);

		review.answerer.showWork(
			work({
				text: 'looking for other callers',
				steps: [
					{ text: 'ran the panel tests', done: true },
					{ text: 'three subagents out, one back', done: false }
				]
			})
		);
		await tick();

		const steps = getAllByTestId('progress-steps')[0];
		expect(steps.textContent).toContain('ran the panel tests');
		expect(steps.textContent).toContain('three subagents out, one back');
	});

	it('draws a step or a file the agent names twice, twice', async () => {
		const { getAllByTestId } = render(AgentPanel, inReview(review));

		review.answerer.showWork(
			work({
				steps: [
					{ text: 'ran the tests', done: true },
					{ text: 'ran the tests', done: false }
				],
				files: [namedFile('src/routes.py'), namedFile('src/routes.py')]
			})
		);
		await tick();

		expect(getAllByTestId('progress-steps')[0].querySelectorAll('li')).toHaveLength(2);
		expect(getAllByTestId('progress-file')).toHaveLength(2);
	});

	it('draws a file the agent names twice in what it says, twice', async () => {
		const { getAllByTestId } = render(AgentPanel, inReview(review));

		review.conversation.receive(
			agentWords('Both halves are here.', { files: [namedFile('src/routes.py'), namedFile('src/routes.py')] })
		);
		await tick();

		expect(getAllByTestId('answer-file')).toHaveLength(2);
	});

	it("draws a thread the agent mentions by its token as the chip a reader's mention is, and goes to it", async () => {
		const user = userEvent.setup({ delay: null });
		review.threads.add(newComment({ file: 'src/routes.py', startLine: 2, body: 'Why catch here?' }));
		const reveal = vi.spyOn(review.navigator, 'reveal');
		const { getByTestId } = render(AgentPanel, inReview(review));

		review.conversation.receive(
			agentWords('The catch in @src/routes.py:2-2 is for the retry; @src/routes.py:2-20 is not a thread.')
		);
		await tick();

		const chip = getByTestId('answer-thread');
		expect(chip.textContent?.trim()).toBe('routes.py Line 2');
		await user.click(chip);
		expect(reveal).toHaveBeenCalledWith(review.threads.all[0]);
	});

	it('takes the line away when the server says the work is over', async () => {
		const { queryByTestId } = render(AgentPanel, inReview(review));
		review.answerer.showWork(work({ text: 'rewriting it' }));
		await tick();

		review.answerer.showWork(null);
		await tick();

		expect(queryByTestId('panel-progress')).toBeNull();
	});

	it('shows work nobody is waiting on, in a row of its own, with nothing to take back', async () => {
		const { getByTestId, queryByTestId } = render(AgentPanel, inReview(review));

		review.answerer.showWork(work({ text: 'taking the diff again' }));
		await tick();

		expect(getByTestId('panel-work')).toBeTruthy();
		expect(getByTestId('panel-progress').textContent).toContain('taking the diff again');
		expect(queryByTestId('panel-work-take-back')).toBeNull();
	});

	it('says when the agent last said something, not that it answered what nobody asked', async () => {
		const { getByTestId } = render(AgentPanel, inReview(review));

		review.conversation.receive(agentWords('Tests are green again.'));
		await tick();

		expect(getByTestId('agent-last-answer').textContent?.trim()).toMatch(/^said /);
	});

	it('lets the agent speak first, with a file worth opening at it', async () => {
		const { getByTestId } = render(AgentPanel, inReview(review));

		review.conversation.receive(
			agentWords('Tests are green again.', { files: [namedFile('src/claude_review/cli.py')] })
		);
		await tick();

		expect(getByTestId('panel-answer').textContent).toContain('Tests are green again.');
		expect(getByTestId('answer-file').textContent).toContain('cli.py');
	});

	it('tells the review it can weigh apart from the context only the agent knows', () => {
		review.answerer.report({ model: 'opus-5', context: '53% of 1M', at: Date.now() });

		const { getByTestId } = render(AgentPanel, inReview(review));

		// The unit said on the pill itself, not only in a title a pointer has to find
		expect(getByTestId('review-weight').textContent).toMatch(/review ~\d+ tokens/);
		expect(getByTestId('agent-context').textContent).toContain('53% of 1M');
		expect(getByTestId('agent-context').textContent).toContain('as reported');
		expect(getByTestId('agent-model').textContent).toContain('opus-5');
	});

	it('shows no context at all rather than a number nobody reported', () => {
		const { queryByTestId, getByTestId } = render(AgentPanel, inReview(review));

		expect(getByTestId('review-weight')).toBeTruthy();
		expect(queryByTestId('agent-context')).toBeNull();
	});

	it('sends a pasted screenshot, by the id the server kept it under', async () => {
		const user = userEvent.setup({ delay: null });
		const server = keepingImages(listeningToThePanel());

		const { getByTestId, findByTestId, queryByTestId } = render(AgentPanel, inReview(review));
		await paste(getByTestId('panel-input'), screenshot());
		expect((await findByTestId('attached-image')).getAttribute('src')).toBe(`/api/images/${KEPT_AS}`);
		// An image alone is a message: a screenshot can be the whole question
		await user.click(getByTestId('send-message'));

		expect(server.requestsTo('POST /api/images')).toHaveLength(1);
		expect(server.bodiesSentTo('POST /api/message')).toMatchObject([{ images: [KEPT_AS] }]);
		expect(queryByTestId('attached-images')).toBeNull();
		expect(getByTestId('said-image').getAttribute('href')).toBe(`/api/images/${KEPT_AS}`);
	});

	it('takes an image off the message, and off the server', async () => {
		const user = userEvent.setup({ delay: null });
		const server = keepingImages(listeningToThePanel());

		const { getByTestId, findByTestId, queryByTestId } = render(AgentPanel, inReview(review));
		await paste(getByTestId('panel-input'), screenshot());
		await user.click(await findByTestId('detach-image'));

		expect(queryByTestId('attached-images')).toBeNull();
		expect((getByTestId('send-message') as HTMLButtonElement).disabled).toBe(true);
		expect(server.requests.at(-1)).toMatchObject({
			method: 'DELETE',
			path: `/api/images/${KEPT_AS}`
		});
	});

	it('keeps an image pasted while the last message was still on its way', async () => {
		const user = userEvent.setup({ delay: null });
		const server = fakeServer();
		// Each image kept under its number: the first pasted is 1.png
		server.answerWith('POST /api/images', () => ({
			image_id: `${server.requestsTo('POST /api/images').length}.png`
		}));
		// The message is held until the second image has landed
		const messages = server.hold('POST /api/message');

		const { getByTestId, findByTestId, getAllByTestId } = render(AgentPanel, inReview(review));
		await paste(getByTestId('panel-input'), screenshot());
		await findByTestId('attached-image');
		await user.click(getByTestId('send-message'));
		await paste(getByTestId('panel-input'), screenshot());
		await vi.waitFor(() => expect(getAllByTestId('attached-image')).toHaveLength(2));
		messages.answer(0, null);

		await vi.waitFor(() => expect(getAllByTestId('attached-image')).toHaveLength(1));
		expect(getByTestId('attached-image').getAttribute('src')).toBe('/api/images/2.png');
	});

	it('says an image is gone rather than drawing a broken one', async () => {
		const user = userEvent.setup({ delay: null });
		keepingImages(listeningToThePanel());

		const { getByTestId, findByTestId } = render(AgentPanel, inReview(review));
		await paste(getByTestId('panel-input'), screenshot());
		await findByTestId('attached-image');
		await user.click(getByTestId('send-message'));
		// What a restarted review does to an image the old one kept
		await fireEvent.error(getByTestId('said-image-picture'));

		expect(getByTestId('lost-image').textContent).toContain('can no longer be shown');
	});

	it('says why an image was refused', async () => {
		fakeServer().refuse('POST /api/images', UNPROCESSABLE, 'The image is over 10 MB');

		const { getByTestId, findByTestId } = render(AgentPanel, inReview(review));
		await paste(getByTestId('panel-input'), screenshot());

		expect((await findByTestId('panel-error')).textContent).toContain('over 10 MB');
	});

	it('keeps a half-written message and its images through a reload', async () => {
		keepingImages(listeningToThePanel());
		const { getByTestId, findByTestId, unmount } = render(AgentPanel, inReview(review));
		await paste(getByTestId('panel-input'), screenshot());
		await findByTestId('attached-image');
		review.conversation.composer.setText('Look at this');
		unmount();

		const reloaded = render(AgentPanel, inReview(answeredReview()));

		expect((reloaded.getByTestId('panel-input') as HTMLTextAreaElement).value).toBe('Look at this');
		expect(reloaded.getByTestId('attached-image').getAttribute('src')).toBe(`/api/images/${KEPT_AS}`);
	});

	it('takes an image the server lost off the message, and says so', async () => {
		keepingImages(listeningToThePanel());

		const { getByTestId, findByTestId, queryByTestId } = render(AgentPanel, inReview(review));
		await paste(getByTestId('panel-input'), screenshot());
		await fireEvent.error(await findByTestId('attached-image'));

		expect(queryByTestId('attached-image')).toBeNull();
		expect(getByTestId('panel-error').textContent).toContain('could not be shown');
	});

	it('refuses an image over the limit without uploading it', async () => {
		const server = keepingImages(listeningToThePanel());

		const { getByTestId, findByTestId } = render(AgentPanel, inReview(review));
		await paste(getByTestId('panel-input'), oversizedScreenshot());

		expect((await findByTestId('panel-error')).textContent).toContain('over 10 MB');
		expect(server.requests).toEqual([]);
	});

	it('refuses an image past what one message takes', async () => {
		keepingImages(listeningToThePanel());
		review = answeredReview({ limits: { ...SEND_LIMITS, max_images_per_message: 1 } });

		const { getByTestId, findByTestId, getAllByTestId } = render(AgentPanel, inReview(review));
		await paste(getByTestId('panel-input'), screenshot());
		await findByTestId('attached-image');
		await paste(getByTestId('panel-input'), screenshot());

		expect((await findByTestId('panel-error')).textContent).toContain('At most 1 images at a time');
		expect(getAllByTestId('attached-image')).toHaveLength(1);
	});

	it('leaves a paste of plain text to the field', async () => {
		const server = keepingImages(listeningToThePanel());

		const { getByTestId, queryByTestId } = render(AgentPanel, inReview(review));
		await paste(getByTestId('panel-input'));

		expect(server.requests).toEqual([]);
		expect(queryByTestId('attached-images')).toBeNull();
	});

	it('keeps what was typed while the last message was on its way', async () => {
		const messages = fakeServer().hold('POST /api/message');

		const { getByTestId } = render(AgentPanel, inReview(review));
		review.conversation.composer.setText('Fix this');
		const sending = review.conversation.send([]);
		review.conversation.composer.setText('Fix this and the next one');
		messages.answer(0, null);
		await sending;

		expect(review.conversation.turns.at(-1)?.body).toBe('Fix this');
		expect((getByTestId('panel-input') as HTMLTextAreaElement).value).toBe('and the next one');
	});

	it('does not let an image too large to send take the place of one that fits', async () => {
		keepingImages(listeningToThePanel());
		review = answeredReview({ limits: { ...SEND_LIMITS, max_images_per_message: 1 } });

		const { getByTestId, findByTestId } = render(AgentPanel, inReview(review));
		await paste(getByTestId('panel-input'), oversizedScreenshot(), screenshot());

		expect((await findByTestId('panel-error')).textContent).toContain('over 10 MB');
		expect(getByTestId('attached-image').getAttribute('src')).toBe(`/api/images/${KEPT_AS}`);
	});
});

describe('what was said before the page opened', () => {
	it('draws what was said in another browser as it was said there: its screenshot by its id, its thread a chip, taken back and when', () => {
		const held: HeldThread = {
			thread_id: 'comment-1',
			anchor: lineAnchor(file.path, 'new', 2, 2, ['y = 3']),
			severity: 'question',
			body: 'Written in another browser',
			images: [],
			turns: [],
			raised_by: 'reader',
			resolved: false
		};
		const opened = openReview({
			files: [file],
			facts: { answerer_attached: true },
			held: [held],
			said: [
				{
					kind: 'said',
					said_id: 'panel-1',
					message_id: 'panel-1',
					author: 'reader',
					body: 'Why this way?',
					at: Date.now(),
					images: [KEPT_AS],
					threads: [held.thread_id],
					files: [],
					taken_back_at: Date.now() - TAKEN_BACK_AGO,
					taken_at: null
				},
				agentWords('Moved it.', { said_id: 'answer-3f2a', files: [namedFile(file.path)] })
			]
		});

		const { getByTestId } = render(AgentPanel, inReview(opened));

		expect(getByTestId('said-image').getAttribute('href')).toBe(`/api/images/${KEPT_AS}`);
		expect(getByTestId('panel-thread-ref').textContent).toContain('2');
		expect(getByTestId('panel-taken-back').textContent).toContain('Taken back 40s ago.');
		expect(getByTestId('answer-file').getAttribute('title')).toBe(file.path);
	});
});

describe('a file the agent names', () => {
	let review: Review;

	beforeEach(() => {
		review = answeredReview();
	});

	it('takes the reader to it when the diff holds it', async () => {
		const user = userEvent.setup();
		const shown = vi.spyOn(review.sections, 'show');
		review.conversation.receive(agentWords('Renamed it.', { files: [namedFile(file.path, { held_by_base: true })] }));
		const { getByTestId } = render(AgentPanel, inReview(review));

		await user.click(getByTestId('answer-file'));

		expect(shown).toHaveBeenCalledWith(file.path);
	});

	it('takes the reader to the renamed file for the path it had before the change renamed it', async () => {
		const user = userEvent.setup();
		review = openReview({
			files: [file],
			diff: { own_renames: [{ former_path: 'src/old_routes.py', path: file.path }] },
			facts: { answerer_attached: true }
		});
		const shown = vi.spyOn(review.sections, 'show');
		review.conversation.receive(
			agentWords('Renamed it.', { files: [namedFile('src/old_routes.py', { held_by_base: true })] })
		);
		const { getByTestId } = render(AgentPanel, inReview(review));

		await user.click(getByTestId('answer-file'));
		await settled();

		expect(review.views.onScreen.name).toBe('files');
		expect(shown).toHaveBeenCalledWith(file.path);
	});

	it('takes the reader to one the review holds under a narrower base, putting the whole review back first', async () => {
		const user = userEvent.setup();
		const other = diffFile({ path: 'src/other.py', hunks: [hunk([addedLine(1, 'z = 1')])] });
		review = answeredReview();
		const server = fakeServer();
		server.answerWith('GET /api/diff', (request) =>
			request.query.base === 'round:1'
				? diffResponse({ files: [file], own_paths: [file.path, other.path], base: sinceRound(1) })
				: diffResponse({ files: [file, other], base: REVIEW_BASE })
		);
		await review.diff.take();
		await review.diff.setBase('round:1');
		const shown = vi.spyOn(review.sections, 'show');
		review.conversation.receive(agentWords('Changed it too.', { files: [namedFile(other.path)] }));
		const { getByTestId } = render(AgentPanel, inReview(review));

		expect(getByTestId('answer-file').getAttribute('title')).toBe(other.path);
		await user.click(getByTestId('answer-file'));
		await settled();

		expect(review.diff.narrowed).toBe(false);
		expect(shown).toHaveBeenCalledWith(other.path);
	});

	it('says one neither the change nor its base holds is not in the diff yet, and takes the reader nowhere', async () => {
		const user = userEvent.setup();
		const shown = vi.spyOn(review.navigator, 'showFile');
		review.conversation.receive(agentWords('Split it out.', { files: [namedFile('src/made_since.py')] }));
		review.answerer.showWork(work({ text: 'splitting it out', files: [namedFile('src/made_since.py')] }));
		const { getByTestId } = render(AgentPanel, inReview(review));
		await tick();

		for (const chip of [getByTestId('answer-file'), getByTestId('progress-file')]) {
			expect(chip.textContent).toContain('made_since.py');
			expect(chip.getAttribute('title')).toBe('src/made_since.py — not in the diff yet');
			await user.click(chip);
		}

		expect(shown).not.toHaveBeenCalled();
	});
});

describe('sizing the panel', () => {
	it('widens it a step at a time with the arrow keys, leftward being wider', async () => {
		const user = userEvent.setup();
		const review = answeredReview();
		const before = review.layout.agentPanel.width;

		const { getByTestId } = render(AgentPanel, inReview(review));
		getByTestId('panel-resize').focus();
		await user.keyboard('{ArrowLeft}');

		expect(review.layout.agentPanel.width).toBeGreaterThan(before);
		await user.keyboard('{ArrowRight}');
		expect(review.layout.agentPanel.width).toBe(before);
	});
});

describe('a message on its way', () => {
	it('is not sent again when the panel is closed and opened while it travels', async () => {
		const user = userEvent.setup();
		const messages = fakeServer().hold('POST /api/message');
		const review = answeredReview();
		const first = render(AgentPanel, inReview(review));
		await user.type(first.getByTestId('panel-input'), 'Once');
		await user.click(first.getByTestId('send-message'));
		first.unmount();

		const again = render(AgentPanel, inReview(review));
		const send = again.getByTestId('send-message') as HTMLButtonElement;
		expect(send.disabled).toBe(true);
		await user.click(send);

		expect(messages.requests).toHaveLength(1);
	});

	it('leaves Ctrl+Shift+Enter, which finishes the review, to the review', async () => {
		const user = userEvent.setup();
		const server = listeningToThePanel();
		const { getByTestId } = render(AgentPanel, inReview(answeredReview()));

		await user.type(getByTestId('panel-input'), 'Not yet');
		await user.keyboard('{Control>}{Shift>}{Enter}{/Shift}{/Control}');

		expect(server.requestsTo('POST /api/message')).toHaveLength(0);
	});
});

// The first round, as the panel holds it while it waits in the agent's queue, and once the agent took it
const ROUND_WAITING = roundSent(1, 'Names first.', [], null);
const ROUND_TAKEN = roundSent(1, 'Names first.', [], Date.now());

/** A review an agent is answering, opened on a panel that holds the round, as it stands. */
function openedOnARound(round: RoundInPanel): Review {
	return openReview({ files: [file], facts: { title: TITLE, answerer_attached: true }, said: [round] });
}

describe('a round sent', () => {
	it("is the reader's turn: its summary, how many comments went with it, and a chip to each", () => {
		const review = answeredReview();
		const threadId = review.threads.add(newComment({ file: 'src/routes.py', startLine: 2, body: 'Why catch here?' }));
		const { getByTestId } = render(AgentPanel, inReview(review));

		handOverNext(review, heldPush(roundSent(1, 'Names first.', [threadId], null)));
		flushSync();

		const turn = getByTestId('panel-round').textContent;
		expect(turn).toContain('sent round 1');
		expect(turn).toContain('Names first.');
		expect(turn).toContain('1 comment with it');
		expect(turn).toContain('routes.py Line 2');
	});

	it('says how many of what the rules found went with it, where nothing written did', () => {
		const review = answeredReview();
		const { getByTestId } = render(AgentPanel, inReview(review));

		handOverNext(review, heldPush({ ...roundSent(1, '', [], null), finding_count: 5 }));
		flushSync();

		expect(getByTestId('panel-round').textContent).toContain('5 findings with it');
	});

	it("says it waits in the agent's queue until the agent takes it", () => {
		const { getByTestId } = render(AgentPanel, inReview(openedOnARound(ROUND_WAITING)));

		expect(getByTestId('panel-turns').textContent).toContain(inTheQueue('round'));
	});

	it('says the agent works through it once the agent took it', () => {
		const review = openedOnARound(ROUND_WAITING);
		const { getByTestId } = render(AgentPanel, inReview(review));

		handOverNext(review, heldPush(ROUND_TAKEN));
		flushSync();

		expect(getByTestId('panel-turns').textContent).toContain('Working through round 1');
	});

	it('draws what the agent says it is doing on it in place of that', () => {
		const review = openedOnARound(ROUND_TAKEN);
		const { getByTestId } = render(AgentPanel, inReview(review));

		handOverNext(review, {
			type: 'progress',
			work: work({ message_id: ROUND_TAKEN.said_id, text: 'renaming the proxies' })
		});
		flushSync();

		const turns = getByTestId('panel-turns').textContent;
		expect(turns).toContain('renaming the proxies');
		expect(turns).not.toContain('Working through round 1');
	});

	it('draws only what the agent says it is doing on it, never its work for something else', () => {
		const review = openedOnARound(ROUND_TAKEN);
		const { getByTestId } = render(AgentPanel, inReview(review));

		handOverNext(review, { type: 'progress', work: work({ message_id: 'panel-1', text: 'running the tests' }) });
		flushSync();

		const turns = getByTestId('panel-turns').textContent;
		expect(turns).toContain('Working through round 1');
		expect(turns).not.toContain('running the tests');
	});

	it('is answered as a message is: the answer lands under it, and nothing works on it any more', () => {
		const review = openedOnARound(ROUND_TAKEN);
		const { getByTestId } = render(AgentPanel, inReview(review));

		handOverNext(review, chatPush('Renamed the three.', { message_id: ROUND_TAKEN.said_id }));
		handOverNext(review, heldPush({ ...ROUND_TAKEN, ended: 'answered' }));
		flushSync();

		const turns = getByTestId('panel-turns').textContent;
		expect(turns).toContain('Renamed the three.');
		expect(turns).not.toContain('Working through round 1');
	});

	it('is no message awaiting a Take back', () => {
		const { queryByTestId } = render(AgentPanel, inReview(openedOnARound(ROUND_TAKEN)));

		expect(queryByTestId('panel-working-take-back')).toBeNull();
	});
});

describe('a message sent', () => {
	it("says it waits in the agent's queue until the agent takes it, and no longer once it has", async () => {
		listeningToThePanel();
		const review = answeredReview();
		const { getByTestId } = render(AgentPanel, inReview(review));
		await say(review, 'Run the tests');
		flushSync();
		const queued = getByTestId('panel-turns').textContent;

		handOverNext(review, heldPush(readersMessage(review.conversation.turns[0].id, 'Run the tests', Date.now())));
		flushSync();

		expect(queued).toContain(inTheQueue('message'));
		expect(getByTestId('panel-turns').textContent).not.toContain(inTheQueue('message'));
	});

	it('is awaited by no agent once only the draft keeps it: the review that held it holds it no more', () => {
		const facts = { title: TITLE, answerer_attached: true };
		openReview({ files: [file], facts, said: [readersMessage('panel-1', 'Run the tests', null)] });
		const reopened = openReview({ files: [file], facts });

		const { getByTestId } = render(AgentPanel, inReview(reopened));

		expect(getByTestId('panel-turns').textContent).not.toContain(inTheQueue('message'));
	});
});

describe('putting the agent away', () => {
	// The ways the agent is at work: on a message the reader sent, on work nobody asked for, and on a round it took
	const SET_TO_WORK: [string, (review: Review) => Promise<unknown>][] = [
		['on a message the reader sent', (review) => say(review, 'Run the tests')],
		['on work nobody asked for', async (review) => review.answerer.showWork(work({ text: 'taking the diff again' }))],
		['on a round it took', async (review) => handOverNext(review, heldPush(ROUND_TAKEN))]
	];

	it.each(SET_TO_WORK)('says on its rail that the agent is at work, %s', async (_how, setToWork) => {
		const user = userEvent.setup();
		listeningToThePanel();
		const review = answeredReview();
		const { getByTestId } = render(AgentPanel, inReview(review));
		await user.click(getByTestId('close-panel'));

		await setToWork(review);
		flushSync();

		expect(getByTestId('panel-rail-working')).toBeTruthy();
	});

	it('leaves the keyboard on the rail it leaves where it stood', async () => {
		const user = userEvent.setup();
		const { getByTestId } = render(AgentPanel, inReview(answeredReview()));

		await user.click(getByTestId('close-panel'));

		expect(document.activeElement).toBe(getByTestId('show-panel'));
	});

	it('counts on its rail what the agent said while it was away', async () => {
		const user = userEvent.setup();
		const review = answeredReview();
		const { getByTestId } = render(AgentPanel, inReview(review));
		await user.click(getByTestId('close-panel'));

		handOverNext(review, chatPush('Done.'));
		flushSync();

		expect(getByTestId('panel-rail-unread').textContent).toBe('1');
	});

	it('counts nothing on its rail for a round the reader sent while it was away', async () => {
		const user = userEvent.setup();
		const review = answeredReview();
		const { getByTestId, queryByTestId } = render(AgentPanel, inReview(review));
		await user.click(getByTestId('close-panel'));

		handOverNext(review, heldPush(ROUND_WAITING));
		flushSync();

		expect(queryByTestId('panel-rail-unread')).toBeNull();
	});

	it('is brought back by its rail, with what was said meanwhile', async () => {
		const user = userEvent.setup();
		const review = answeredReview();
		const { getByTestId } = render(AgentPanel, inReview(review));
		await user.click(getByTestId('close-panel'));
		handOverNext(review, chatPush('Done.'));

		await user.click(getByTestId('show-panel'));

		expect(getByTestId('panel-input')).toBeTruthy();
		expect(getByTestId('agent-panel').textContent).toContain('Done.');
	});

	it('counts afresh once it was brought back', async () => {
		const user = userEvent.setup();
		const review = answeredReview();
		const { getByTestId, queryByTestId } = render(AgentPanel, inReview(review));
		await user.click(getByTestId('close-panel'));
		handOverNext(review, chatPush('Done.'));
		await user.click(getByTestId('show-panel'));

		await user.click(getByTestId('close-panel'));

		expect(queryByTestId('panel-rail-unread')).toBeNull();
	});
});
