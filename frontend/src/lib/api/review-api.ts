/**
 * Every route the review's page asks of its server, one function each.
 *
 * Each names its route as the server's schema does, sends what that route
 * takes, answers what it answers — the compiler holds all three to the
 * schema — and throws an `ApiError` carrying the server's reason when it refuses.
 * What a failure means for the page is decided by whoever called.
 */

import { read, send, urlOf } from '$lib/api/request';
import type {
	AskRequest,
	BlameResponse,
	BlobLinesResponse,
	CancelRequest,
	ConversationResponse,
	DiffResponse,
	FeedbackIssue,
	FeedbackRequest,
	FileOfTakeResponse,
	FileWindowResponse,
	FollowRequest,
	FollowResponse,
	GuideChange,
	GuideState,
	ImageResponse,
	KeptGuide,
	KeptSettings,
	LineHistoryResponse,
	MessageRequest,
	NameResponse,
	NamesFoundResponse,
	NamesTouchedResponse,
	ReaderSettings,
	RetakeResponse,
	ReviewResponse,
	RuleChoice,
	RulesStanding,
	SettingsChange,
	StoryResponse,
	SubmitRequest,
	SubmitResponse,
	TakeFindings,
	ThreadsResponse,
	VersionsResponse
} from '$lib/types';
import type { Query } from '$lib/types/routes';

/** What the review is and where it stands: read as the page opens. */
export function readReview(): Promise<ReviewResponse> {
	return read('get', '/api/review', { doing: 'Could not open the review' });
}

/** What the review's rules found on the lines the take on screen added, as far as their reading has got. */
export function readFindings(): Promise<TakeFindings> {
	return read('get', '/api/findings', { doing: 'Could not read what the rules found in the change' });
}

/** Every rule the review's detectors run, and what each one's findings do for the reader now. */
export function readRules(): Promise<RulesStanding> {
	return read('get', '/api/rules', { doing: 'Could not read the review’s rules' });
}

/** Keep what the reader chose a rule's findings do, in every review: the rules as they then stand. */
export function chooseRule(rule: string, choice: RuleChoice): Promise<RulesStanding> {
	return read('put', '/api/rules', { body: { rule, choice }, doing: 'Could not keep the choice of the rule' });
}

/** Keep whether the reader chose a finding go with their next round, whatever its rule says. */
export function chooseFindingGoes(fingerprint: string, goes: boolean): Promise<void> {
	return send('put', '/api/findings/{fingerprint}/goes', {
		pathParameters: { fingerprint },
		body: { goes },
		doing: 'Could not keep your choice'
	});
}

/** Keep that the reader called a finding not useful in this review, or took that back. */
export function callFindingNotUseful(fingerprint: string, notUseful: boolean): Promise<void> {
	return send('put', '/api/findings/{fingerprint}/not-useful', {
		pathParameters: { fingerprint },
		body: { not_useful: notUseful },
		doing: 'Could not keep your choice'
	});
}

/** The threads the review holds: what a page that opens with no draft of the review takes in. */
export function readHeldThreads(): Promise<ThreadsResponse> {
	return read('get', '/api/threads', { doing: 'Could not read the threads of the review' });
}

/** What was said in the panel, as the review holds it: what a page draws as it opens, whatever its draft holds. */
export function readConversation(): Promise<ConversationResponse> {
	return read('get', '/api/conversation', { doing: 'Could not read what was said in the panel' });
}

/** The story the review holds, as the agent told it: none while it has told none. */
export function readStory(): Promise<StoryResponse> {
	return read('get', '/api/story', { doing: 'Could not read the story' });
}

/** Ask the agent for a story of the change: asked once, however many pages ask and however often. */
export function askForStory(): Promise<void> {
	return send('post', '/api/story/request', { doing: 'Could not ask for a story' });
}

/** Stop the story the reader asked for; with none awaited, nothing changes. */
export function stopStory(): Promise<void> {
	return send('post', '/api/story/cancel', { doing: 'Could not stop the story' });
}

/** Which diff is asked for: whose whitespace, and against which base. */
export interface DiffQuery {
	ignoreWhitespace: boolean;
	/** The key of the base, as the server named it; null for the review's own. */
	base: string | null;
}

/** Take the diff against a base, with whitespace counted or not. */
export function takeDiff(asked: DiffQuery): Promise<DiffResponse> {
	return read('get', '/api/diff', { query: routeQueryOf(asked), doing: 'Could not take the diff' });
}

/** The names the change touched in each file of the diff asked for alike, apart from the diff, which never waits on them. */
export function readNamesTouched(asked: DiffQuery): Promise<NamesTouchedResponse> {
	return read('get', '/api/names-touched', {
		query: routeQueryOf(asked),
		doing: 'Could not read the names the change touched'
	});
}

/**
 * The names outside the change that hold a text, with the change's own left out as the diff asked for alike reads
 * them.
 */
export function readNamesFound(asked: DiffQuery, text: string): Promise<NamesFoundResponse> {
	return read('get', '/api/names-found', {
		query: { ...routeQueryOf(asked), text },
		doing: 'Could not find the names outside the change'
	});
}

/** Have the review begin outlining every file of the take on screen, for the searches about to be typed. */
export function makeNamesReady(): Promise<void> {
	return send('post', '/api/names-found/ready', { doing: 'Could not make the names ready' });
}

/**
 * The query of a route that reads the diff one way, naming only what the reader changed: whitespace counts unless they
 * said otherwise.
 */
function routeQueryOf({ ignoreWhitespace, base }: DiffQuery): Query<'get', '/api/diff'> {
	const query: Query<'get', '/api/diff'> = { base };
	if (ignoreWhitespace) query.ignore_whitespace = true;
	return query;
}

/** Take the diff again, after the work a round asked for. */
export function retakeDiff(): Promise<RetakeResponse> {
	return read('post', '/api/retake', { doing: 'Could not take the diff again' });
}

/** What the working tree can be compared against. */
export function offeredVersions(): Promise<VersionsResponse> {
	return read('get', '/api/versions', { doing: 'Could not list what this can be compared against' });
}

/** Lines of a file a hunk left out, from `start` to `end`. */
export function readFileWindow(path: string, start: number, end: number): Promise<FileWindowResponse> {
	return read('get', '/api/file-window', { query: { path, start, end }, doing: `Could not read ${path}` });
}

/** Every line of one side of a file of a diff, by the id of the content the diff names it holds there. */
export function readBlobLines(blob: string): Promise<BlobLinesResponse> {
	return read('get', '/api/blob-lines', { query: { blob }, doing: 'Could not read a side of a file whole' });
}

/** A file of the take on screen whole, as the tree the take was written down as holds it. */
export function readFileOfTake(path: string): Promise<FileOfTakeResponse> {
	return read('get', '/api/file-of-take', { query: { path }, doing: `Could not read ${path}` });
}

/** Who changed each line of a file of the change last, as the review's base holds it. */
export function readBlame(path: string): Promise<BlameResponse> {
	return read('get', '/api/blame', { query: { path }, doing: `Could not say who changed ${path}` });
}

/** How some lines of a file of the change came to be, numbered as the review's base holds them: newest first. */
export function readLineHistory(path: string, first: number, last: number): Promise<LineHistoryResponse> {
	return read('get', '/api/line-history', {
		query: { path, first, last },
		doing: 'Could not read the history of these lines'
	});
}

/** A character of a file the reader points at: the file as the review names it, its side, the line, the column. */
export type PlaceInCode = Query<'get', '/api/name'>;

/** The word at a place in the code, and every place it stands as a name in the take on screen. */
export function readName(place: PlaceInCode): Promise<NameResponse> {
	return read('get', '/api/name', { query: place, doing: 'Could not look through the repository' });
}

/** Where each anchor now hangs on the review's diff, in the order asked. */
export function followAnchors(request: FollowRequest): Promise<FollowResponse> {
	return read('post', '/api/anchors/follow', { body: request, doing: 'Could not move the threads' });
}

/** Hand a question asked in a thread over to whoever is answering. */
export function askInThread(request: AskRequest): Promise<void> {
	return send('post', '/api/ask', { body: request, doing: 'Could not ask' });
}

/** Send what has been written: a round, or the end of the review. */
export function submitReview(request: SubmitRequest): Promise<SubmitResponse> {
	return read('post', '/api/submit', { body: request, doing: 'Could not send the review' });
}

/** End a review that was worked through in rounds. */
export function endReview(): Promise<void> {
	return send('post', '/api/end', { doing: 'Could not end the review' });
}

/** Send a message from the agent panel. */
export function sendMessage(request: MessageRequest): Promise<void> {
	return send('post', '/api/message', { body: request, doing: 'Could not send' });
}

/** Take back a message the agent has not answered yet. */
export function cancelMessage(request: CancelRequest): Promise<void> {
	return send('post', '/api/cancel', { body: request, doing: 'Could not take it back' });
}

/** Where the server hands a kept image back. */
export function imageUrl(imageId: string): string {
	return urlOf('/api/images/{image_id}', { pathParameters: { image_id: imageId } });
}

/** Keep an image on the server, the image itself as the body, and say what it is called. */
export function keepImage(image: Blob): Promise<ImageResponse> {
	return read('post', '/api/images', { body: image, doing: 'Could not attach the image' });
}

/** Let the server drop an image taken off before it was sent. */
export function discardImage(imageId: string): Promise<void> {
	return send('delete', '/api/images/{image_id}', {
		pathParameters: { image_id: imageId },
		doing: 'Could not drop the image'
	});
}

/** The reader's settings, and whether any were kept yet. */
export function readSettings(): Promise<KeptSettings> {
	return read('get', '/api/settings', { doing: 'Could not read the settings' });
}

/** Keep these choices for every later review, and say what the settings now are. */
export function keepSettings(changes: SettingsChange): Promise<ReaderSettings> {
	return read('put', '/api/settings', { body: changes, doing: 'Could not keep the settings' });
}

/** How far the reader has been shown around, and whether that was kept yet. */
export function readGuide(): Promise<KeptGuide> {
	return read('get', '/api/guide', { doing: 'Could not read what was shown' });
}

/** Keep how far the reader has been shown around, and say what is now kept. */
export function keepGuide(change: GuideChange): Promise<GuideState> {
	return read('put', '/api/guide', { body: change, doing: 'Could not remember what was shown' });
}

/** The issue the review writes of the reader's feedback, to the letter: nothing is sent anywhere by it. */
export function writeFeedbackIssue(feedback: FeedbackRequest): Promise<FeedbackIssue> {
	return read('post', '/api/feedback', { body: feedback, doing: 'Could not write the issue' });
}
