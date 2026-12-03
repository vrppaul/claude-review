/**
 * The code of a line, found from the line's number: what marks a name on a
 * line needs, where only the number is known by the line's place.
 */

// What a line's code is known by in its row, after its number (RawView, SplitView)
export const LINE_CODE_ROLE = 'line-code';

// The code of a line, wherever it stands in what follows its number: in a cell of its own, beside what was found on it
const LINE_CODE = `[data-role="${LINE_CODE_ROLE}"]`;

/**
 * The code of the line a number is of: the first code that follows the
 * number in its row, looked for in what follows the number and, outward,
 * what holds it. A row reads a line's number before its code, in one layout
 * and in two.
 */
export function codeOfLine(number: HTMLElement): HTMLElement | null {
	for (let holder: Element | null = number; holder !== null; holder = holder.parentElement) {
		for (let next = holder.nextElementSibling; next !== null; next = next.nextElementSibling) {
			const code = next.matches(LINE_CODE) ? next : next.querySelector(LINE_CODE);
			if (code instanceof HTMLElement) return code;
		}
	}
	return null;
}
