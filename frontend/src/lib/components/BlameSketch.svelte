<script lang="ts">
	import SketchPane from './SketchPane.svelte';

	/** A line of a file, by its number. */
	interface Line {
		number: number;
		code: string;
	}

	/** A run of lines one commit wrote last: how old the commit is, its summary, and its lines. */
	interface Run {
		age: string;
		summary: string;
		lines: Line[];
	}

	/** A line of a change in the history, removed or added. */
	interface Changed {
		sign: '-' | '+';
		code: string;
	}

	// The run whose history is open, and the one under it; short enough for the card
	const OPEN: Run = {
		age: '3d',
		summary: 'Cache sessions',
		lines: [
			{ number: 12, code: 'def session(user):' },
			{ number: 13, code: '    cached = CACHE.get(user)' },
			{ number: 14, code: '    return cached or start(user)' }
		]
	};
	const BELOW: Run = {
		age: '2w',
		summary: 'Close on sign-out',
		lines: [{ number: 15, code: 'def close(session):' }]
	};
	// What the open run's history says of the commit, and what it did to the lines
	const COMMIT = 'a1b2c3d · Ada · 3 days ago';
	const COMMIT_SUMMARY = "Cache each user's session";
	const CHANGED: Changed[] = [
		{ sign: '-', code: '    return start(user)' },
		{ sign: '+', code: '    cached = CACHE.get(user)' },
		{ sign: '+', code: '    return cached or start(user)' }
	];
	// How each sign of a change is tinted, as the diff tints it
	const TINTS: Record<Changed['sign'], string> = { '-': 'cr-blame-sketch-removed', '+': 'cr-blame-sketch-added' };
	const HEADING = `History of lines ${OPEN.lines[0]?.number ?? ''}–${OPEN.lines.at(-1)?.number ?? ''}`;
</script>

<!-- A run of the code's lines one commit wrote, drawn as the page draws it on the column before the numbers: open,
	its words in ink; the run under it at rest -->
{#snippet run(drawn: Run, open: boolean)}
	<span
		class={['cr-blame-sketch-run', open ? 'cr-blame-sketch-open' : 'cr-blame-sketch-ruled-off']}
		style:--cr-blame-sketch-rows={drawn.lines.length}
	>
		<span class="cr-blame-sketch-age">{drawn.age}</span>
		<span>{drawn.summary}</span>
	</span>
	{#each drawn.lines as line (line.number)}
		<span class={['cr-blame-sketch-number', !open && line === drawn.lines[0] && 'cr-blame-sketch-ruled-off']}
			>{line.number}</span
		>
		<span class={['cr-blame-sketch-code', !open && line === drawn.lines[0] && 'cr-blame-sketch-ruled-off']}
			>{line.code}</span
		>
	{/each}
{/snippet}

<!-- Who changed each line last, sketched on the review's own grounds, marks and faces, so it follows the theme: a
	run of lines open, and the pane under it of their history, newest change first -->
<div data-testid="blame-sketch" class="cr-sketch cr-blame-sketch" aria-hidden="true">
	<div class="cr-blame-sketch-lines">
		{@render run(OPEN, true)}
		{@render run(BELOW, false)}
	</div>
	<SketchPane>
		<div class="cr-sketch-pane-row">
			<span class="cr-blame-sketch-heading">{HEADING}</span>
			<span class="cr-blame-sketch-age">1 of 2</span>
		</div>
		<div class="cr-sketch-pane-row cr-blame-sketch-commit">
			<span class="cr-blame-sketch-age">{COMMIT}</span>
			<span class="cr-blame-sketch-heading">{COMMIT_SUMMARY}</span>
		</div>
		<div>
			{#each CHANGED as changed, index (index)}
				<div class={['cr-blame-sketch-change', TINTS[changed.sign]]}>{changed.sign}{changed.code}</div>
			{/each}
		</div>
	</SketchPane>
</div>
