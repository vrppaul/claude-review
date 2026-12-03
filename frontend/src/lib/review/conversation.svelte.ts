/**
 * The conversation with the agent that is answering this review.
 *
 * A thread is about the lines it hangs on. This is about everything else — the plan, the
 * tests, a file nobody commented on — and it reaches the same agent: the
 * process driving `claude-review wait`, which wrote the change and has the
 * repository in front of it.
 *
 * Nothing typed here waits for a round. There is one button, because "add
 * to review" has no meaning outside a thread.
 */

import { threadsIn } from '$lib/anchors/mentions';
import { cancelMessage, sendMessage } from '$lib/api/review-api';
import { PanelComposer } from '$lib/review/panel-composer.svelte';
import type {
	Composer,
	HeldInPanel,
	PanelTurn,
	RoundInPanel,
	RoundTurn,
	SaidInPanel,
	Thread,
	WordsTurn
} from '$lib/types';
import { EVENT_ID_PREFIX, IdSequence, MESSAGE_ID_PREFIX } from '$lib/utils/ids';
import { threadOnTheWire } from '$lib/api/thread-wire';
import { messageOf } from '$lib/utils/errors';
import { AGENT, READER, THE_REVIEW } from '$lib/utils/speakers';

// Why a message handed over while another is on its way does not go
const ONE_AT_A_TIME = 'Another message is on its way to the agent: try again once it has gone.';

/** The agent's words as a turn: under what they answer, with their files and the threads they mention by token. */
function agentTurn(words: SaidInPanel, threads: Thread[]): WordsTurn {
	return {
		kind: 'said',
		id: words.said_id,
		author: AGENT,
		body: words.body,
		at: words.at,
		...(words.message_id === null ? {} : { answers: words.message_id }),
		files: words.files,
		// The threads its words mention by their tokens, as a message of the reader's points at them
		threads: threadsIn(words.body, threads).map((thread) => thread.id)
	};
}

/** Words the review holds as said, as the turn the page draws: the agent's, or a message of the reader's. */
function turnOfSaid(said: SaidInPanel, threads: Thread[]): WordsTurn {
	if (said.author === AGENT) return agentTurn(said, threads);
	return {
		kind: 'said',
		id: said.said_id,
		author: READER,
		body: said.body,
		at: said.at,
		threads: said.threads,
		images: said.images,
		...(said.taken_back_at === null ? {} : { takenBackAt: said.taken_back_at }),
		...(said.taken_at === null ? {} : { takenAt: said.taken_at })
	};
}

/** A round the reader sent, as their turn: its summary its words. */
function turnOfRound(sent: RoundInPanel): RoundTurn {
	return {
		kind: 'round',
		id: sent.said_id,
		author: READER,
		body: sent.summary,
		at: sent.at,
		threads: sent.threads,
		round: sent.number,
		...(sent.taken_at === null ? {} : { takenAt: sent.taken_at }),
		...(sent.ended === null ? {} : { ended: sent.ended })
	};
}

/** Whatever the review holds in the panel, as the turn the page draws. */
function turnOfHeld(held: HeldInPanel, threads: Thread[]): PanelTurn {
	switch (held.kind) {
		case 'said':
			return turnOfSaid(held, threads);
		case 'round':
			return turnOfRound(held);
	}
}

/**
 * What the panel opens on. What the review holds is drawn as it holds it —
 * it heard every part, from every window — and the draft adds only what the
 * review does not hold: the review's own notes, and what was said before it
 * last started. All of it in the order it came.
 */
function openingTurns(held: PanelTurn[], kept: PanelTurn[]): PanelTurn[] {
	const heldIds = new Set(held.map((turn) => turn.id));
	const keptOnly = kept.filter((turn) => !heldIds.has(turn.id)).map(asForgotten);
	return [...held, ...keptOnly].sort((earlier, later) => earlier.at - later.at);
}

/** A turn only the draft keeps: a round of it was sent to a review that holds it no more, so no agent has it. */
function asForgotten(turn: PanelTurn): PanelTurn {
	return isRoundWithAgent(turn) ? { ...turn, ended: 'forgotten' } : turn;
}

/** Whether a turn is a round the agent has still to answer. */
function isRoundWithAgent(turn: PanelTurn): turn is RoundTurn {
	return turn.kind === 'round' && turn.ended === undefined;
}

/** Whether a turn of the reader's waits on the agent: a round until the review says it ended, a message until answered. */
function awaitsAnswer(turn: PanelTurn, turns: PanelTurn[]): boolean {
	switch (turn.kind) {
		case 'round':
			return turn.ended === undefined;
		case 'said':
			return !turns.some((said) => said.answers === turn.id);
	}
}

/**
 * The reader's turn the agent has still to answer: a message, or a round.
 *
 * Only the last one: an older question answered out of order is the agent's
 * business, and two "working" lines in a conversation read as a fault.
 */
function workingOn(turns: PanelTurn[]): PanelTurn | undefined {
	const last = turns.findLast((turn) => turn.author === READER);
	if (!last || last.takenBackAt !== undefined) return undefined;
	return awaitsAnswer(last, turns) ? last : undefined;
}

/** Whoever says that the agent answered a round the reader sent, as it answers it while the page is open. */
export interface RoundsAnsweredNoted {
	noteRoundAnswered: (round: number) => void;
}

export class Conversation {
	/** The message being written. */
	readonly composer: PanelComposer;
	#turns: PanelTurn[];
	readonly #messageIds = new IdSequence(MESSAGE_ID_PREFIX);
	readonly #eventIds = new IdSequence(EVENT_ID_PREFIX);
	readonly #working: PanelTurn | undefined;
	readonly #roundsWithAgent: RoundTurn[];
	readonly #roundsAnswered: RoundsAnsweredNoted;
	// A message on its way: nothing more is sent until it is answered
	#sending = $state(false);
	// Why the last message did not go, until the next one is tried
	#failed = $state<string | null>(null);
	// The review's threads as they stand, which an answer may mention by their tokens
	readonly #threads: () => Thread[];

	/**
	 * @param kept what was said here in an unsent review of the same thing
	 * @param held what the review holds as said, from whatever window
	 * @param composer the message being written there
	 * @param threads the review's threads as they stand
	 * @param roundsAnswered whoever says that the agent answered a round
	 */
	constructor(
		kept: PanelTurn[],
		held: HeldInPanel[],
		composer: Composer,
		threads: () => Thread[],
		roundsAnswered: RoundsAnsweredNoted
	) {
		this.composer = new PanelComposer(composer);
		this.#threads = threads;
		this.#roundsAnswered = roundsAnswered;
		const threadsHeld = threads();
		const said = openingTurns(
			held.map((entry) => turnOfHeld(entry, threadsHeld)),
			kept
		);
		this.#turns = $state.raw(said);
		this.#working = $derived(workingOn(this.#turns));
		this.#roundsWithAgent = $derived(this.#turns.filter(isRoundWithAgent));
		// Past the highest id already handed out, here or in another window, so
		// an answer cannot land under a message that only shares its number
		const saidIds = said.map((turn) => turn.id);
		this.#messageIds.continuePast(saidIds);
		this.#eventIds.continuePast(saidIds);
	}

	get turns(): PanelTurn[] {
		return this.#turns;
	}

	/** The reader's turn the agent has still to answer, a message or a round, if any. */
	get working(): PanelTurn | undefined {
		return this.#working;
	}

	/** The oldest round the agent has still to answer, if any: the one it works through, or the first it will take. */
	get roundWithAgent(): RoundTurn | undefined {
		return this.#roundsWithAgent.at(0);
	}

	/** Whether a message is on its way. */
	get sending(): boolean {
		return this.#sending;
	}

	/** Why the last message did not go, if it did not. */
	get failed(): string | null {
		return this.#failed;
	}

	/**
	 * Send the message being written, and go on reading; whether it went.
	 *
	 * The threads travel with the message rather than only their ids: they
	 * are unsent work, held in this browser, and the server has never seen
	 * them. Images are the other way round: the server already keeps them,
	 * so only their ids go. One message is on its way at a time, whoever
	 * draws the panel meanwhile; a failure is said, not thrown, and the words
	 * stay in the field to send again.
	 */
	async send(threads: Thread[]): Promise<boolean> {
		if (this.#sending) return false;
		this.#failed = null;
		const written = this.composer.text;
		const images = [...this.composer.attachments.images];
		try {
			await this.#deliver(written.trim(), threads, images);
		} catch (error) {
			this.#failed = messageOf(error);
			return false;
		}
		this.composer.takeSent(written, images);
		return true;
	}

	/**
	 * Hand the agent words written elsewhere than the panel's field — a
	 * reader's feedback on the review itself — as a message of theirs, said
	 * in the panel and answered there. It throws where they did not go, for
	 * whoever handed them to say why.
	 */
	async hand(words: string): Promise<void> {
		await this.#deliver(words, [], []);
	}

	/**
	 * Say a message of the reader's in the panel and send it, one at a time; one that never reached the agent is
	 * taken off.
	 */
	async #deliver(body: string, threads: Thread[], images: string[]): Promise<void> {
		if (this.#sending) throw new Error(ONE_AT_A_TIME);
		this.#sending = true;
		const id = this.#messageIds.next();
		this.#say({
			kind: 'said',
			id,
			author: READER,
			body,
			at: Date.now(),
			threads: threads.map((thread) => thread.id),
			images
		});
		try {
			await sendMessage({ message_id: id, body, threads: threads.map(threadOnTheWire), images });
		} catch (error) {
			this.#turns = this.#turns.filter((turn) => turn.id !== id);
			throw error;
		} finally {
			this.#sending = false;
		}
	}

	/**
	 * Take something in the panel as the review now holds it — words said, a
	 * round sent, either taken by the agent or taken back — and say whether it
	 * was new. One the panel holds already, read as the page opened or said
	 * here, takes the review's place in place of its own. A round the agent
	 * had, now answered, is told to whoever says so.
	 */
	receive(held: HeldInPanel): boolean {
		const turn = turnOfHeld(held, this.#threads());
		const before = this.#turns.find((said) => said.id === turn.id);
		if (before === undefined) {
			this.#say(turn);
			return true;
		}
		if (isRoundWithAgent(before) && turn.kind === 'round' && turn.ended === 'answered')
			this.#roundsAnswered.noteRoundAnswered(turn.round);
		this.#turns = this.#turns.map((said) => (said.id === turn.id ? turn : said));
		return false;
	}

	/**
	 * Note something the review itself did, between what was said about it.
	 *
	 * A retaken diff is not a turn — nobody said it — but it happened in the
	 * middle of the conversation, and an answer written before it was written
	 * about different code.
	 */
	note(body: string, threads: string[] = []): void {
		this.#say({
			kind: 'said',
			id: this.#eventIds.next(),
			author: THE_REVIEW,
			body,
			at: Date.now(),
			threads
		});
	}

	/**
	 * Take a message back before it is answered, as a thread takes back its
	 * question: once the review has heard it, the panel waits for it no more.
	 *
	 * A request, not a kill: the agent is in another process and decides what
	 * to do about it. Where the review refuses — it never heard, or the answer
	 * crossed the request on its way — the agent is still on it, or done, and
	 * nothing is marked: the failure is said where the reader asked.
	 */
	async cancel(messageId: string): Promise<void> {
		await cancelMessage({ message_id: messageId });
		this.#markTakenBack(messageId, Date.now());
	}

	#say(turn: PanelTurn): void {
		this.#turns = [...this.#turns, turn];
	}

	#markTakenBack(messageId: string, takenBackAt: number): void {
		this.#turns = this.#turns.map((turn) => (turn.id === messageId ? { ...turn, takenBackAt } : turn));
	}
}
