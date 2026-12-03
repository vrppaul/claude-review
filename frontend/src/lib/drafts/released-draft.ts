/**
 * The draft releases up to 1.5 kept, one for every review on a port, its
 * threads kept as comments with how they were read inside them, and how it
 * is brought up to the oldest shape a review keeps under its own name, from
 * which the shapes bring it the rest of the way.
 *
 * A comment grew turns, a resolved mark, the lines it was written against,
 * the questions still waiting for an answer, and who raised it; what it
 * hangs on moved into an anchor of its own, and every turn carries an id a
 * question can name. Such a draft is brought up to date, never thrown away:
 * it is an hour of somebody's reading.
 */

import type { AwaitedQuestion, Composer, LineSide, Turn } from '$lib/types';
import {
	type Draft,
	emptyComposer,
	emptyFilesRead,
	type IssuedIds,
	type KeptAnchor,
	type PanelTurnBeforeNamedFiles,
	SHAPE_BEFORE_STANDING,
	type ThreadBeforeStanding,
	withBlame,
	withNamedFiles,
	withNewAnswers,
	withPanelKinds,
	withStanding
} from '$lib/drafts/draft-shapes';
import { COMMENT_ID_PREFIX, IdSequence, TURN_ID_PREFIX } from '$lib/utils/ids';
import { AGENT, READER } from '$lib/utils/speakers';

// The round every review begins in
const FIRST_ROUND = 1;

/** A thread as drafts kept it until how it was read moved out of it, always saying when it was written. */
interface ReadComment extends ThreadBeforeStanding {
	at: number;
	awaiting: AwaitedQuestion[];
	collapsed: boolean;
	unread: boolean;
}

/** A thread as drafts kept it before it hung on an anchor. */
interface FlatComment extends Omit<ReadComment, 'anchor'> {
	file: string;
	side: LineSide;
	start_line: number;
	end_line: number;
	// Missing from drafts written before quotes and outdated marks were kept
	quote?: string[];
	outdated?: boolean;
}

/** A turn as drafts kept it before every turn carried an id. */
type KeptTurn = Omit<Turn, 'id' | 'images'> & {
	id?: string;
	images?: string[];
};

/** Fields a thread grew after the first shape; one missing means the thread predates it. */
type GrownLater = 'images' | 'raised_by' | 'resolved' | 'awaiting' | 'collapsed' | 'unread' | 'round' | 'at';

/** A thread as a draft kept it, with any field it grew later possibly missing. */
type AsKept<Shape> = Omit<Shape, GrownLater | 'turns'> &
	Partial<Pick<ReadComment, GrownLater>> & { turns?: KeptTurn[] };

/** A thread in any shape before shape 10: on an anchor, or on lines alone. */
type KeptComment = AsKept<ReadComment> | AsKept<FlatComment>;

/** Something said in the panel, as a release kept it: whether the reader took it back, never when. */
type KeptPanelTurn = Omit<PanelTurnBeforeNamedFiles, 'takenBackAt'> & { cancelled?: boolean };

/**
 * A draft of a shape before 10, when threads were kept as comments with how
 * they were read inside them — one of shape 9 that kept no count of the ids
 * handed out included, since what it holds is all there is to count from.
 * One draft was kept for every review on a port, told apart by the title.
 */
interface ReleasedDraft {
	version?: number;
	/** What the review was of, so a draft is not restored onto a different one. */
	title: string;
	comments: KeptComment[];
	reviewBody?: string;
	// Before rounds were numbered a sent thread was only an id
	sent?: (string | [string, number])[];
	panel?: KeptPanelTurn[];
	composer?: Omit<Composer, 'uploaded'>;
	issued?: IssuedIds;
}

/** Whether what was read from storage is a draft a release kept, threads kept as comments. */
export function isReleasedDraft(value: unknown): value is ReleasedDraft {
	return (
		typeof value === 'object' &&
		value !== null &&
		'title' in value &&
		typeof value.title === 'string' &&
		'comments' in value &&
		Array.isArray(value.comments)
	);
}

/** A draft of the current shape, out of one a release kept, its threads as comments. */
export function upToDate(kept: ReleasedDraft): Draft {
	// A turn that came without an id gets one past every id the draft holds,
	// the way the review hands them out
	const turnIds = new IdSequence(TURN_ID_PREFIX);
	turnIds.continuePast(kept.comments.flatMap((comment) => comment.turns ?? []).map((turn) => turn.id));
	const comments = kept.comments.map((comment) => upToDateComment(comment, turnIds));
	// Which threads it had sent says only how far its rounds got: what the agent has is the review's to say
	const sent = Object.fromEntries(
		(kept.sent ?? []).map((entry) => (typeof entry === 'string' ? [entry, FIRST_ROUND] : entry))
	);
	// Where a comment kept count of the ids handed out, it is believed
	const issued = kept.issued ?? {
		comments: commentIdsPast(kept.comments),
		turns: turnIds.issued
	};
	const upgraded = withPanelKinds(
		withNewAnswers(
			withNamedFiles(
				withStanding({
					version: SHAPE_BEFORE_STANDING,
					threads: comments.map(threadOf),
					read: {
						folded: comments.filter((comment) => comment.collapsed).map(idOf),
						unread: comments.filter((comment) => comment.unread).map(idOf),
						awaiting: Object.fromEntries(
							comments.filter((comment) => comment.awaiting.length > 0).map((comment) => [comment.id, comment.awaiting])
						),
						// A question in a thread was never kept as taken back before
						takenBack: {}
					},
					// Nothing being written was kept until the fields were held by the review
					writing: [],
					reviewBody: kept.reviewBody ?? '',
					// The panel came after threads did; an older draft simply has nothing said
					panel: (kept.panel ?? []).map(upToDatePanelTurn),
					// The panel kept nothing half-written until it could hold images
					// A composer kept before it said what it uploaded: its images count as handed in
					composer: kept.composer ? { ...kept.composer, uploaded: [] } : emptyComposer(),
					issued,
					told: null,
					// Which files were read was never kept before
					files: emptyFilesRead(),
					round: roundReached(comments, sent)
				})
			)
		)
	);
	return withBlame(upgraded);
}

/**
 * Something said in the panel a release kept, saying when it was taken back.
 * One it kept as taken back is taken back at the moment it was said: no
 * release kept when, and a message is taken back while it is still waited on.
 */
function upToDatePanelTurn({ cancelled, ...turn }: KeptPanelTurn): PanelTurnBeforeNamedFiles {
	return cancelled ? { ...turn, takenBackAt: turn.at } : turn;
}

/**
 * The round a draft that never said so had reached: the latest any of its
 * threads was written in, or the one after the latest a thread of the
 * reader's went out in. A thread the agent raised is marked sent in the
 * round it arrived in, which says nothing of a round sent.
 */
function roundReached(comments: ReadComment[], sent: Record<string, number>): number {
	const written = comments.map((comment) => comment.round);
	const sentIn = comments
		.filter((comment) => comment.raised_by !== AGENT)
		.map((comment) => sent[comment.id])
		.filter((round) => round !== undefined);
	return Math.max(FIRST_ROUND, ...written, ...sentIn.map((round) => round + 1));
}

/**
 * How many comment ids a draft had handed out, before it kept count: the
 * ids it holds are all there is to go on.
 */
function commentIdsPast(comments: KeptComment[]): number {
	const commentIds = new IdSequence(COMMENT_ID_PREFIX);
	commentIds.continuePast(comments.map(idOf));
	return commentIds.issued;
}

function idOf(kept: { id: string }): string {
	return kept.id;
}

/** What a comment said, without how it was read. */
function threadOf(comment: ReadComment): ThreadBeforeStanding {
	return {
		id: comment.id,
		anchor: comment.anchor,
		severity: comment.severity,
		body: comment.body,
		images: comment.images,
		turns: comment.turns,
		raised_by: comment.raised_by,
		resolved: comment.resolved,
		round: comment.round,
		at: comment.at
	};
}

/** A comment of shape 9, whichever older shape it was kept in. */
function upToDateComment(kept: KeptComment, turnIds: IdSequence): ReadComment {
	return {
		id: kept.id,
		anchor: anchorOf(kept),
		severity: kept.severity,
		body: kept.body,
		// Comments were words alone until images could be pasted into them
		images: kept.images ?? [],
		turns: (kept.turns ?? []).map((turn) => ({
			...turn,
			id: turn.id ?? turnIds.next(),
			images: turn.images ?? []
		})),
		// Threads were all the reader's before the author could raise one
		raised_by: kept.raised_by ?? READER,
		resolved: kept.resolved ?? false,
		awaiting: kept.awaiting ?? [],
		collapsed: kept.collapsed ?? false,
		unread: kept.unread ?? false,
		round: kept.round ?? FIRST_ROUND,
		at: kept.at ?? 0
	};
}

/** What a kept thread hangs on, whether it kept an anchor or the lines alone. */
function anchorOf(kept: KeptComment): KeptAnchor {
	if ('anchor' in kept) return kept.anchor;
	return {
		kind: 'line',
		file: kept.file,
		side: kept.side,
		start_line: kept.start_line,
		end_line: kept.end_line,
		quote: kept.quote ?? [],
		outdated: kept.outdated ?? false
	};
}
