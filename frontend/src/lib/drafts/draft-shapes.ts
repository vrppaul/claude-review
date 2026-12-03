/**
 * What a draft kept under the review's own name looks like, in every shape
 * it has been kept in, and how an older one is brought up to the current
 * shape, a shape at a time.
 *
 * A draft kept so says how far the server's telling had got for it; it
 * keeps what was being written in the threads and not said yet, which
 * pasted images each field uploaded itself, which files were read and
 * folded away and which show who changed each line last, and the round
 * the review had reached; a thread on lines says how it stands there; a
 * file the agent named says whether the review's base holds it; a thread
 * unread says which of its answers are new; and each turn of the panel
 * says its kind. A draft a release kept is brought up to date — never
 * thrown away: it is an hour of somebody's reading. A shape no release
 * kept is not read.
 */

import type {
	Anchor,
	AwaitedQuestion,
	TakenBackQuestion,
	CommentSeverity,
	Composer,
	LineAnchor,
	NamedFile,
	PanelTurn,
	StoryAnchor,
	TellingPosition,
	Thread,
	WordsTurn,
	WrittenAt
} from '$lib/types';
import { READER } from '$lib/utils/speakers';

/** The shape drafts are kept in now. */
export const DRAFT_SHAPE = 28;
// The shape pages kept before the files read said on which the reader chose to see who changed each line last
const SHAPE_BEFORE_BLAME = 27;
// The shape pages kept before each turn of the panel said its kind: words, or a round sent
const SHAPE_BEFORE_PANEL_KINDS = 26;
// The shape pages kept before a thread unread said which of its answers are new
const SHAPE_BEFORE_NEW_ANSWERS = 25;
// The shape pages kept after 1.7.3, the last before each file the agent named said whether the review's base holds it
const SHAPE_BEFORE_NAMED_FILES = 24;
/** The shape releases 1.6.0 to 1.7.3 kept, the last before a thread on lines said how it stands. */
export const SHAPE_BEFORE_STANDING = 23;

/** How many ids of each kind the review has handed out. */
export interface IssuedIds {
	comments: number;
	turns: number;
}

/** How the page was reading the threads: folded, unread, waiting on an answer, and what was taken back. */
export interface ThreadsRead {
	folded: string[];
	/** Threads with something nobody has looked at, and which of their answers that is, by id. */
	unread: Record<string, readonly string[]>;
	/** Questions with the agent, oldest first, by the thread they were asked in. */
	awaiting: Record<string, AwaitedQuestion[]>;
	/** Questions the reader took back, and when, by the thread they were asked in. */
	takenBack: Record<string, TakenBackQuestion[]>;
}

/** A comment being written when the draft was kept: where, and what it held. */
export interface KeptField {
	at: WrittenAt;
	text: string;
	severity: CommentSeverity;
	images: string[];
	/** Which of the images the field uploaded itself: the only ones it may let the server drop. */
	uploaded: string[];
}

/** The threads as a draft keeps them: what they say, how they were read, and what was being written. */
export interface KeptThreads {
	threads: Thread[];
	read: ThreadsRead;
	/** Comments, replies and edits being written, not said yet. */
	writing: KeptField[];
	/** How many thread and turn ids have been handed out, deleted ones included. */
	issued: IssuedIds;
}

/** How far the reader has got through the files, by path: those marked read, and those folded away. */
export interface FilesRead {
	viewed: string[];
	folded: string[];
	/** Whether the reader chose to see who changed each line last, by path, where they chose for a file at all. */
	blame: Record<string, boolean>;
}

/** An unsent review, as it is kept between reloads. */
export interface Draft extends KeptThreads {
	version: typeof DRAFT_SHAPE;
	reviewBody: string;
	/** What was said in the agent panel, which outlives a reload like the rest. */
	panel: PanelTurn[];
	/** What is being written in the panel, not yet sent. */
	composer: Composer;
	/**
	 * The last push the draft heard; none when nobody can tell. What each push
	 * up to it adds is in the draft — not the threads a retake moves, which
	 * follow a moment after its push is heard, and which a review opened from
	 * the draft follows again.
	 */
	told: TellingPosition | null;
	/** Which files the reader had read and folded away, which a reload used to undo. */
	files: FilesRead;
	/**
	 * The round the review had reached: a server restarted mid-review comes
	 * back believing it is round one, and the page is the only side that
	 * still knows better.
	 */
	round: number;
}

/** Lines of a file a thread hung on as drafts kept them before they said how they stand: outdated or not. */
type KeptLineAnchor = Omit<LineAnchor, 'standing'> & { outdated: boolean };

/** What a thread hung on as drafts kept it before lines said how they stand. */
export type KeptAnchor = KeptLineAnchor | StoryAnchor;

/** A thread as drafts kept it before lines said how they stand. */
export type ThreadBeforeStanding = Omit<Thread, 'anchor'> & { anchor: KeptAnchor };

/** Something said in the panel as drafts kept it before each turn said its kind: words, all of them. */
type PanelTurnBeforeKinds = Omit<WordsTurn, 'kind'>;

/** A draft of the shape pages kept before the files read said where the reader chose to see blame. */
interface DraftBeforeBlame extends Omit<Draft, 'version' | 'files'> {
	version: typeof SHAPE_BEFORE_BLAME;
	files: Omit<FilesRead, 'blame'>;
}

/** A draft of the shape pages kept before each turn of the panel said its kind. */
interface DraftBeforePanelKinds extends Omit<DraftBeforeBlame, 'version' | 'panel'> {
	version: typeof SHAPE_BEFORE_PANEL_KINDS;
	panel: PanelTurnBeforeKinds[];
}

/** Something said in the panel as drafts kept it before each file the agent named said whether the base holds it. */
export type PanelTurnBeforeNamedFiles = Omit<PanelTurnBeforeKinds, 'files'> & { files?: string[] };

/** How the page was reading the threads before a thread unread said which of its answers are new. */
type ThreadsReadBeforeNewAnswers = Omit<ThreadsRead, 'unread'> & { unread: string[] };

/** A draft of the shape pages kept before a thread unread said which of its answers are new. */
interface DraftBeforeNewAnswers extends Omit<DraftBeforePanelKinds, 'version' | 'read'> {
	version: typeof SHAPE_BEFORE_NEW_ANSWERS;
	read: ThreadsReadBeforeNewAnswers;
}

/** A draft of the shape pages kept after 1.7.3, each file the agent named kept by its path alone. */
interface DraftBeforeNamedFiles extends Omit<DraftBeforeNewAnswers, 'version' | 'panel'> {
	version: typeof SHAPE_BEFORE_NAMED_FILES;
	panel: PanelTurnBeforeNamedFiles[];
}

/** A draft of the shape the last releases kept, every thread on lines saying only whether it was outdated. */
interface DraftBeforeStanding extends Omit<DraftBeforeNamedFiles, 'version' | 'threads'> {
	version: typeof SHAPE_BEFORE_STANDING;
	threads: ThreadBeforeStanding[];
}

/** Whether what was read from storage is a draft of this shape, its threads kept as threads. */
function isDraftOfShape(value: unknown, shape: number): boolean {
	return (
		typeof value === 'object' &&
		value !== null &&
		'version' in value &&
		value.version === shape &&
		'threads' in value &&
		Array.isArray(value.threads)
	);
}

/** Whether what was read from storage is a draft of the current shape. */
export function isCurrentDraft(value: unknown): value is Draft {
	return isDraftOfShape(value, DRAFT_SHAPE);
}

/** Whether what was read from storage is a draft of the shape pages kept after 1.7.3. */
export function isDraftBeforeNamedFiles(value: unknown): value is DraftBeforeNamedFiles {
	return isDraftOfShape(value, SHAPE_BEFORE_NAMED_FILES);
}

/**
 * Whether what was read from storage is a draft of the shape the last
 * releases kept. Threads kept as threads in any other shape were never
 * released.
 */
export function isDraftBeforeStanding(value: unknown): value is DraftBeforeStanding {
	return isDraftOfShape(value, SHAPE_BEFORE_STANDING);
}

/** Whether what was read from storage is a draft of the shape pages kept before a thread unread named its new answers. */
export function isDraftBeforeNewAnswers(value: unknown): value is DraftBeforeNewAnswers {
	return isDraftOfShape(value, SHAPE_BEFORE_NEW_ANSWERS);
}

/** Whether what was read from storage is a draft of the shape pages kept before the files read said where blame shows. */
export function isDraftBeforeBlame(value: unknown): value is DraftBeforeBlame {
	return isDraftOfShape(value, SHAPE_BEFORE_BLAME);
}

/** Whether what was read from storage is a draft of the shape pages kept before each panel turn said its kind. */
export function isDraftBeforePanelKinds(value: unknown): value is DraftBeforePanelKinds {
	return isDraftOfShape(value, SHAPE_BEFORE_PANEL_KINDS);
}

/** A draft of the current shape, out of one kept before the files read said where blame shows: it showed nowhere. */
export function withBlame(kept: DraftBeforeBlame): Draft {
	return { ...kept, version: DRAFT_SHAPE, files: { ...kept.files, blame: {} } };
}

/** A draft of the shape kept before the files read said where blame shows, out of one before each panel turn said its
 * kind: every one was words. */
export function withPanelKinds(kept: DraftBeforePanelKinds): DraftBeforeBlame {
	return { ...kept, version: SHAPE_BEFORE_BLAME, panel: kept.panel.map((turn) => ({ ...turn, kind: 'said' })) };
}

/** A draft of the shape kept before each panel turn said its kind, out of one before an unread named its new answers. */
export function withNewAnswers(kept: DraftBeforeNewAnswers): DraftBeforePanelKinds {
	const unread = new Set(kept.read.unread);
	const named = kept.threads
		.filter((thread) => unread.has(thread.id))
		.map((thread) => [thread.id, answersAfterTheReader(thread)] as const);
	return { ...kept, version: SHAPE_BEFORE_PANEL_KINDS, read: { ...kept.read, unread: Object.fromEntries(named) } };
}

/** What made a thread unread: the agent's turns after the reader's last, or all of them where the reader said none. */
function answersAfterTheReader(thread: Thread): string[] {
	const readersLast = thread.turns.findLastIndex((turn) => turn.author === READER);
	return thread.turns.slice(readersLast + 1).map((turn) => turn.id);
}

/** A draft of the shape kept before a thread unread named its new answers, out of one pages kept after 1.7.3. */
export function withNamedFiles(kept: DraftBeforeNamedFiles): DraftBeforeNewAnswers {
	return { ...kept, version: SHAPE_BEFORE_NEW_ANSWERS, panel: kept.panel.map(panelTurnNamingFiles) };
}

/** Something said in the panel, each file the agent named in it held by no base. */
function panelTurnNamingFiles({ files, ...turn }: PanelTurnBeforeNamedFiles): PanelTurnBeforeKinds {
	return files === undefined ? turn : { ...turn, files: files.map(heldByNoBase) };
}

/**
 * A file the agent named as a draft kept it before the review said whether
 * its base holds one: held by none, since nobody said, so it leads where the
 * change holds it, or nowhere, as it did when it was kept.
 */
function heldByNoBase(path: string): NamedFile {
	return { path, held_by_base: false };
}

/** A draft of the shape pages kept after 1.7.3, out of one the last releases kept: every thread on lines says how it stands. */
export function withStanding(kept: DraftBeforeStanding): DraftBeforeNamedFiles {
	return {
		...kept,
		version: SHAPE_BEFORE_NAMED_FILES,
		threads: kept.threads.map((thread) => ({ ...thread, anchor: anchorStanding(thread.anchor) }))
	};
}

/**
 * What a kept thread hangs on, saying how it stands. Lines kept outdated
 * are read as gone from their file: the draft cannot tell whether the file
 * went too, and following the threads as the review opens finds out.
 */
function anchorStanding(kept: KeptAnchor): Anchor {
	if (kept.kind === 'story') return kept;
	const { outdated, ...lines } = kept;
	return { ...lines, standing: outdated ? 'lines_gone' : 'on_its_lines' };
}

/** The panel's composer with nothing written in it. */
export function emptyComposer(): Composer {
	return { text: '', images: [], uploaded: [] };
}

/** The draft of a review nothing has been written in yet, in the round it is in. */
export function emptyDraft(round: number): Draft {
	return {
		version: DRAFT_SHAPE,
		threads: [],
		read: { folded: [], unread: {}, awaiting: {}, takenBack: {} },
		writing: [],
		reviewBody: '',
		panel: [],
		composer: emptyComposer(),
		issued: { comments: 0, turns: 0 },
		told: null,
		files: emptyFilesRead(),
		round
	};
}

/** How far a reader who has read nothing has got through the files. */
export function emptyFilesRead(): FilesRead {
	return { viewed: [], folded: [], blame: {} };
}
