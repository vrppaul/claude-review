/**
 * One review, opened: what it is, the diff on screen, the threads written
 * on it, the conversation beside it, and the reader's way of reading it.
 *
 * Built only once the review is known and its first diff has arrived, so
 * nothing in it has a "not loaded yet" to be asked about. Each part owns its
 * own state; what spans parts — whitespace retaking the diff, a retake
 * narrowing to what changed — is done here.
 */

import { Guide } from '$lib/guide/guide.svelte';
import type { PageLayout } from '$lib/reader/page-layout.svelte';
import type { PageTheme } from '$lib/reader/page-theme.svelte';
import type { ReplySound } from '$lib/reader/reply-sound';
import type { Settings } from '$lib/reader/settings.svelte';
import { WITHOUT_ASKING, writesWithoutAsking } from '$lib/reader/story-writing';
import { Answerer } from '$lib/review/answerer.svelte';
import { Checks } from '$lib/review/checks.svelte';
import { Clock } from '$lib/review/clock.svelte';
import { CommentFields } from '$lib/review/comment-fields';
import { Conversation } from '$lib/review/conversation.svelte';
import { DraftNotices } from '$lib/review/draft-notices.svelte';
import { Feedback } from '$lib/review/feedback.svelte';
import { FileSections } from '$lib/dom/file-sections';
import { Jumps } from '$lib/dom/jump';
import { ReadingParts } from '$lib/dom/reading-parts';
import { LastRetake } from '$lib/review/last-retake.svelte';
import { diffNotTakenNote, introductionNotKeptNote } from '$lib/review/panel-notes';
import { ReadingProgress } from '$lib/review/reading-progress.svelte';
import { FileAloneReading } from '$lib/review/file-alone-reading.svelte';
import { FilesReading } from '$lib/review/reading-view';
import { ReadingViews } from '$lib/review/reading-views.svelte';
import { ReviewDiff } from '$lib/review/review-diff.svelte';
import { READS_NAMES } from '$lib/review/reads-names';
import { TouchedNames } from '$lib/review/touched-names.svelte';
import { ReviewStory } from '$lib/review/review-story.svelte';
import type { StepListed } from '$lib/review/story-contents';
import { StoryReading } from '$lib/review/story-reading';
import { isAskedFor } from '$lib/review/story-wait';
import { Rounds } from '$lib/review/rounds.svelte';
import { ServerLink } from '$lib/review/server-link.svelte';
import { Submission } from '$lib/review/submission.svelte';
import { Telling } from '$lib/review/telling.svelte';
import { type NamePointing, namePointingIn } from '$lib/review/names-in-the-code.svelte';
import { Navigator } from '$lib/review/navigator';
import { Threads } from '$lib/review/threads.svelte';
import { WayBack } from '$lib/review/way-back.svelte';
import { WayIntoStory } from '$lib/review/way-into-story.svelte';
import type {
	ChangesSince,
	DiffResponse,
	FollowOutcome,
	ReviewMode,
	ReviewResponse,
	SaidInPanel,
	SendLimits,
	SessionHello,
	StoryHeld,
	ThreadsResponse,
	WhereTheChangeIs
} from '$lib/types';
import { DRAFT_SHAPE, type Draft, emptyDraft } from '$lib/drafts/draft-shapes';
import { diffCharacters, threadCharacters, tokensOf } from '$lib/review/weight';

/**
 * What a review opens on: what the server says it is, its first diff, any
 * unsent draft, and the threads and the panel's conversation it holds.
 */
export interface Opening {
	facts: ReviewResponse;
	firstDiff: DiffResponse;
	draft: Draft | null;
	/** Whether a draft this browser kept could not be read, and was set aside rather than opened from. */
	draftSetAside: boolean;
	/** What the review holds of its threads, and what the agent has of each: taken in only with no draft to open from. */
	held: ThreadsResponse;
	/** What the review holds as said in the panel: drawn whatever the draft holds, which adds what it does not. */
	said: SaidInPanel[];
	/** The story the review holds, if the agent told one. */
	story: StoryHeld | null;
}

/** Whoever carries what the page holds to the server. */
export interface Greeter {
	greet: (hello: SessionHello) => void;
}

/** What belongs to the reader rather than to the review, and outlives it. */
export interface ReaderParts {
	settings: Settings;
	layout: PageLayout;
	sound: ReplySound;
	theme: PageTheme;
}

export class Review {
	/** What is under review — which repository, and against what. */
	readonly title: string;
	/** Where the change is: in its repository, or in the files or the conversation read, called by the title. */
	readonly where: WhereTheChangeIs;
	/** What makes it the same review whenever it is opened: its draft is kept under it. */
	readonly identity: string;
	/** What the server takes: pasted images, and the lines one comment covers. */
	readonly limits: SendLimits;

	readonly settings: Settings;
	readonly layout: PageLayout;
	readonly sound: ReplySound;
	/** The theme the page carries, which the tab's icon is painted in. */
	readonly theme: PageTheme;

	readonly rounds: Rounds;
	/** Whether the review still runs for this page, and how it ended once it has. */
	readonly link = new ServerLink();
	/** How far the server's telling has got for this page. */
	readonly telling: Telling;
	readonly answerer: Answerer;
	readonly checks: Checks;
	readonly diff: ReviewDiff;
	/** The names the change touched in each file of the diff on screen, once read. */
	readonly names: TouchedNames;
	/** How far the reader has got through the files. */
	readonly reading: ReadingProgress;
	readonly lastRetake = new LastRetake();
	readonly threads: Threads;
	readonly submission: Submission;
	readonly conversation: Conversation;
	/** The story the agent told of the change, if it told one. */
	readonly story: ReviewStory;
	readonly guide: Guide;
	/** The reader's feedback on claude-review itself, written in the guide's corner. */
	readonly feedback: Feedback;
	// Where the page is taking the reader: one jump at a time, whether to a section or to a part of the story
	readonly #jumps = new Jumps();
	readonly sections = new FileSections(this.#jumps);
	/** How names in the code are pointed at to look them up, wherever it is drawn: none where the gesture is not offered. */
	readonly namePointing: NamePointing | null;
	/** The parts of the story on the page — its overview, each chapter, what it leaves out — and which is being read. */
	readonly parts = new ReadingParts(this.#jumps);
	/** The ways the review is read — file by file, a file it did not touch alone, or as its story — and which is on screen. */
	readonly views: ReadingViews;
	/** The reader asking to read the review as its story. */
	readonly wayIntoStory: WayIntoStory;
	readonly navigator: Navigator;
	/** The places the reader left as the page took them to a line, which Back takes them to; written by the navigator. */
	readonly wayBack: WayBack;
	readonly commentFields = new CommentFields();
	/** The time now, for whatever says how long ago something was. */
	readonly clock = new Clock();

	/** What the reader is told of the draft it opened from. */
	readonly draftNotices: DraftNotices;
	// What handing the diff on screen over costs, in characters: counted once
	// a diff, not again whenever a thread changes
	readonly #diffCharacters: number;
	// What handing this review over costs, as far as this side can tell
	readonly #weight: number;
	// What the page tells the server it holds: the round it has reached, and
	// the threads, which are unsent work and live only here
	readonly #hello: SessionHello;
	// The unsent review as a draft keeps it; none once the review is over
	readonly #draft: Draft | null;
	// What is being taken in of the review as it now stands — a retake, a story told — so the next waits for it
	#takingIn: Promise<unknown> = Promise.resolve();

	constructor({ facts, firstDiff, draft, draftSetAside, held, said, story }: Opening, reader: ReaderParts) {
		this.title = facts.title;
		this.where = facts.where;
		this.identity = facts.identity;
		this.limits = facts.limits;
		this.namePointing = namePointingIn(facts.where.kind);
		this.settings = reader.settings;
		this.layout = reader.layout;
		this.sound = reader.sound;
		this.theme = reader.theme;

		// What the review picks up: the draft it opened from, or nothing yet
		const kept = draft ?? emptyDraft(facts.round);
		// A server restarted mid-review that lost what it kept comes back at round one: the draft knows better
		this.rounds = new Rounds(facts.round, facts.round_under_way);
		this.rounds.reach(kept.round);
		this.telling = new Telling({ instance: facts.instance, sequence: facts.sequence }, kept.told);
		this.answerer = new Answerer(facts.answerer_attached, facts.agent, facts.work);
		this.checks = new Checks(facts.checks);
		this.diff = new ReviewDiff(firstDiff, () => this.settings.current.ignore_whitespace);
		this.names = new TouchedNames(facts.where.kind, this.diff);
		this.reading = new ReadingProgress(kept.files);
		this.threads = new Threads(this.rounds, kept, this.commentFields);
		// A page with no draft — another browser, a private window — would
		// otherwise say it holds no threads, and the review would forget them
		if (draft === null) this.threads.adopt(held.threads);
		// What the agent has of each is the review's word, whatever the draft held
		this.threads.agentHas(held.handed);
		this.submission = new Submission(this.threads, this.rounds, this.answerer, this.link, kept.reviewBody);
		this.conversation = new Conversation(kept.panel, said, kept.composer, () => this.threads.all);
		this.story = new ReviewStory({
			canBeTold: facts.takes_a_story,
			held: story,
			asking: facts.story_asking,
			takeOnScreen: () => this.diff.takeOnScreen,
			agentAttached: () => this.answerer.attached,
			sayInPanel: (words) => this.conversation.note(words)
		});
		this.guide = new Guide({
			answerer: this.answerer,
			comments: this.threads.writing,
			release: facts.release,
			takesAStory: facts.takes_a_story,
			readsNames: READS_NAMES[facts.where.kind],
			storyOffered: () => this.storyOffered,
			notKept: (way, error) => this.conversation.note(introductionNotKeptNote(way, error))
		});
		this.views = new ReadingViews(
			{
				files: new FilesReading(this.diff, this.threads, this.reading, this.sections, this.limits.max_window_lines),
				story: new StoryReading(this.story, this.threads, this.sections, this.parts),
				'file-alone': new FileAloneReading(this.diff, this.threads, this.sections)
			},
			this.layout.readingView,
			this.story.canBeTold && this.storyViewOpens,
			this.diff,
			this.guide
		);
		this.feedback = new Feedback({
			reading: () => ({
				view: this.views.onScreen.readAs,
				theme: this.theme.resolved,
				window_width: window.innerWidth,
				window_height: window.innerHeight
			}),
			handToAgent: (words) => this.conversation.hand(words)
		});
		this.wayIntoStory = new WayIntoStory(this.views, this.guide, {
			viewOpens: () => this.storyViewOpens,
			askedFirst: () => !writesWithoutAsking(this.settings.current.story_writing),
			// Asked for, the server keeps it told through the rounds and says how the asking stands
			writeStory: () => this.story.askFor(),
			writeStoriesWithoutAsking: () => this.settings.change({ story_writing: WITHOUT_ASKING })
		});
		this.wayBack = new WayBack(this.diff);
		this.navigator = new Navigator(this.threads, this.sections, this.views, this.wayBack);
		// What the draft kept that had not gone out: the header's "unsent" counts the same
		this.draftNotices = new DraftNotices(draft === null ? 0 : this.threads.unsent.length, draftSetAside);
		this.#diffCharacters = $derived(diffCharacters(this.diff.files));
		this.#weight = $derived(tokensOf(this.#diffCharacters + threadCharacters(this.threads.all)));
		this.#hello = $derived({
			round: this.rounds.current,
			threads: this.threads.onTheWire
		});
		// A review stopped under the reader keeps its draft for when it is opened again
		this.#draft = $derived(this.link.ending === 'finished' ? null : this.#snapshot());
		if (this.answerer.attached) this.layout.agentPanel.offer();
	}

	/** What kind of review it is: the kind of where its change is. */
	get mode(): ReviewMode {
		return this.where.kind;
	}

	/** The unsent review as a draft keeps it; none once the review is over. */
	get draft(): Draft | null {
		return this.#draft;
	}

	/**
	 * Take in where the review stands, as the server says now: after a gap in
	 * what it pushed, the facts the pushes kept up to date are read again.
	 */
	learn(facts: ReviewResponse): void {
		this.rounds.learn(facts.round, facts.round_under_way);
		this.noteAnswerer(facts.answerer_attached);
		this.answerer.report(facts.agent);
		this.answerer.showWork(facts.work);
		this.checks.take(facts.checks);
		this.story.learnAsking(facts.story_asking);
	}

	/** An agent turned up, or went quiet long enough to count as gone; one that turns up is offered the panel. */
	noteAnswerer(attached: boolean): void {
		this.answerer.setAttached(attached);
		if (attached) this.layout.agentPanel.offer();
	}

	/** Whether a question asked in a thread reaches anybody now: an agent is there, and the review is reached. */
	get canAsk(): boolean {
		return this.answerer.attached && this.link.connected;
	}

	/**
	 * The step of the story being read, as its chapter lists it: the one
	 * whose section is at the top of the reading area. None while that
	 * section is no step's, or no section is there at all.
	 */
	get stepBeingRead(): StepListed | null {
		return this.story.contents.stepAt(this.sections.sectionInView);
	}

	/**
	 * The parts of the story above the one being read: how far down it the
	 * reader has scrolled. Scrolling back up takes them back, and nothing of
	 * it is kept. None while no part is being read.
	 */
	get partsScrolledPast(): ReadonlySet<string> {
		return this.story.contents.partsAbove(this.parts.beingRead);
	}

	/** What handing this review over costs, in tokens, as far as this side can tell. */
	get weight(): number {
		return this.#weight;
	}

	/**
	 * Keep the server told what this page holds, for as long as it is open:
	 * an agent that attaches later has no other way to learn the threads
	 * exist, and a restarted server knows only round one. Returns how to stop.
	 */
	tellServerThrough(connection: Greeter): () => void {
		return $effect.root(() => {
			$effect(() => connection.greet(this.#hello));
		});
	}

	/**
	 * Retake the diff with whitespace counted or not.
	 *
	 * Only git can answer this: which hunks vanish once whitespace stops
	 * counting is not something the browser can work out from what it has.
	 */
	async setIgnoreWhitespace(next: boolean): Promise<void> {
		await this.settings.change({ ignore_whitespace: next });
		await this.#takeDiffAgain();
	}

	/**
	 * Take in the reader's settings again, as another tab may have changed
	 * them: the diff is taken again where whether whitespace counts changed.
	 * Whether a story is asked for is the server's to decide, and it tells
	 * this page how the asking stands. Settings that cannot be read leave
	 * the review as it was.
	 */
	async readSettingsAgain(): Promise<void> {
		const whitespaceIgnored = this.settings.current.ignore_whitespace;
		try {
			await this.settings.readAgain();
		} catch {
			// A server that cannot say leaves this tab reading as it was
			return;
		}
		if (this.settings.current.ignore_whitespace !== whitespaceIgnored) await this.#takeDiffAgain();
	}

	/**
	 * Whether the story view opens as it is: a story is held, told by an
	 * agent and so paid for, or one was asked for — here, from another page
	 * of this review, or by the review as it opened — and is on its way, or
	 * was stopped by the reader, which the view says with the way to have it
	 * written after all. Where neither holds, reading the review as its
	 * story means having one written, which spends the agent's tokens: only
	 * the reader's own press does that, so a review they open is read by its
	 * files though they chose the story last.
	 */
	get storyViewOpens(): boolean {
		return this.story.held !== null || isAskedFor(this.story.wait);
	}

	/**
	 * Whether the note of a story that arrived stands under the header: while
	 * the files are read, until the reader reads the story or puts the note
	 * away. The guide's introductions wait while it does.
	 */
	get storyOffered(): boolean {
		return this.views.onScreen.readAs === 'files' && this.story.arrival === 'offered';
	}

	/**
	 * Move the threads onto the review's diff as it now stands, and take it
	 * with the story the review followed onto it.
	 *
	 * The threads go first: the server already holds the new diff, and a
	 * thread left on old numbers would be kept that way in the draft. The
	 * diff and the story are read together and held together, so the story
	 * held is never of another take than the diff on screen. A story that
	 * cannot be read is said in the panel, and none is held: the one held
	 * was of the take before. One retake is taken in at a time, so threads
	 * never follow onto a diff older than the one on screen. Whatever had
	 * moved on disk is in the diff taken, so the tree has nothing more to
	 * say — unless it moves again meanwhile. A reader in a file read alone
	 * stays there, or is put among the change's files where it now touches it.
	 */
	takeRetakenDiff(): Promise<FollowOutcome> {
		return this.#oneAtATime(() => this.#followAndTake());
	}

	/**
	 * Move the threads onto the review's diff as it now stands, leaving the
	 * diff on screen as it is: it was taken after the retake already.
	 */
	followThreads(): Promise<FollowOutcome> {
		return this.#oneAtATime(() => this.threads.follow());
	}

	/**
	 * Read the story the review says it was told, once whatever is being
	 * taken in is: a retake under way reads the story before this one, and
	 * holding it after this one would put the earlier in its place. One that
	 * cannot be read is said in the panel, and the one held stays.
	 */
	takeToldStory(): Promise<void> {
		return this.#oneAtATime(() => this.story.readAnother());
	}

	/** Note what a retake did, and take the tick off what it rewrote. */
	noteRetake(outcome: FollowOutcome, changes: ChangesSince | null): void {
		this.lastRetake.note(outcome, changes);
		this.reading.forgetRewritten(changes);
	}

	#snapshot(): Draft {
		return {
			version: DRAFT_SHAPE,
			threads: this.threads.all,
			read: this.threads.reading.kept,
			writing: this.threads.writing.kept,
			reviewBody: this.submission.body,
			panel: this.conversation.turns,
			composer: this.conversation.composer.kept,
			issued: this.threads.issued,
			told: this.telling.heard,
			files: this.reading.kept,
			round: this.rounds.current
		};
	}

	/** Take the diff again with whitespace counted as the settings now say. */
	async #takeDiffAgain(): Promise<void> {
		try {
			await this.diff.take();
		} catch (error) {
			// Nobody is waiting on this but the reader, so it is said where they will see it
			this.conversation.note(diffNotTakenNote(error));
		}
	}

	#oneAtATime<Taken>(takeIn: () => Promise<Taken>): Promise<Taken> {
		const taken = this.#takingIn.then(takeIn);
		this.#takingIn = taken.catch(() => undefined);
		return taken;
	}

	async #followAndTake(): Promise<FollowOutcome> {
		const moved = await this.threads.follow();
		this.diff.treeMoved.settle();
		const [holdDiff, holdStory] = await Promise.all([this.diff.read(), this.story.read()]);
		holdDiff();
		holdStory();
		// Taking the reader among the change's files is no part of taking the retake in, which it never holds up
		void this.views.giveWayToTheChange();
		return moved;
	}

	/**
	 * Read only what changed since the round the last retake was counted
	 * from: the files against that base, which come on screen for it.
	 */
	async showChangesSinceRetake(): Promise<void> {
		const since = this.lastRetake.changedSinceKey;
		if (since === null) return;
		await this.diff.setBase(since);
		this.views.show('files');
	}
}
