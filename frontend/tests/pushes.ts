/** Pushes from the server, taken in by a review as its socket would hand them over. */
import { takePush } from '$lib/page/push-handling';
import type { Review } from '$lib/review/review.svelte';
import { threadOnTheWire } from '$lib/api/thread-wire';
import type {
	ChatPush,
	NamedFile,
	RoundUnderWay,
	SaidInPanel,
	ServerPush,
	TellingPosition,
	Thread,
	ThreadAsHanded
} from '$lib/types';
import { THIS_RUN } from './fake-socket';

/** A push that changes nothing a test reads. */
export const NO_WORK: ServerPush = { type: 'progress', work: null };

/** Where the n-th push of this run of the review stands in its telling. */
export function pushedAt(sequence: number): TellingPosition {
	return { instance: THIS_RUN, sequence };
}

/** Hand the review the next push the server tells, as its socket would. */
export function handOverNext(review: Review, push: ServerPush): void {
	const { heard } = review.telling;
	takePush(review, push, { ...heard, sequence: heard.sequence + 1 });
}

/** What the agent has of a thread, as the review says it: all of it, as the page holds it now, from the round it was written in. */
export function asHanded(thread: Thread): ThreadAsHanded {
	const { severity, raised_by, body, images, turns, resolved } = threadOnTheWire(thread);
	return { severity, opening: { author: raised_by, body, images }, turns, round: thread.round, resolved };
}

/** What the agent has of these threads once handed them, by thread, each as the page holds it now. */
export function handedOf(threads: readonly Thread[]): Record<string, ThreadAsHanded> {
	return Object.fromEntries(threads.map((thread) => [thread.id, asHanded(thread)]));
}

/** What the review pushes once it hands these threads to the agent, each as the page holds it now. */
export function handedPush(threads: readonly Thread[]): ServerPush {
	return { type: 'handed', handed: handedOf(threads) };
}

/** A file the agent names, as the review tells it: one its base does not hold, unless a test says it does. */
export function namedFile(path: string, given: Partial<NamedFile> = {}): NamedFile {
	return { path, held_by_base: false, ...given };
}

/** What the agent says in the panel, as the review holds it: under an id of its own, now, answering nothing unless told. */
export function agentWords(body: string, said: Partial<Omit<SaidInPanel, 'body'>> = {}): SaidInPanel {
	return {
		said_id: `answer-${body}`,
		message_id: null,
		author: 'author',
		body,
		at: Date.now(),
		images: [],
		threads: [],
		files: [],
		taken_back_at: null,
		round: null,
		...said
	};
}

/** What the agent says in the panel, as the review pushes it. */
export function chatPush(body: string, said: Partial<Omit<SaidInPanel, 'body'>> = {}): ChatPush {
	return { type: 'chat', said: agentWords(body, said) };
}

/** How the rounds stand, as the review pushes it whenever that moves: the one being written, and the one under way. */
export function roundPush(writing: number, underWay: RoundUnderWay | null): ServerPush {
	return { type: 'round', number: writing, under_way: underWay };
}

/** A round the reader sent, as the review pushes it said in the panel: its summary, and the threads that went. */
export function roundSaidPush(round: number, summary: string, threads: string[]): ChatPush {
	return {
		type: 'chat',
		said: {
			said_id: `round-${round}`,
			message_id: null,
			author: 'reader',
			body: summary,
			at: Date.now(),
			images: [],
			threads,
			files: [],
			taken_back_at: null,
			round
		}
	};
}
