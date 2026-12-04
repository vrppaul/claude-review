<script lang="ts">
	import type { ClassValue } from 'svelte/elements';
	import { LINE_CODE_ROLE } from '$lib/dom/line-code';
	import { LINE_ROW_ROLE } from '$lib/dom/line-read-from.svelte';
	import type { LinePlace, LineSide } from '$lib/types';
	import LineFailure from '$lib/ui/LineFailure.svelte';
	import { blameCells } from '$lib/utils/blame-stretches';
	import type { DrawnLine } from '$lib/utils/drawn-file';
	import { splitRows, type SplitRow } from '$lib/utils/split-rows';
	import BlameCell from './BlameCell.svelte';
	import type { FileDrawing } from './file-drawing.svelte';
	import HunkGap from './HunkGap.svelte';
	import LineGutter from './LineGutter.svelte';
	import type { Reach } from './line-commenting.svelte';
	import FindingsTag from './FindingsTag.svelte';
	import LineNotes from './LineNotes.svelte';

	// The two columns are the two sides, the old on the left: the kind of line each colours as changed
	const CHANGED_IN: Record<LineSide, 'delete' | 'add'> = { old: 'delete', new: 'add' };
	// How a cell is tinted, and how its edge is coloured, when its line changed
	const TINTS: Record<LineSide, string> = { old: 'cr-cell-del', new: 'cr-cell-add' };
	const EDGES: Record<LineSide, string> = { old: 'cr-edge-del', new: 'cr-edge-add' };
	// How many columns each half spans: a number and the code; the old half, before them, who changed each line last
	// where that is shown, as the blame is of the lines the old half holds
	const HALF_COLUMNS = 2;
	const BLAMED_OLD_HALF_COLUMNS = 3;

	interface Props {
		/** The file made ready to draw, by whoever draws it. */
		drawing: FileDrawing;
	}

	let { drawing }: Props = $props();
	const commenting = $derived(drawing.commenting);
	const naming = $derived(drawing.naming);
	const blame = $derived(drawing.blame);
	// Who changed each line last as far as it is read; none where its read failed, which its section says
	const blameDrawn = $derived(blame?.drawn ?? null);
	// The columns of the old half, which what hangs under a row's left side spans: its number and its code, after
	// who changed each line last where that is shown
	const oldColumns = $derived(blameDrawn === null ? HALF_COLUMNS : BLAMED_OLD_HALF_COLUMNS);

	/** Whether a cell's line changed in the way its column shows. */
	function changed(cell: DrawnLine, column: LineSide): boolean {
		return cell.line.kind === CHANGED_IN[column];
	}

	/**
	 * Whether a cell wears the reader's mark: its line is being written
	 * about, or the page took them to it. The line taken to is marked in its
	 * own half alone: a line the change kept stands in both, and is the new
	 * side's.
	 */
	function marked(cell: DrawnLine, column: LineSide): boolean {
		return commenting.isMarked(cell.place) || (cell.place.side === column && drawing.arrivedAt(cell));
	}

	/**
	 * A cell's tint. The reader's mark is added to the change rather than
	 * replacing it, so a line keeps showing what changed on it while it is
	 * written about.
	 */
	function tint(cell: DrawnLine | null, column: LineSide): ClassValue {
		if (cell === null) return 'cr-cell-absent';
		return [changed(cell, column) && TINTS[column], marked(cell, column) && 'cr-cell-marked'];
	}

	/** A cell's edge: the reader's mark outranks the change, as it does across a row. */
	function edge(cell: DrawnLine | null, column: LineSide): ClassValue {
		if (cell === null) return 'cr-edge';
		if (marked(cell, column)) return ['cr-edge', 'cr-edge-marked'];
		return ['cr-edge', changed(cell, column) && EDGES[column]];
	}

	/**
	 * The line whose notes a column's half shows under a row, if it has any.
	 * A note sits under the side it is about — in two columns the old and the
	 * new line share a number, and a note in the wrong half says nothing about
	 * which one is meant — so the left half shows notes on removed lines only:
	 * an unchanged line is on the new side, and so are its notes.
	 */
	function notedIn(cell: DrawnLine | null, column: LineSide): LinePlace | null {
		if (cell === null || cell.place.side !== column || !commenting.hasNotes(cell.place)) return null;
		return cell.place;
	}

	/** Whether anything hangs under a row: a check failing on its line of the right, or a thread on either side. */
	function hangsUnder(row: SplitRow): boolean {
		const failing = row.right !== null && drawing.failuresUnder(row.right.place).length > 0;
		return failing || notedIn(row.left, 'old') !== null || notedIn(row.right, 'new') !== null;
	}

	/**
	 * How the keyboard reaches a row's left number. The right one is the row's
	 * stop, unless the row has nothing on the right; a removed line facing
	 * the line that replaced it is a line of its own, which Tab reaches; an
	 * unchanged line's left number is the same line as its right one.
	 */
	function leftReach(row: SplitRow): Reach {
		if (row.right === null) return 'row-stop';
		return row.left === row.right ? 'pointer' : 'tab';
	}
</script>

<div data-testid="split-view">
	{#each drawing.hunks() as hunk (hunk.key)}
		{@const rows = splitRows(hunk.lines)}
		{@const cells =
			blameDrawn === null
				? null
				: blameCells(
						rows.map((row) => ({ drawn: row.left, hangs: hangsUnder(row) })),
						blameDrawn.runs
					)}
		<div class="cr-hunk">
			<HunkGap gap={hunk.gap} header={hunk.header} {drawing} />

			<table class="cr-code w-full table-fixed border-collapse font-mono">
				<!-- Fixed layout with both content columns unsized: the two halves
					then split what the gutters leave, so neither side is wider. Who
					changed each line last stands left of the old half, whose lines
					it is of, so the new half reads as it always does. -->
				<colgroup>
					{#if blameDrawn !== null}
						<col class="cr-blame-column" />
					{/if}
					<col class="w-(--cr-line-number-width)" />
					<col />
					<col class="w-(--cr-line-number-width)" />
					<col />
				</colgroup>
				<tbody>
					{#each rows as row (row.key)}
						{@const leftNotes = notedIn(row.left, 'old')}
						{@const rightNotes = notedIn(row.right, 'new')}
						<tr data-testid="split-row" data-role={LINE_ROW_ROLE} class="cr-side-del">
							{#if blame !== null && blameDrawn !== null}
								<BlameCell
									{blame}
									cell={row.left === null ? undefined : cells?.get(row.left.key)}
									readAt={blameDrawn.readAt}
								/>
							{/if}
							<td
								class={[
									'cr-gutter w-(--cr-line-number-width) p-0 text-right select-none',
									edge(row.left, 'old'),
									tint(row.left, 'old')
								]}
								onmouseenter={() => row.left && commenting.enter(row.left)}
							>
								{#if row.left}
									<LineGutter drawn={row.left} side="old" reach={leftReach(row)} {commenting} />
								{/if}
							</td>
							<!-- The code a block of its own in its cell, as on the side of the right -->
							<td class={['cr-code-cell border-r border-base-300 px-2', tint(row.left, 'old')]}>
								<div
									data-testid="split-old-code"
									data-role={LINE_CODE_ROLE}
									role="presentation"
									class="whitespace-pre-wrap"
									onmousemove={(event) => row.left && naming?.point(event, event.currentTarget, row.left)}
									onmouseleave={(event) => row.left && naming?.point(event, event.currentTarget, row.left)}
									onclick={(event) => row.left && naming?.press(event, event.currentTarget, row.left)}
								>
									{#if row.left}{@html row.left.markup}{/if}
								</div>
							</td>

							<td
								class={[
									'cr-gutter cr-side-add w-(--cr-line-number-width) p-0 text-right select-none',
									edge(row.right, 'new'),
									tint(row.right, 'new')
								]}
								onmouseenter={() => row.right && commenting.enter(row.right)}
							>
								{#if row.right}
									<LineGutter drawn={row.right} side="new" reach="row-stop" {commenting} />
								{/if}
							</td>
							<!-- What the rules found on it at the code's right edge, its count alone in half the room, before the
								code so the code runs beside it; the code a block of its own, so whatever reads the line reads its
								code alone -->
							<td class={['cr-side-add cr-code-cell px-2 pr-4', tint(row.right, 'new')]}>
								{#if row.right}{@const right = row.right}{@const [first, ...more] = drawing.findingsOn(
										right.place
									)}{#if first !== undefined}<FindingsTag
											{drawing}
											line={right.place.number}
											found={[first, ...more]}
											says="count"
										/>{/if}
									<div
										data-testid="split-new-code"
										data-role={LINE_CODE_ROLE}
										role="presentation"
										class="whitespace-pre-wrap"
										onmousemove={(event) => naming?.point(event, event.currentTarget, right)}
										onmouseleave={(event) => naming?.point(event, event.currentTarget, right)}
										onclick={(event) => {
											naming?.press(event, event.currentTarget, right);
											drawing.pressBrokenWords(event, right);
										}}
									>
										{@html drawing.markupOf(right)}
									</div>{/if}
							</td>
						</tr>

						<!-- What the checks found failing on the line of the right, under it as its notes are -->
						{#each row.right ? drawing.failuresUnder(row.right.place) : [] as found (found)}
							<tr>
								<td colspan={oldColumns}></td>
								<td colspan={HALF_COLUMNS}>
									<LineFailure
										check={found.check}
										what={found.failure.what}
										why={found.failure.why}
										outOfDate={found.outOfDate}
										testId="line-failure"
									/>
								</td>
							</tr>
						{/each}

						{#if leftNotes || rightNotes}
							<tr>
								<td colspan={oldColumns} class="align-top">
									{#if leftNotes}
										<LineNotes {commenting} place={leftNotes} />
									{/if}
								</td>
								<td colspan={HALF_COLUMNS} class="align-top">
									{#if rightNotes}
										<LineNotes {commenting} place={rightNotes} />
									{/if}
								</td>
							</tr>
						{/if}
					{/each}
				</tbody>
			</table>
		</div>
	{/each}
	{#if drawing.end}
		<HunkGap gap={drawing.end} header="" {drawing} />
	{/if}
</div>
