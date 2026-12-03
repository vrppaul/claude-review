/**
 * Moments said the way a reader says them: how long ago, at what time, on
 * what day, how old code is, and how long something has been waited for.
 *
 * One way to say each, so a thread, the panel and the list of bases never
 * disagree about what the same few minutes are called.
 */

const MILLISECONDS_IN_A_SECOND = 1000;
const SECONDS_IN_A_MINUTE = 60;
const SECONDS_IN_AN_HOUR = 3600;
const SECONDS_IN_A_DAY = 86_400;
const SECONDS_IN_A_WEEK = 604_800;
// A month of thirty days and a year of 365: an age says how old in whole ones, never a date
const SECONDS_IN_A_MONTH = 2_592_000;
const SECONDS_IN_A_YEAR = 31_536_000;

/** A unit a span of time is said in, and the letter it is said with. */
interface TimeUnit {
	seconds: number;
	letter: string;
}

// The smallest unit, which a span shorter than any whole unit is said in too: "0s ago"
const SECONDS: TimeUnit = { seconds: 1, letter: 's' };
// The largest first: a span is said in the largest unit it holds a whole one of. A conversation's go up to days
const SPOKEN_UNITS: readonly TimeUnit[] = [
	{ seconds: SECONDS_IN_A_DAY, letter: 'd' },
	{ seconds: SECONDS_IN_AN_HOUR, letter: 'h' },
	{ seconds: SECONDS_IN_A_MINUTE, letter: 'm' },
	SECONDS
];
// Code's go on to years, as code lives for years
const AGE_UNITS: readonly TimeUnit[] = [
	{ seconds: SECONDS_IN_A_YEAR, letter: 'y' },
	{ seconds: SECONDS_IN_A_MONTH, letter: 'mo' },
	{ seconds: SECONDS_IN_A_WEEK, letter: 'w' },
	...SPOKEN_UNITS
];

// A time of day as a clock on the wall says it; what a wait is counted from is said to the second, as the wait is
const TO_THE_MINUTE: Intl.DateTimeFormatOptions = { hour: '2-digit', minute: '2-digit' };
const TO_THE_SECOND: Intl.DateTimeFormatOptions = { ...TO_THE_MINUTE, second: '2-digit' };
// A day as a calendar names it, its month in short words so no reader takes 10/11 for 11/10
const ON_THE_CALENDAR: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' };

// How many digits the seconds of a wait are said in, and what fills them out: "0:08"
const SECONDS_DIGITS = 2;
const NO_SECONDS = '0';

/** The whole seconds from a moment to now: none, for a moment a clock a little behind puts in the future. */
function wholeSecondsSince(at: number, now: number): number {
	return Math.max(0, Math.floor((now - at) / MILLISECONDS_IN_A_SECOND));
}

/** A span of whole seconds in whole units of the largest of these that fits it: "12s", "3m", "2h". */
function inWholeUnits(seconds: number, units: readonly TimeUnit[]): string {
	const unit = units.find((candidate) => seconds >= candidate.seconds) ?? SECONDS;
	return `${Math.floor(seconds / unit.seconds)}${unit.letter}`;
}

/**
 * How long ago a moment was, in whole units of the largest that fits:
 * "12s ago", "3m ago", "2h ago", "1d ago". A moment a clock a little behind
 * puts in the future was a moment ago.
 */
export function timeAgo(at: number, now: number): string {
	return `${inWholeUnits(wholeSecondsSince(at, now), SPOKEN_UNITS)} ago`;
}

/**
 * How old code a commit wrote is, in whole units of the largest that fits:
 * "3d", "2w", "1mo", "3y". What a clock a little behind puts in the future
 * was written a moment ago.
 */
export function ageOf(at: number, now: number): string {
	return inWholeUnits(wholeSecondsSince(at, now), AGE_UNITS);
}

/** The day a moment was on, as the reader's language names it, its month in a word: "Oct 10, 2026" in English. */
export function calendarDate(at: number): string {
	return new Date(at).toLocaleDateString([], ON_THE_CALENDAR);
}

/**
 * How long something has been waited for, as a stopwatch says it: the
 * minutes, then the seconds left over in two digits, "0:48", "3:05". The
 * minutes go on counting past an hour.
 */
export function timeWaited(since: number, now: number): string {
	const seconds = wholeSecondsSince(since, now);
	const minutes = Math.floor(seconds / SECONDS_IN_A_MINUTE);
	const secondsLeftOver = String(seconds % SECONDS_IN_A_MINUTE).padStart(SECONDS_DIGITS, NO_SECONDS);
	return `${minutes}:${secondsLeftOver}`;
}

/** The time of day a moment was, to the minute. */
export function clockTime(at: number): string {
	return new Date(at).toLocaleTimeString([], TO_THE_MINUTE);
}

/** The time of day a moment was, to the second. */
export function clockTimeToTheSecond(at: number): string {
	return new Date(at).toLocaleTimeString([], TO_THE_SECOND);
}
