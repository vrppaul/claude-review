/**
 * Which of the rounds the reader sent the agent has still to answer, read
 * off the conversation: a round is with the agent from its send until
 * something said answers it, under its id, as a message is answered.
 */

import type { PanelTurn, RoundTurn } from '$lib/types';

/** Whether something said answers a turn of the reader's. */
export function isAnswered(asked: PanelTurn, turns: readonly PanelTurn[]): boolean {
	return turns.some((turn) => turn.answers === asked.id);
}

/** Whether a turn is a round the agent has still to answer. */
function isRoundWithAgent(turn: PanelTurn, turns: readonly PanelTurn[]): turn is RoundTurn {
	return turn.kind === 'round' && !isAnswered(turn, turns);
}

/** The rounds the agent has still to answer, oldest first: the one it works through, then those waiting for it. */
export function roundsWithAgent(turns: readonly PanelTurn[]): RoundTurn[] {
	return turns.filter((turn) => isRoundWithAgent(turn, turns));
}
