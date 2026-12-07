import type { components as HttpComponents } from './generated/http';
import type { components as SocketComponents } from './generated/socket';

/**
 * What the server sends and takes, generated from its own schemas by
 * `pnpm api:types`: one file for the routes, one for the session socket.
 * Named here once, so the rest of the browser imports a word rather than a
 * path into a generated file. What only the socket carries comes from
 * `socket.ts`; what the routes carry too comes from `http.ts`, the shape
 * being the same in both.
 */
type Schemas = HttpComponents['schemas'];
type SocketSchemas = SocketComponents['schemas'];

/** Which version of the file a line belongs to. Removed lines are "old". */
export type LineSide = Schemas['LineSide'];
/** How the reader means a comment to be taken. */
export type CommentSeverity = Schemas['CommentSeverity'];
export type FileStatus = Schemas['FileStatus'];
/**
 * Where the change under review is, one kind to each kind of review: a repository's change, with the
 * repository; or files or a conversation read once, called by the review's title.
 */
export type WhereTheChangeIs = Schemas['WhereTheChangeIs'];
/** What kind of review it is: the kind of where its change is. */
export type ReviewMode = WhereTheChangeIs['kind'];
/** Whether a diff reads down one column or across two. */
export type DiffLayout = Schemas['DiffLayout'];
/** How the review is coloured: as the system says, or always light or dark. */
export type Theme = Schemas['Theme'];
/** When a review's story is written: asked first, at once at a press on Story, or as each review opens. */
export type StoryWriting = Schemas['StoryWriting'];

/** How this reader reads a review, kept by the server for every review. */
export type ReaderSettings = Schemas['ReaderSettings'];
/** What the review remembers of having shown this reader around. */
export type GuideState = Schemas['GuideState'];

export type DiffLine = Schemas['DiffLine'];
export type DiffHunk = Schemas['DiffHunk'];
export type DiffFile = Schemas['DiffFile'];
/**
 * A file as a section of its lines draws it: its path, its hunks, whether a thread may hang on it, and why it
 * shows no lines. What became of it in a change is said by its header, and only of a file the change touched.
 */
export type FileToDraw = Omit<DiffFile, 'status' | 'old_path'>;
/** Why a file shows none of its lines: not text, or too large to read. */
export type Unshown = Schemas['Unshown'];
/** What the review is and where it stands, read as the page opens. */
export type ReviewResponse = Schemas['ReviewResponse'];
/** What the repository of the change under review had checked out: a branch, or a commit on none. */
export type Checkout = Schemas['Checkout'];
export type DiffResponse = Schemas['DiffResponse'];
/** The story the review holds, if the agent told one. */
export type StoryResponse = Schemas['StoryResponse'];
/** The reader asking the agent for a story: when they asked, when an agent took the request, whether they stopped it. */
export type StoryAsking = Schemas['StoryAsking'];
/** A story as the review holds it: as told, and the round it was told in. */
export type StoryHeld = Schemas['StoryHeld'];
/** A story on the change it is told of: each step with the piece of its file it shows, and what no step tells. */
export type ToldStory = Schemas['ToldStory'];
export type FollowedChapter = Schemas['FollowedChapter'];
/** The change drawn, as Mermaid writes one, and the chapter each part of the drawing leads to, by the part's name. */
export type Diagram = Schemas['Diagram'];
export type FollowedStep = Schemas['FollowedStep'];
/** What a story leaves out of one file: the piece of it no step tells, and how many of its lines changed. */
export type LeftOut = Schemas['LeftOut'];
/** The base a diff was taken against: its key, what the header says, and whether it is narrower than the review's own. */
export type ShownBase = Schemas['ShownBase'];
/** What the server takes — images, the lines one comment covers, the length of what is written — so the browser checks before sending; and the largest file it shows line by line. */
export type SendLimits = Schemas['SendLimits'];

/** Where a base came from, so a menu can group them. */
export type VersionKind = Schemas['VersionKind'];
/**
 * One base the working tree can be compared against: `label` is what a menu
 * row calls it, `phrase` what the header says while it is the one in force.
 */
export type ReviewVersion = Schemas['ReviewVersion'];

/**
 * What the agent has said about itself.
 *
 * None of it can be measured from this side, so every field is empty until
 * the agent reports, and the panel says when it last did.
 */
export type AgentStatus = Schemas['AgentStatus'];

/** A check the agent ran — tests, a linter — as the review holds it: how it ended, and whether the code moved on since. */
export type Check = Schemas['Check'];
/** A place a check failed, and whether the review's base holds its file. */
export type CheckFailure = Schemas['CheckFailure'];

/** The findings on the lines one take added, as the reader chose each rule's findings do, and how far their reading got. */
export type TakeFindings = Schemas['TakeFindings'];
/** What one rule found on a line the change added: the words it found, why, and whether it goes with the round by itself. */
export type Finding = Schemas['Finding'];
/** What a rule's findings do in every review: go with the reader's round by themselves, only show, or none show. */
export type RuleChoice = Schemas['RuleChoice'];
/** A rule the review's detectors run, and what its findings do for the reader now. */
export type RuleStanding = Schemas['RuleStanding'];
/** A detector of the review by the name the reader knows it by, and every rule it runs for one language as it stands now. */
export type SourceStanding = Schemas['SourceStanding'];
/** A language rules are written for by the name the reader knows it by, and each detector that runs rules for it. */
export type LanguageStanding = Schemas['LanguageStanding'];
/** Every rule the review's detectors run, by language in the order of their names, as each stands now. */
export type RulesStanding = Schemas['RulesStanding'];

/** Who wrote a turn: the reader, or whoever answers for the change. */
export type TurnAuthor = Schemas['TurnAuthor'];

export interface Turn {
	author: TurnAuthor;
	body: string;
	round: number;
	/** When it was said. Read in the thread, never sent with the review. */
	at?: number;
	/** Identity of this turn, so a question asked in it, and the answer, can name it. */
	id: string;
	/** Which question this answer belongs to. */
	answers?: string;
	/** Screenshots the reader pasted with it, by the id the server kept them under. */
	images: string[];
}

/** What is said in a thread after the comment that opened it, as it is written. */
export type NewTurn = Pick<Turn, 'author' | 'body' | 'images'>;

/**
 * Everything a thread can hang on; `$lib/anchors` names and finds each kind.
 * Held as the server writes it, quote and all; one sent back may leave the
 * quote out, and the server fills it in.
 */
export type Anchor = Schemas['Anchor-Output'];
/** What a thread can hang on. */
export type AnchorKind = Anchor['kind'];
/** Lines of one side of a file in the review's own diff. */
export type LineAnchor = Extract<Anchor, { kind: 'line' }>;
/** A block of the words of the story told of the change. */
export type StoryAnchor = Extract<Anchor, { kind: 'story' }>;
/**
 * A block of the story's words, by a place that stays when the story is told
 * again: one of the overview's lines by its name, an item by where it stands
 * in its list, what a chapter says of itself by the chapter's id, a step's
 * reason by the step's file and first line.
 */
export type StoryBlock = StoryAnchor['block'];
/** One of the overview's three lines. */
export type OverviewText = Schemas['OverviewText'];
/** One of the overview's lists. */
export type OverviewList = Schemas['OverviewList'];
/** What a chapter says of itself under its title. */
export type ChapterText = Schemas['ChapterText'];

/**
 * Where a line of a diff is: the side it belongs to, and its number there.
 * A removed line is on the old side; every other line is on the new one.
 */
export interface LinePlace {
	side: LineSide;
	number: number;
}

/** Lines of one side picked to comment on, and the line the comment field opens under. */
export interface PickedLines {
	side: LineSide;
	startLine: number;
	endLine: number;
	/** Where the drag ended, so the field opens beside the pointer rather than at the far end of a long range. */
	opensBelow: LinePlace;
}

/**
 * Where a comment is being written: on lines of a file, on a block of the
 * story's words, as a reply in a thread, or over something the reader said
 * in a thread — the comment that opened it, by the thread's own id, or a
 * reply, by its own.
 */
export type WrittenAt =
	| {
			kind: 'new';
			file: string;
			lines: PickedLines;
			/** What the lines said when they were picked: the comment quotes them, and a suggestion starts from them. */
			quote: string[];
	  }
	| {
			kind: 'story';
			block: StoryBlock;
			/** What the block said when the reader asked about it: the comment quotes it. */
			words: string;
	  }
	| { kind: 'reply'; thread: string }
	| { kind: 'edit'; thread: string; said: string };

/** A comment being written on lines of a file. */
export type WrittenOnLines = Extract<WrittenAt, { kind: 'new' }>;
/** A comment being written on a block of the story's words. */
export type WrittenOnTheStory = Extract<WrittenAt, { kind: 'story' }>;

/** A comment as the reader writes it, before it has an id and a place in time. */
export interface NewComment {
	anchor: Anchor;
	body: string;
	severity: CommentSeverity;
	images: string[];
}

/** A question handed over and not answered yet. */
export interface AwaitedQuestion {
	id: string;
	at: number;
}

/** A question the reader took back while it was waited on, and when. */
export interface TakenBackQuestion {
	id: string;
	at: number;
}

/**
 * A thread hanging on something the reader reads: what it says.
 *
 * The comment that opened it stays in `body`; everything said afterwards is
 * a turn. How the page reads it — folded, unread, waiting on an answer — is
 * not part of it, and is kept apart.
 */
export interface Thread {
	id: string;
	anchor: Anchor;
	severity: CommentSeverity;
	body: string;
	/** Screenshots pasted with the comment, by the id the server kept them under. */
	images: string[];
	turns: Turn[];
	/** Who opened it. The author may point at a line too. */
	raised_by: TurnAuthor;
	resolved: boolean;
	/** Which round it was written in, so a thread can show where one ended. */
	round: number;
	/**
	 * When it was written. Read in the thread, never sent with the review —
	 * so one taken in from what the review holds does not say.
	 */
	at?: number;
}

/**
 * A thread as the other side is told about it: what was said, not how it
 * was read. One shape wherever a thread travels — a round, a question, a
 * panel message, the review saying what it holds.
 */
export type ThreadDraft = Schemas['ThreadDraft-Input'];
/** A turn as it goes back: what was said, with the images as ids. */
export type TurnDraft = Schemas['TurnDraft'];
/**
 * A thread the review holds, as a page last said it — every field there:
 * what a page that opens with no draft of the review takes in.
 */
export type HeldThread = Schemas['ThreadDraft-Output'];
/** The threads the review holds, and what the agent has of each. */
export type ThreadsResponse = Schemas['ThreadsResponse'];
/**
 * What the agent has of a thread, as the review says it: how it was meant,
 * what opened it and each turn it was handed, words and all — which the page
 * holds in place of its own, and the reader rewrites no more.
 */
export type ThreadAsHanded = Schemas['ThreadAsHanded'];
/**
 * What the panel holds, as the review holds it: words, the reader's message
 * or the agent's, or a round the reader sent, under the id every page knows
 * it by — what a page opening draws, whatever its draft holds, and what a
 * push tells whenever it changes.
 */
export type HeldInPanel = Schemas['SaidInPanel'] | Schemas['RoundInPanel'];
export type SaidInPanel = Schemas['SaidInPanel'];
export type RoundInPanel = Schemas['RoundInPanel'];
/** How a round's time with the agent ended: answered, or passed over for a later round. */
type RoundEnd = Schemas['RoundEnd'];
/** What was said in the panel, oldest first. */
export type ConversationResponse = Schemas['ConversationResponse'];
export type SubmitRequest = Schemas['SubmitRequest'];
/**
 * A question asked in a thread. The whole thread goes, and the server
 * works out what is asked: the reader's last word, or the opening comment.
 */
export type AskRequest = Schemas['AskRequest'];
export type SubmitResponse = Schemas['SubmitResponse'];
export type MessageRequest = Schemas['MessageRequest'];
export type CancelRequest = Schemas['CancelRequest'];
/** Where each anchor asked about now hangs on the diff, in the order asked. */
export type FollowRequest = Schemas['FollowRequest'];
export type FollowResponse = Schemas['FollowResponse'];
export type FileWindowResponse = Schemas['FileWindowResponse'];
/** Every line of one side of a file of a diff, read by the id of what the file holds there. */
export type BlobLinesResponse = Schemas['BlobLinesResponse'];
/** A file of the take on screen whole, every line on its new side: one the change may not have touched. */
export type FileOfTakeResponse = Schemas['FileOfTakeResponse'];
/** Who changed each line of a file last, as the review's base holds it: its lines in runs by commit. */
export type BlameResponse = Schemas['BlameResponse'];
/** Lines of a file one after another that one commit changed last, numbered as the review's base holds them. */
export type BlameRun = Schemas['BlameRun'];
/** A commit as the reader is told of it: its whole id, who wrote it, when, and the line that sums it up. */
export type Commit = Schemas['Commit'];
/** How some lines of a file came to be, newest change first, and how many older ones were left out. */
export type LineHistoryResponse = Schemas['LineHistoryResponse'];
/** A commit that changed some lines, its message's body without trailers, and what it did to them. */
export type LinesChange = Schemas['LinesChange'];
/** The word at a place in the code, and every place it stands as a name: none where nothing in the code is called so. */
export type NameResponse = Schemas['NameResponse'];
/** One place a name stands: where, the line it is on, what it defines it as, and whether the change wrote the line. */
export type NamePlace = Schemas['NamePlace'];
/** The names the change touched, file by file in the order of the diff they were read of, and the take it is of. */
export type NamesTouchedResponse = Schemas['NamesTouchedResponse'];
/** The names the change touched in one file of it, by the file's path. */
export type FileNamesTouched = Schemas['FileNamesTouched'];
/** A name the change touched: what it is and became, where it is written and the lines it stands on, on its side. */
export type TouchedName = Schemas['TouchedName'];
/** What the change did to a name it touched. */
export type NameChange = Schemas['NameChange'];
/** The names outside the change that hold a text, the first listed and how many more, and the take they are of. */
export type NamesFoundResponse = Schemas['NamesFoundResponse'];
/** A name a file of the take defines at its top, and where it is written on the new side. */
export type NameDefined = Schemas['NameDefined'];
/** What a definition of a name defines, as the grammars tell them apart. */
export type DefinitionKind = Schemas['DefinitionKind'];
export type VersionsResponse = Schemas['VersionsResponse'];
/** The diff taken again: how many files, which round, and what changed since it began. */
export type RetakeResponse = Schemas['RetakeResponse'];
export type ImageResponse = Schemas['ImageResponse'];
/** Why the server refused a request: in words, or field by field. */
export type Refusal = Schemas['Refusal'];
/** One field a refused request had wrong: its place in what was sent, and why. */
export type FieldRefusal = Schemas['FieldRefusal'];
/** The reader's choices, and whether any were kept yet: the server's `KeptRecord[ReaderSettings]`. */
export type KeptSettings = Schemas['KeptRecord_ReaderSettings_'];
/** The choices being changed, and only those. */
export type SettingsChange = Schemas['SettingsChange'];
/** How far the reader has been shown around, and whether that was kept yet: `KeptRecord[GuideState]`. */
export type KeptGuide = Schemas['KeptRecord_GuideState_'];
export type GuideChange = Schemas['GuideChange'];
/** What a reader's feedback is: something wrong with claude-review, or something wanted of it. */
export type FeedbackKind = Schemas['FeedbackKind'];
/** What may go with the feedback's words, each a row the reader ticks or not. */
export type GoesWithIt = Schemas['GoesWithIt'];
/** What the reader wrote, what else may go with it, and what of that they left ticked to go. */
export type FeedbackRequest = Schemas['FeedbackRequest'];
/** What the reader was reading in as they wrote it: the view, the theme they saw and the window's size. */
export type FeedbackReading = Schemas['ReadingSent'];
/** The issue the review writes of it, to the letter, what each row sends, and the ways it can go. */
export type FeedbackIssue = Schemas['FeedbackIssueResponse'];
/** What the review says over its socket, on connecting and whenever its threads change. */
export type SessionHello = SocketSchemas['SessionHello'];
/** Where a page coming back had got to, named in the socket's address as it opens it. */
export type Resume = SocketSchemas['Resume'];
/**
 * What the server says down the socket: a welcome on every connection, then
 * each push in a delivery numbered across the run of the review.
 */
export type SessionMessage = SocketSchemas['SessionMessage'];
export type Welcome = SocketSchemas['Welcome'];
export type Delivery = SocketSchemas['Delivery'];
/** What the server pushes down the socket, told apart by `type`. */
export type ServerPush = SocketSchemas['ServerPush'];
export type PointPush = SocketSchemas['PointPush'];
export type DiffPush = SocketSchemas['DiffPush'];
export type ChatPush = SocketSchemas['ChatPush'];

/**
 * How far the review's telling has got, as a page holds it: which run of the
 * review, and the number of the last push it covers. Numbers start again
 * with each run, so they mean nothing without it.
 */
export interface TellingPosition {
	instance: string;
	sequence: number;
}

/** Which files changed since a round began, and which round that was. */
export type ChangesSince = Schemas['ChangesSince'];

/**
 * What the agent is doing right now, as the server last said it.
 *
 * Not a turn and not kept: the state of work in progress, replaced whenever
 * it changes. The server alone decides when it is over, and says so.
 */
export type AgentWork = Schemas['AgentWork'];
/**
 * A file the agent named, and whether the review's base holds it: where the change does not, the file is read
 * alone. A check's failure says the same of the file it is in.
 */
export type NamedFile = Schemas['NamedFile'];

/** What moving the threads onto a retaken diff did: how many followed their lines, how many lost them. */
export interface FollowOutcome {
	followed: number;
	outdated: number;
}

/** Who speaks in the panel. An event is the review itself saying so. */
export type PanelSpeaker = TurnAuthor | 'event';

/**
 * One turn of the panel conversation.
 *
 * The reader's turns keep the id the message was sent under, so an answer
 * that names it lands under the right one — several can be in flight, and
 * the reader goes on reading while the agent writes. The agent's keep the id
 * the review holds its words under, so a page that heard them and reads
 * them again as it opens draws them once.
 */
export type PanelTurn = WordsTurn | RoundTurn;

/** Words said in the panel: the reader's message, the agent's, or the review's own note. */
export interface WordsTurn extends PanelTurnBase {
	kind: 'said';
}

/** A round the reader sent, its summary the words. */
export interface RoundTurn extends PanelTurnBase {
	kind: 'round';
	round: number;
	/** The threads that went with it, by id. */
	threads: string[];
	/** How many of the rules' findings went with it. */
	findingCount: number;
	/** How its time with the agent ended, as the review says; while the agent has it, none. */
	ended?: RoundEnd;
}

/** What every turn of the panel holds, whichever kind it is. */
interface PanelTurnBase {
	id: string;
	author: PanelSpeaker;
	body: string;
	at: number;
	/** Threads this message pointed at, or that went with a round, by id. */
	threads?: string[];
	/** When an agent took the reader's message or round from its inbox. */
	takenAt?: number;
	/** Files worth opening at what was said. */
	files?: NamedFile[];
	/** Images the reader attached, by the id the server kept them under. */
	images?: string[];
	/** Which message an answer belongs to. */
	answers?: string;
	/** When the reader took it back before it was answered. */
	takenBackAt?: number;
	/** Kept only by this page's draft, from a review that holds it no more: no agent will answer it. */
	forgotten?: boolean;
}

/** What happened to a comment field, for whoever follows along. */
export interface CommentFieldEvent {
	type: 'opened' | 'added' | 'asked' | 'closed';
	/** Which field: one on lines, a reply in a thread, or an edit. */
	kind: WrittenAt['kind'];
}

/** The panel message being written: its words and the images pasted into it. */
export interface Composer {
	text: string;
	/** Ids the server kept the images under. */
	images: string[];
	/** Which of them were uploaded here, so a reload does not stop them being let go. */
	uploaded: string[];
}
