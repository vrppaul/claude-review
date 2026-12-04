import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import { userEvent } from '@testing-library/user-event';
import FileSection from '$lib/components/FileSection.svelte';
import ReviewHeader from '$lib/components/ReviewHeader.svelte';
import { addedLine, contextLine, diffFile, hunk, removedLine } from '../diff';
import { finding, takeFindings } from '../findings';
import { inReview, openReview } from '../review';
import { settled } from '../settled';

/** A change to line 30 of a file: what the rules found stands on it. */
const file = diffFile({
	path: 'src/app.py',
	hunks: [
		hunk([removedLine(30, 'gone = 1'), addedLine(30, 'there = 2'), contextLine(31, 31, 'kept = 3')], {
			old_start: 30,
			new_start: 30
		})
	]
});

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
	goes: false
});

/** Draw the file's section in a review whose rules found these on the take it opens on. */
function drawnFinding(found: (typeof NESTED)[]): void {
	const review = openReview({ files: [file], findings: takeFindings({ findings: found }) });
	render(FileSection, inReview(review, { file }));
}

/** Words as the reader reads them, however the markup breaks them. */
function read(element: HTMLElement): string {
	return element.textContent.replace(/\s+/g, ' ').trim();
}

describe('the card of what the rules found on a line', () => {
	it('opens from the line’s tag: why each rule was broken, and how many go with the round by themselves', async () => {
		drawnFinding([NESTED, PASSES_ON]);

		await userEvent.click(await screen.findByTestId('finding-tag'));

		expect(read(screen.getByTestId('finding-card'))).toContain('1 of 2 go with your round by their rules');
		expect(screen.getAllByTestId('finding-why').map(read)).toEqual(['a helper inside', 'only calls another']);
	});

	it('says the round that sent what was found, once a round sent it', async () => {
		drawnFinding([finding({ ...NESTED, goes: false, sent_in_round: 2 })]);

		await userEvent.click(await screen.findByTestId('finding-tag'));

		expect(read(screen.getByTestId('finding-card'))).toContain('Sent with round 2');
	});

	it('says how many of what was found rounds sent, and the latest round that did', async () => {
		drawnFinding([
			finding({ ...NESTED, goes: false, sent_in_round: 2 }),
			finding({ ...NESTED, fingerprint: 'c3d4e5f6a7b8c9d0-0', goes: false, sent_in_round: 1 }),
			finding({ ...NESTED, fingerprint: 'd4e5f6a7b8c9d0e1-0' })
		]);

		await userEvent.click(await screen.findByTestId('finding-tag'));

		expect(read(screen.getByTestId('finding-card'))).toContain('2 of 3 sent with round 2');
	});

	it('opens from the words the rule found, underlined in the line', async () => {
		drawnFinding([NESTED]);

		await userEvent.click(await screen.findByText('there'));

		expect(screen.getAllByTestId('finding-why').map(read)).toEqual(['a helper inside']);
	});

	it('names a rule broken twice on the line once, as the one rule it is', async () => {
		drawnFinding([NESTED, { ...NESTED, fingerprint: 'c3d4e5f6a7b8c9d0-1', words: 'twice' }]);

		await userEvent.click(await screen.findByTestId('finding-tag'));

		expect(screen.getByTestId('finding-card-heading').textContent).toBe('Function inside a function');
	});

	it('closes on a second press of the line’s tag', async () => {
		drawnFinding([NESTED]);
		const tag = await screen.findByTestId('finding-tag');
		await userEvent.click(tag);

		await userEvent.click(tag);

		expect(screen.queryByTestId('finding-card')).toBeNull();
	});

	it('gives the keyboard to the line’s tag as it closes, though the words opened it', async () => {
		drawnFinding([NESTED]);
		await userEvent.click(await screen.findByText('there'));

		await userEvent.keyboard('{Escape}');

		expect(document.activeElement).toBe(screen.getByTestId('finding-tag'));
	});

	it('opens Settings on its page of rules, on the rule it found, and gives the line the keyboard as it closes', async () => {
		const review = openReview({ files: [file], findings: takeFindings({ findings: [NESTED] }) });
		render(ReviewHeader, inReview(review));
		render(FileSection, inReview(review, { file }));
		await userEvent.click(await screen.findByTestId('finding-tag'));

		await userEvent.click(screen.getByTestId('finding-set-up-rules'));
		await settled();

		expect([review.settingsPane.open, review.settingsPane.page, review.settingsPane.pointed]).toEqual([
			true,
			'rules',
			NESTED.rule
		]);
		expect(document.activeElement).toBe(screen.getByTestId('settings-menu-back'));

		await userEvent.keyboard('{Escape}');
		await settled();

		expect(document.activeElement).toBe(screen.getByTestId('finding-tag'));
	});
});
