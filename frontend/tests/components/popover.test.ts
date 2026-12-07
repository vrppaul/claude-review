import { describe, it, expect, beforeEach } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/svelte';
import { tick } from 'svelte';
import { userEvent } from '@testing-library/user-event';
import ReviewHeader from '$lib/components/ReviewHeader.svelte';
import type { Review } from '$lib/review/review.svelte';
import { contextLine, diffFile, diffResponse, hunk } from '../diff';
import { fakeServer, keepingSettings } from '../fake-server';
import { inReview, openReview } from '../review';

const ROUND_ONE = {
	key: 'round:1',
	kind: 'round',
	label: 'Round 1',
	phrase: 'changes since round 1',
	at: null,
	changed: 2
};

let review: Review;

beforeEach(() => {
	const server = fakeServer();
	server.answer('GET /api/diff', diffResponse());
	server.answer('GET /api/versions', { versions: [ROUND_ONE] });
	server.answer('GET /api/rules', { languages: [] });
	keepingSettings(server);
	review = openReview({ files: [diffFile({ path: 'a.py', hunks: [hunk([contextLine(1, 1, 'x')])] })] });
});

describe('a menu in the header', () => {
	it('says it opens a pane, whether it is open, and which pane it is', async () => {
		const user = userEvent.setup();
		render(ReviewHeader, inReview(review));
		const toggle = screen.getByTestId('settings-toggle');
		expect(toggle.getAttribute('aria-haspopup')).toBe('dialog');
		expect(toggle.getAttribute('aria-expanded')).toBe('false');

		await user.click(toggle);

		const menu = screen.getByTestId('settings-menu');
		expect(toggle.getAttribute('aria-expanded')).toBe('true');
		expect(toggle.getAttribute('aria-controls')).toBe(menu.id);
		expect(menu.getAttribute('role')).toBe('dialog');
		expect(menu.getAttribute('aria-label')).toBe('Settings');
	});

	it('takes the keyboard into itself when it opens', async () => {
		const user = userEvent.setup();
		render(ReviewHeader, inReview(review));

		await user.click(screen.getByTestId('settings-toggle'));

		expect(screen.getByTestId('settings-menu').contains(document.activeElement)).toBe(true);
	});

	it('gives the keyboard to the first of what it holds, not to the close at its head', async () => {
		const user = userEvent.setup();
		render(ReviewHeader, inReview(review));

		await user.click(screen.getByTestId('settings-toggle'));

		expect(document.activeElement).toBe(screen.getByTestId('layout-unified'));
	});

	it('closes from the close at its head and gives the keyboard back to what opened it', async () => {
		const user = userEvent.setup();
		render(ReviewHeader, inReview(review));
		await user.click(screen.getByTestId('settings-toggle'));

		await user.click(screen.getByTestId('settings-menu-close'));

		expect(screen.queryByTestId('settings-menu')).toBeNull();
		expect(document.activeElement).toBe(screen.getByTestId('settings-toggle'));
	});

	it('closes on Escape and gives the keyboard back to what opened it', async () => {
		const user = userEvent.setup();
		render(ReviewHeader, inReview(review));
		await user.click(screen.getByTestId('settings-toggle'));

		await user.keyboard('{Escape}');

		expect(screen.queryByTestId('settings-menu')).toBeNull();
		expect(document.activeElement).toBe(screen.getByTestId('settings-toggle'));
	});

	it('closes as soon as the reader presses anywhere else', async () => {
		const user = userEvent.setup();
		render(ReviewHeader, inReview(review));
		await user.click(screen.getByTestId('settings-toggle'));

		await user.pointer({ keys: '[MouseLeft>]', target: document.body });

		expect(screen.queryByTestId('settings-menu')).toBeNull();
	});

	it('is one open at a time: opening another closes it', async () => {
		const user = userEvent.setup();
		render(ReviewHeader, inReview(review));
		await user.click(screen.getByTestId('settings-toggle'));

		await user.click(screen.getByTestId('base-picker'));

		expect(screen.queryByTestId('settings-menu')).toBeNull();
		expect(screen.getByTestId('base-list')).toBeTruthy();
	});
});

describe('the list of bases', () => {
	it('puts the keyboard in its filter, and back on the base once one is taken', async () => {
		const user = userEvent.setup();
		render(ReviewHeader, inReview(review));
		await user.click(screen.getByTestId('base-picker'));
		expect(document.activeElement).toBe(screen.getByTestId('base-filter'));

		await user.click(await screen.findByTestId('base-option'));

		expect(screen.queryByTestId('base-list')).toBeNull();
		expect(document.activeElement).toBe(screen.getByTestId('base-picker'));
	});
});

describe('a pane and the keyboard', () => {
	it('closes once the keyboard leaves it for anything else, so only one is open at a time', async () => {
		const user = userEvent.setup();
		render(ReviewHeader, inReview(review));
		await user.click(screen.getByTestId('base-picker'));
		const list = screen.getByTestId('base-list');
		await screen.findAllByTestId('base-option');

		while (list.contains(document.activeElement)) await user.tab();

		expect(screen.queryByTestId('base-list')).toBeNull();
	});

	it('keeps the keyboard when its own words are pressed, and gives it back on Escape', async () => {
		const user = userEvent.setup();
		render(ReviewHeader, inReview(review));
		await user.click(screen.getByTestId('base-picker'));

		await user.click(within(screen.getByTestId('base-list')).getByText('Compare the working tree against'));
		await user.keyboard('{Escape}');

		expect(document.activeElement).toBe(screen.getByTestId('base-picker'));
	});

	it('leaves Escape to an input method composing a word in its field', async () => {
		const user = userEvent.setup();
		render(ReviewHeader, inReview(review));
		await user.click(screen.getByTestId('base-picker'));

		await fireEvent.keyDown(screen.getByTestId('base-filter'), { key: 'Escape', isComposing: true });

		expect(screen.getByTestId('base-list')).toBeTruthy();
	});

	it('gives the keyboard back to the field it was opened from by its keys', async () => {
		const user = userEvent.setup();
		render(ReviewHeader, inReview(review));
		const field = document.body.appendChild(document.createElement('textarea'));
		field.focus();

		review.submission.setFinishing(true);
		await tick();
		await user.keyboard('{Escape}');

		expect(document.activeElement).toBe(field);
		field.remove();
	});
});
