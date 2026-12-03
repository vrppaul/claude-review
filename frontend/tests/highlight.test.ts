import { describe, it, expect } from 'vitest';
import { HighlightedSides } from '$lib/review/highlighted-sides.svelte';
import { drawnHunks } from '$lib/utils/drawn-file';
import { languageOf, NO_WHOLE_SIDES } from '$lib/utils/highlight';
import type { DiffFile, DiffLine } from '$lib/types';
import { addedLine, contextLine, diffFile, hunk, removedLine } from './diff';
import { textShownBy } from './elements';
import { fakeServer } from './fake-server';
import { settled } from './settled';

/** A line the change left alone, at the same number in both versions. */
function context(lineNumber: number, content: string): DiffLine {
	return contextLine(lineNumber, lineNumber, content);
}

function fileOf(lines: DiffLine[], path = 'src/thing.py'): DiffFile {
	return diffFile({ path, hunks: [hunk(lines)] });
}

/** The markup each line of each hunk is drawn with, highlighted as this language, each hunk as a document. */
function highlightFile(file: DiffFile, language: string | null): string[][] {
	return drawnHunks(file, language, NO_WHOLE_SIDES, false).map((drawn) => drawn.lines.map((line) => line.markup));
}

// A file whose docstring opens above the lines its change shows, and the content of each of its sides
const DOCUMENTED = 'src/config.py';
const BEFORE = 'a'.repeat(40);
const AFTER = 'b'.repeat(40);
const DOCUMENTED_LINES = [
	'def load():',
	'    """Read the config.',
	'',
	'    Falls back to defaults.',
	'    """',
	'    return read()'
];
const CHANGED_LINES = [...DOCUMENTED_LINES.slice(0, -1), '    return read(strict=True)'];

/** The file's change: its last line replaced, the hunk starting inside the docstring. */
function documentedChange(): DiffFile {
	return diffFile({
		path: DOCUMENTED,
		old_blob: BEFORE,
		new_blob: AFTER,
		hunks: [
			hunk([
				context(4, DOCUMENTED_LINES[3]),
				context(5, DOCUMENTED_LINES[4]),
				removedLine(6, DOCUMENTED_LINES[5]),
				addedLine(6, CHANGED_LINES[5])
			])
		]
	});
}

/** A server that answers each side of the documented file by its content's id. */
function servingBothSides(): ReturnType<typeof fakeServer> {
	const server = fakeServer();
	const sides: Record<string, string[]> = { [BEFORE]: DOCUMENTED_LINES, [AFTER]: CHANGED_LINES };
	server.answerWith('GET /api/blob-lines', (request) => ({ lines: sides[request.query.blob] }));
	return server;
}

describe("a file's sides highlighted whole", () => {
	it('reads code after a docstring as code where the hunk starts inside it, once its sides are read', async () => {
		servingBothSides();
		const sides = new HighlightedSides();
		const file = documentedChange();

		sides.read(file, 'python');
		await settled();
		const [highlighted] = drawnHunks(file, 'python', sides.of(file, 'python'), false).map((drawn) =>
			drawn.lines.map((line) => line.markup)
		);

		// The closing quotes close the docstring opened above the hunk: what follows on either side is code
		expect(highlighted[1]).toContain('hljs-string');
		expect(highlighted[2]).toContain('hljs-keyword');
		expect(highlighted[3]).toContain('hljs-keyword');
		expect(highlighted.map(textShownBy)).toEqual([
			DOCUMENTED_LINES[3],
			DOCUMENTED_LINES[4],
			DOCUMENTED_LINES[5],
			CHANGED_LINES[5]
		]);
	});

	it('asks for each side once by its content, however often the file is drawn', async () => {
		const server = servingBothSides();
		const sides = new HighlightedSides();

		sides.read(documentedChange(), 'python');
		sides.read(documentedChange(), 'python');
		await settled();
		sides.read(documentedChange(), 'python');

		const asked = server.requestsTo('GET /api/blob-lines').map((request) => request.query.blob);
		expect(asked.toSorted()).toEqual([BEFORE, AFTER]);
	});

	it('keeps only the sides the diff put on screen holds, and reads a dropped one again when drawn', async () => {
		const server = servingBothSides();
		const sides = new HighlightedSides();
		const file = documentedChange();
		sides.read(file, 'python');
		await settled();

		sides.keepOnly([diffFile({ path: DOCUMENTED, old_blob: null, new_blob: AFTER })]);
		sides.read(file, 'python');
		await settled();

		const asked = server.requestsTo('GET /api/blob-lines').map((request) => request.query.blob);
		expect(asked.toSorted()).toEqual([BEFORE, BEFORE, AFTER]);
	});
});

describe("the colours of a file's code", () => {
	it('keeps a docstring coloured on every one of its lines', () => {
		const file = fileOf([
			context(1, 'def load():'),
			context(2, '    """Read the config.'),
			context(3, ''),
			context(4, '    Falls back to defaults.'),
			context(5, '    """'),
			context(6, '    return 1')
		]);

		const [highlighted] = highlightFile(file, 'python');

		// Lines 2-5 are one string literal; the middle ones are the regression
		expect(highlighted[1]).toContain('hljs-string');
		expect(highlighted[3]).toContain('hljs-string');
		expect(highlighted[4]).toContain('hljs-string');
	});

	it('does not colour code after a docstring as if it were still inside one', () => {
		const file = fileOf([context(1, '"""Module docs."""'), context(2, 'import os'), context(3, 'VALUE = 1')]);

		const [highlighted] = highlightFile(file, 'python');

		expect(highlighted[1]).toContain('hljs-keyword');
		expect(highlighted[2]).not.toContain('hljs-string');
	});

	it('produces one entry per row, in order', () => {
		const file = fileOf([context(1, 'a = 1'), context(2, 'b = 2')]);

		const [highlighted] = highlightFile(file, 'python');

		expect(highlighted).toHaveLength(2);
		expect(highlighted[0]).toContain('a');
		expect(highlighted[1]).toContain('b');
	});

	it('reads each side of a replacement as its own version of the file', () => {
		// The removed line opens a string the added line does not
		const file = fileOf([
			context(1, 'x = 1'),
			removedLine(2, 'note = "old'),
			addedLine(2, 'note = "new"'),
			context(3, 'y = 2')
		]);

		const [highlighted] = highlightFile(file, 'python');

		// The trailing context line belongs to both sides and is plain code
		expect(highlighted[3]).not.toContain('hljs-string');
	});

	it('gives every row the markup of its own line, on whichever side it is', () => {
		const file = fileOf([
			context(1, 'first = 1'),
			removedLine(2, 'gone = 2'),
			removedLine(3, 'also_gone = 3'),
			addedLine(2, 'came = 4'),
			context(4, 'last = 5')
		]);

		const [highlighted] = highlightFile(file, 'python');

		expect(highlighted.map(textShownBy)).toEqual(['first = 1', 'gone = 2', 'also_gone = 3', 'came = 4', 'last = 5']);
	});

	it('escapes markup when there is no language', () => {
		const file = fileOf([context(1, '<script>alert(1)</script>')], 'notes.unknown');

		const [highlighted] = highlightFile(file, null);

		expect(highlighted[0]).not.toContain('<script>');
		expect(highlighted[0]).toContain('&lt;script&gt;');
	});

	it('escapes markup inside a highlighted language too', () => {
		const file = fileOf([context(1, 'html = "<b>&</b>"')]);

		const [highlighted] = highlightFile(file, 'python');

		expect(highlighted[0]).not.toContain('<b>');
		expect(highlighted[0]).toContain('&lt;b&gt;');
	});

	it('highlights each hunk on its own so one cannot bleed into the next', () => {
		const file = diffFile({
			path: 'src/thing.py',
			hunks: [
				hunk([context(1, 'note = "unterminated')]),
				hunk([context(40, 'import os')], { old_start: 40, new_start: 40 })
			]
		});

		const hunks = highlightFile(file, 'python');

		expect(hunks).toHaveLength(2);
		expect(hunks[1][0]).toContain('hljs-keyword');
	});
});

describe('which language a file is read as', () => {
	it("is told by the file's extension", () => {
		expect(languageOf('diff', 'src/a.py')).toBe('python');
		expect(languageOf('files', 'src/a.rs')).toBe('rust');
		expect(languageOf('diff', 'src/Controller.php')).toBe('php');
	});

	it('is none for an extension nobody knows', () => {
		expect(languageOf('diff', 'LICENSE')).toBeNull();
		expect(languageOf('files', 'a.unknownext')).toBeNull();
	});

	it("is markdown for a transcript's messages, whose labels have no extension", () => {
		expect(languageOf('transcript', 'user (22:41) #1')).toBe('markdown');
	});
});
