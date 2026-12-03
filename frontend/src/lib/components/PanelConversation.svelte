<script lang="ts">
	import { anchorShortPlace } from '$lib/anchors/views';
	import { useReview } from '$lib/review/context';
	import { fileReachedBy } from '$lib/review/files-way';
	import type { PanelTurn } from '$lib/types';
	import Chip from '$lib/ui/Chip.svelte';
	import Conversation from '$lib/ui/Conversation.svelte';
	import EmptyNote from '$lib/ui/EmptyNote.svelte';
	import TakenBack from '$lib/ui/TakenBack.svelte';
	import Turn from '$lib/ui/Turn.svelte';
	import TurnAside from '$lib/ui/TurnAside.svelte';
	import type { Voice } from '$lib/ui/voice';
	import { READER, THE_REVIEW } from '$lib/utils/speakers';
	import { timeAgo } from '$lib/utils/time';
	import { COMMENTS, counted } from '$lib/utils/words';
	import AgentAtWork from './AgentAtWork.svelte';
	import AgentOnItsWay from './AgentOnItsWay.svelte';
	import { ASKED_TO_DROP_IT, IN_THE_AGENTS_QUEUE, workingThrough } from './agent-waits';
	import AttachByHand from './AttachByHand.svelte';
	import FileChip from './FileChip.svelte';
	import MarkdownRenderer from './MarkdownRenderer.svelte';
	import SaidImages from './SaidImages.svelte';

	// How near the bottom, in pixels, still counts as reading the newest turn
	const FOOT_SLACK = 80;

	interface Props {
		/**
		 * Whether the reader is at the foot of the conversation. A turn landing
		 * while they read an older one must not pull it out from under them, so
		 * only the foot follows; sending, a deliberate act, puts them back there.
		 */
		atFoot: boolean;
	}

	let { atFoot = $bindable() }: Props = $props();
	const review = useReview();

	let stream = $state<HTMLElement | null>(null);

	const attached = $derived(review.answerer.attached);
	const working = $derived(review.conversation.working);
	// The round sent last, until the agent has worked it through, as the review says it stands
	const underWay = $derived(review.rounds.underWay);

	/** The thread a turn names, if it is still in the review. */
	function threadNamed(threadId: string | undefined) {
		return review.threads.all.find((thread) => thread.id === threadId);
	}

	/** Near enough to the bottom that the conversation should keep following. */
	function onScroll() {
		if (stream) atFoot = stream.scrollHeight - stream.scrollTop - stream.clientHeight < FOOT_SLACK;
	}

	/** Bring the newest turn into view — unless the reader scrolled away in the frame it took to lay it out. */
	function followToFoot(shown: HTMLElement) {
		if (atFoot) shown.scrollTop = shown.scrollHeight;
	}

	// A new turn is the point of the panel, so it is brought into view. The
	// count is what this watches: it changes exactly when something is said.
	$effect(() => {
		const said = review.conversation.turns.length;
		if (said === 0 || !stream || !atFoot) return;
		const shown = stream;
		requestAnimationFrame(() => followToFoot(shown));
	});
</script>

<!-- The threads a turn points at, a chip each, in the colour of whoever said it -->
{#snippet threadChips(threadIds: string[], testId: string, voice: Voice)}
	<div class="mt-2 flex flex-wrap gap-1">
		{#each threadIds as threadId (threadId)}
			{@const thread = threadNamed(threadId)}
			{#if thread}
				<Chip {voice} names="place" {testId} onclick={() => review.navigator.reveal(thread)}>
					{anchorShortPlace(thread.anchor)}
				</Chip>
			{/if}
		{/each}
	</div>
{/snippet}

<!-- What the reader said: their words, their lines broken where they broke them, what they pasted and the threads
	they pointed at -->
{#snippet readersWords(turn: PanelTurn)}
	{#if turn.body}
		<MarkdownRenderer text={turn.body} dense keepsBreaks />
	{/if}
	<SaidImages images={turn.images ?? []} />
	{#if turn.threads && turn.threads.length > 0}
		{@render threadChips(turn.threads, 'panel-thread-ref', 'reader')}
	{/if}
{/snippet}

<!-- A log: what the agent and the reader say is read out as it arrives, in order. It takes the keyboard where a
	turn that held it goes, as a thread does -->
<div
	data-testid="panel-turns"
	role="log"
	aria-label="Conversation with the agent"
	tabindex="-1"
	bind:this={stream}
	onscroll={onScroll}
	class="cr-scroller min-h-0 flex-1 px-3 py-3"
>
	<!-- Work showing outranks the empty state: an agent doing something
		before anybody has said anything is exactly the case a reader has
		no other way of seeing. -->
	{#if review.conversation.turns.length === 0 && !review.answerer.work && !underWay}
		{#if attached}
			<!-- The note in the middle of the panel's height, as it stands alone in it -->
			<div data-testid="panel-empty-room" class="flex h-full flex-col justify-center">
				<EmptyNote within="view" mark="conversation" testId="panel-empty">
					Ask about anything — the plan, the tests, a file nobody commented on. A thread is about the lines it hangs on;
					this is about the rest.
				</EmptyNote>
			</div>
		{:else}
			<!-- Before the agent's first wait this is what the reader sees, and
				an agent that opened the review is seconds away from it. So the
				state reads as waiting; how to attach one by hand is only for
				whoever started the review themselves. -->
			<div
				data-testid="panel-unattached"
				class="flex h-full flex-col items-center justify-center gap-3 px-4 text-center"
			>
				<p class="cr-faint text-sm">The agent joins once it starts listening. Comments you write meanwhile are kept.</p>
				<AttachByHand />
			</div>
		{/if}
	{:else}
		<!-- The conversation as a thread's reads: a turn to a row, each by its speaker's avatar, the spine joining
			them, and what the review did across it -->
		<Conversation testId="panel-conversation">
			{#each review.conversation.turns as turn (turn.id)}
				{#if turn.author === THE_REVIEW}
					{@const raised = threadNamed(turn.threads?.[0])}
					<TurnAside lays="across" testId="panel-event">
						{#if raised}
							<!-- A thread the agent raised: the agent's arrival, in its colour -->
							<Chip
								voice="agent"
								names="place"
								testId="panel-thread-ref"
								onclick={() => review.navigator.reveal(raised)}
							>
								{turn.body}
							</Chip>
						{:else}
							<span class="cr-faint text-xs">{turn.body}</span>
						{/if}
					</TurnAside>
				{:else if turn.author === READER && turn.round !== undefined}
					<!-- A round the reader sent: its summary, how many comments went with it, and a chip to each -->
					<Turn speaker="reader" testId="panel-round">
						{#snippet head()}
							<span>sent round {turn.round}</span>
							<span>{timeAgo(turn.at, review.clock.now)}</span>
						{/snippet}
						{#if turn.body}
							<MarkdownRenderer text={turn.body} dense keepsBreaks />
						{/if}
						{#if turn.threads && turn.threads.length > 0}
							<p class="cr-muted mt-1 text-xs">{counted(turn.threads.length, COMMENTS)} with it</p>
							{@render threadChips(turn.threads, 'panel-thread-ref', 'reader')}
						{/if}
					</Turn>
				{:else if turn.author === READER}
					<Turn speaker="reader" testId="panel-said" takenBack={turn.takenBackAt !== undefined}>
						{#snippet head()}
							<span>{timeAgo(turn.at, review.clock.now)}</span>
						{/snippet}
						{@render readersWords(turn)}
					</Turn>
					{#if turn.takenBackAt !== undefined}
						<TakenBack
							ago={timeAgo(turn.takenBackAt, review.clock.now)}
							said={ASKED_TO_DROP_IT}
							testId="panel-taken-back"
						/>
					{/if}
				{:else}
					<Turn speaker="agent" testId="panel-answer">
						{#snippet head()}
							<span>{timeAgo(turn.at, review.clock.now)}</span>
						{/snippet}
						<MarkdownRenderer text={turn.body} dense />
						{#if turn.threads && turn.threads.length > 0}
							<!-- Threads its words mention, drawn as the reader's mentions are -->
							{@render threadChips(turn.threads, 'answer-thread', 'agent')}
						{/if}
						{#if turn.files && turn.files.length > 0}
							<div class="mt-2 flex flex-wrap gap-1">
								<!-- Known by where they stand, since the agent may name a file twice -->
								{#each turn.files as file, position (position)}
									<FileChip path={file.path} leadsTo={fileReachedBy(file, review.diff)} testId="answer-file" />
								{/each}
							</div>
						{/if}
					</Turn>
				{/if}
			{/each}

			{#if working}
				<AgentAtWork since={working.at} messageId={working.id} whatRemains={() => stream} />
			{:else if underWay && underWay.taken_at === null}
				<!-- Handed in, and no agent has taken it: the agent is on something before it -->
				<AgentOnItsWay testId="panel-round-queued" waited={timeAgo(underWay.sent_at, review.clock.now)}>
					<p class="text-sm">{IN_THE_AGENTS_QUEUE}</p>
				</AgentOnItsWay>
			{:else if underWay && underWay.taken_at !== null}
				<!-- The round the agent took: what it says it is doing, as on a message, or that it works the round -->
				<AgentAtWork since={underWay.taken_at} untold={workingThrough(underWay.number)} />
			{:else if review.answerer.work}
				<!-- Work nobody is waiting on: what the agent took on itself, or
					goes on with once a round is through. Without a row of its own it
					could not be shown at all, and a reader watching a silent panel
					cannot tell work from a hang. -->
				<AgentAtWork since={review.answerer.work.at} />
			{/if}
		</Conversation>
	{/if}
</div>
