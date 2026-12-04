<script lang="ts" module>
	// What the browser counts a press a key made as: no click, at no place
	const A_KEYS_PRESS = 0;
	// The words' height is centred on the press: half of it stands above
	const HALF = 0.5;

	/**
	 * How far below the words on a run's first row the press was, the words' height centred on it: no further than
	 * the run's last row, nor above its first.
	 */
	function shiftTo(pressedY: number, words: DOMRectReadOnly, label: DOMRectReadOnly): number {
		const below = pressedY - words.top - words.height * HALF;
		return Math.min(Math.max(below, 0), label.bottom - words.bottom);
	}

	/** Where the words stand moved down by the shift, as the lines scroll; null once they are no longer drawn. */
	function shiftedBox(words: HTMLElement, shift: number): DOMRectReadOnly | null {
		if (!words.isConnected) return null;
		const box = words.getBoundingClientRect();
		return new DOMRect(box.x, box.y + shift, box.width, box.height);
	}
</script>

<script lang="ts">
	import { untrack } from 'svelte';
	import { seenIn } from '$lib/dom/in-sight';
	import type { Spot } from '$lib/ui/pane';
	import type { BlameStretch } from '$lib/utils/blame-stretches';
	import { ageOf, calendarDate } from '$lib/utils/time';
	import type { FileBlame } from './file-blame.svelte';

	interface Props {
		/** Who changed the file's lines last, whose section draws the pane of a run's history. */
		blame: FileBlame;
		/** The stretch of drawn rows the label spans. */
		stretch: BlameStretch;
		/** When the blame was read, which the commit's age is said against. */
		readAt: number;
	}

	let { blame, stretch, readAt }: Props = $props();

	const commit = $derived(stretch.run.commit);
	// Its words on the run's first row: where the pane of the run's history stands, moved down to the row pressed
	let words = $state<HTMLSpanElement>();

	/**
	 * The spot of the run pressed, which the pane follows as the lines scroll: a row's height where the pointer
	 * pressed, or on the run's first row in sight where a key did. A run may be taller than the window.
	 */
	function pressedAt(event: MouseEvent & { currentTarget: HTMLButtonElement }): Spot {
		const said = words;
		if (said === undefined) return () => null;
		const labelBox = event.currentTarget.getBoundingClientRect();
		const wordsBox = said.getBoundingClientRect();
		// A key's press has no place of its own
		const pressedY =
			event.detail === A_KEYS_PRESS ? seenIn(event.currentTarget).top + wordsBox.height * HALF : event.clientY;
		const shift = shiftTo(pressedY, wordsBox, labelBox);
		return () => shiftedBox(said, shift);
	}

	/**
	 * The label announces itself to the blame it is drawn for, and is let go as it goes, with the pane by it: never
	 * to the blame its prop names then, which its section may have put away by the time the label goes.
	 */
	function announce(label: HTMLElement): () => void {
		return untrack(() => blame).labelDrawn(label);
	}
</script>

<!-- A button down every row of a stretch of lines, saying on the first the age and summary of the commit that changed
	them last, which opens their history in the pane its section draws by the row pressed, apart from the lines,
	which would cut it -->
<button
	type="button"
	data-testid="blame-label"
	class="cr-blame-label cr-pressable"
	title="{commit.summary} · {commit.author}, {calendarDate(commit.at)}"
	aria-haspopup="dialog"
	aria-expanded={blame.isOpen(stretch)}
	onclick={(event: MouseEvent & { currentTarget: HTMLButtonElement }) =>
		blame.toggleHistory(stretch, event.currentTarget, pressedAt(event))}
	{@attach announce}
>
	<span bind:this={words} class="cr-blame-words">
		<span class="cr-blame-age">{ageOf(commit.at, readAt)}</span>
		<span class="cr-blame-summary">{commit.summary}</span>
	</span>
</button>
