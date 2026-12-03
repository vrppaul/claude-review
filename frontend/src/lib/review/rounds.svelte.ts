/**
 * Which round the review is in, and how far the agent is with the one sent.
 *
 * A round is sent without ending the review: the threads stay on screen, the
 * agent answers and changes what it changed, and the diff is taken again
 * underneath them. Rounds only go forward, and every side that knows one —
 * the server as the page opens, a push, the draft, a round just sent — moves
 * it forward the same way: a restarted server comes back believing it is
 * round one, and the page is then the only side that still knows better.
 *
 * Where the round sent stands — in the agent's queue, taken, worked
 * through — is the server's alone to say: the page takes it as told.
 */

import type { RoundUnderWay } from '$lib/types';

export class Rounds {
	#current: number;
	// The round sent last, until the agent has worked it through
	#underWay: RoundUnderWay | null;

	constructor(first: number, underWay: RoundUnderWay | null) {
		this.#current = $state(first);
		this.#underWay = $state.raw(underWay);
	}

	/** The round being written. */
	get current(): number {
		return this.#current;
	}

	/** The round sent last, until the agent has worked it through: when it was sent, and taken. */
	get underWay(): RoundUnderWay | null {
		return this.#underWay;
	}

	/** Move to a round somebody knows the review has reached; never back. */
	reach(round: number): void {
		this.#current = Math.max(this.#current, round);
	}

	/** Take how the rounds stand as the server tells it: the round it reached, never back, and the one under way. */
	learn(round: number, underWay: RoundUnderWay | null): void {
		this.reach(round);
		this.#underWay = underWay;
	}
}
