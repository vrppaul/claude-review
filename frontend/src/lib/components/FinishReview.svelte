<script lang="ts">
	import { SvelteSet } from 'svelte/reactivity';
	import type { Anchor, Thread } from '$lib/types';
	import { anchorPlace, anchorReplaces } from '$lib/anchors/views';
	import { tourStop } from '$lib/guide/tour';
	import { useReview } from '$lib/review/context';
	import Actions from '$lib/ui/Actions.svelte';
	import BreathingDots from '$lib/ui/BreathingDots.svelte';
	import Button from '$lib/ui/Button.svelte';
	import Chip from '$lib/ui/Chip.svelte';
	import Count from '$lib/ui/Count.svelte';
	import Field from '$lib/ui/Field.svelte';
	import Icon from '$lib/ui/Icon.svelte';
	import ItemCard from '$lib/ui/ItemCard.svelte';
	import type { UnderHead } from '$lib/ui/pane';
	import Popover from '$lib/ui/Popover.svelte';
	import Tag from '$lib/ui/Tag.svelte';
	import { raisedByAgent } from '$lib/utils/speakers';
	import { splitSuggestions } from '$lib/utils/suggestion';
	import { commentsAndFindings, counted, type CountedWords } from '$lib/utils/words';
	import { finishingTitle } from './finishing';
	import FoundForRound from './FoundForRound.svelte';
	import { foundByRound } from './round-findings';
	import { chordName, FINISH_CHORD } from './keymap';
	import RoundWithAgent from './RoundWithAgent.svelte';
	import { severityTone } from './severity-tone';
	import SuggestionDiff from './SuggestionDiff.svelte';
	import UnderSend from './UnderSend.svelte';

	// The chord that sends the review, as its hint and the button's title name it
	const FINISH_CHORD_NAME = chordName(FINISH_CHORD);

	// What the comments still open in their fields are said to do, counted
	const OPEN_COMMENTS_GOING: CountedWords = { one: 'comment still open goes', many: 'comments still open go' };

	const review = useReview();

	const submission = review.submission;
	const inRounds = $derived(submission.inRounds);
	// What the pane is called, and headed with: the round it sends, or the end
	const title = $derived(finishingTitle(inRounds, review.rounds.current));
	const unsent = $derived(review.threads.unsent.length);
	// The threads the next round carries, which wait for it in the list
	const waiting = $derived(new Set(review.threads.unsent));
	// What goes with what the button sends: the comments unsent, with a round, every one with the end; and what the
	// rules found that goes
	const commentsGoing = $derived(inRounds ? unsent : review.threads.count);
	const findingsGoing = $derived(review.findings.going.length);
	const going = $derived(commentsGoing + findingsGoing);
	const goingSaid = $derived(
		`${commentsAndFindings(commentsGoing, findingsGoing)} ${going === 1 ? 'goes' : 'go'} with it`
	);
	// What the rules found that went with a round or goes with the next, which the pane lists after the comments
	const foundAtAll = $derived(review.findings.sent.length + findingsGoing);
	const foundForRounds = $derived(foundByRound([...review.findings.sent, ...review.findings.going]));
	// The rounds whose findings the reader opened, the next one as null: kept while the pane is put away and opened
	// again
	const foundOpened = new SvelteSet<number | null>();
	// Comments still open in their fields, which go with whatever is sent
	const open = $derived(review.threads.open);
	// The button the pane opens from, which a send that did not go is said under
	let sendButton = $state<HTMLButtonElement>();
	// The oldest round the agent has still to answer: with the agent only while one is there to answer it
	const roundOut = $derived(inRounds ? review.conversation.roundWithAgent : undefined);
	// Said under the pane's head while a round is out
	const roundStanding = $derived<UnderHead | undefined>(
		roundOut === undefined ? undefined : { voice: 'agent', says: roundWithAgent }
	);

	/** Put the pane away and go to a thread in it. */
	function jump(thread: Thread) {
		submission.setFinishing(false);
		review.navigator.reveal(thread);
	}

	/** Fold what the rules found with a round away, or open it. */
	function toggleFound(round: number | null) {
		if (foundOpened.has(round)) foundOpened.delete(round);
		else foundOpened.add(round);
	}

	/** The pane opens on the summary: the one thing in it that is written here. */
	function focusOnDraw(field: HTMLTextAreaElement) {
		field.focus();
	}
</script>

<!-- What a comment says, on its card: its words run together, and a suggestion as the change it makes -->
{#snippet said(body: string, anchor: Anchor)}
	{#each splitSuggestions(body) as part, partIndex (partIndex)}
		{#if part.kind === 'suggestion'}
			<SuggestionDiff replaced={anchorReplaces(anchor)} suggested={part.text} />
		{:else}
			{part.text}
		{/if}
	{/each}
{/snippet}

<!-- Where a comment hangs, on its card: a chip of the reader's, the card being the way there, its whole place on
	the pointer where the line's end cuts it -->
{#snippet placed(anchor: Anchor, testId: string)}
	{@const place = anchorPlace(anchor)}
	<Chip voice="reader" names="place" reachedByItsHolder title={place} {testId}>{place}</Chip>
{/snippet}

<!-- How many comments go, beside the pane's heading: those unsent of all, in a review in rounds -->
{#snippet howMany()}
	<span data-testid="finish-count" class="cr-faint text-xs">
		{#if inRounds}
			{unsent + findingsGoing} unsent of {review.threads.count + foundAtAll}
		{:else}
			{commentsAndFindings(review.threads.count, findingsGoing)}
		{/if}
	</span>
{/snippet}

<!-- Where the round the agent has stands, under the pane's head -->
{#snippet roundWithAgent()}
	{#if roundOut}
		<RoundWithAgent round={roundOut} />
	{/if}
{/snippet}

<!-- A summary, and the two ways out: at the pane's foot, in sight however far what was written scrolls -->
{#snippet sending()}
	<Field
		{@attach focusOnDraw}
		holds="message"
		voice="reader"
		testId="review-body"
		placeholder="Summary — optional, about the change as a whole"
		maxlength={review.limits.max_text_length}
		aria-label="Summary of the review"
		value={submission.body}
		oninput={(event: Event & { currentTarget: HTMLTextAreaElement }) => submission.setBody(event.currentTarget.value)}
	/>

	<div class="mt-2">
		<Actions testId="finish-actions">
			{#snippet aside()}
				<span class="cr-faint hidden text-xs lg:inline">{FINISH_CHORD_NAME} sends</span>
			{/snippet}
			{#snippet others()}
				{#if inRounds}
					<Button
						tone="quiet"
						size="sm"
						testId="end-review"
						disabled={!submission.canEnd}
						onclick={() => submission.end()}
					>
						End review
					</Button>
				{/if}
			{/snippet}
			{#snippet main()}
				<Button
					tone="primary"
					size="sm"
					testId="modal-submit"
					disabled={!submission.canSend}
					onclick={() => submission.send()}
				>
					{#if submission.sending}
						<BreathingDots tone="inherited" testId="pane-sending-dots" />
						Sending
					{:else if inRounds}
						Send round {review.rounds.current}
					{:else}
						Send review
					{/if}
				</Button>
			{/snippet}
		</Actions>
	</div>
{/snippet}

<!-- One door: what has been written, a summary, and the two ways out; and under it, the pane put away, why a send
	through it did not go -->
<div class="relative">
	<Popover
		bind:open={() => submission.finishing, (opened: boolean) => submission.setFinishing(opened)}
		label={title}
		heading={title}
		aside={howMany}
		under={roundStanding}
		foot={sending}
		placement="below-end"
		width="wide"
		testId="finish-review"
	>
		{#snippet trigger(control)}
			<Button
				{...control}
				bind:element={sendButton}
				tone="primary"
				size="sm"
				testId="quick-submit"
				data-tour={tourStop('send')}
				disabled={submission.sending}
				title={FINISH_CHORD_NAME}
			>
				{#if submission.sending}
					<BreathingDots tone="inherited" testId="sending-dots" />
					Sending
				{:else if inRounds}
					{#if roundOut}
						<!-- Send carries a round from its send until the agent answers it, in dots drawn as Sending's are; they
							stay as the window narrows, being what says it -->
						<BreathingDots tone="inherited" testId="round-with-agent-dots" />
					{/if}
					<!-- The round's number gives way last, with the branch, kept in Send's name; Send keeps its word and its
					count -->
					<!-- One run of words, as the board writes it, a word's space before the round -->
					<span>Send <span class="max-cr-header-narrowest:sr-only">round {review.rounds.current}</span></span>
				{:else}
					Finish review
				{/if}
				{#if going > 0}
					<!-- The figure seen, its words in Send's name, apart from the round's number, and on the pointer -->
					<Count
						tone="reader"
						count={going}
						title={goingSaid}
						aria-hidden
						data-tour={tourStop('unsent-count')}
						testId="unsent-count"
					/>
					<span class="sr-only">({goingSaid})</span>
				{/if}
				<Icon name="chevron" size="xs" />
			</Button>
		{/snippet}

		<div class="px-3 py-3">
			{#if open.length > 0}
				<!-- Written and not added: it goes, as a pending comment does, so it is shown before it does -->
				<div data-testid="open-fields" class="mb-3">
					<p class="cr-faint mb-1.5 text-xs">
						{counted(open.length, OPEN_COMMENTS_GOING)} with the review:
					</p>
					<ul class="flex flex-col gap-1.5">
						{#each open as { field, anchor } (field.key)}
							<li>
								<ItemCard beingWritten testId="open-field">
									{#snippet place()}
										{@render placed(anchor, 'open-field-place')}
									{/snippet}
									{#snippet below()}
										{@render said(field.text, anchor)}
									{/snippet}
								</ItemCard>
							</li>
						{/each}
					</ul>
				</div>
			{/if}
			{#if review.threads.count + foundAtAll === 0}
				{#if open.length === 0}
					<p class="cr-faint text-sm">Nothing written yet. A summary on its own is a review too.</p>
				{/if}
			{:else}
				<!-- Each comment a card, one press to its thread, read whole there: where it hangs and what is said of it
				on one line, its words under that; one holding what the agent does not have waits for this round, one
				the agent has whole steps back, saying the round it went in. Then what the rules found, a card a round -->
				<ul class="flex flex-col gap-1.5">
					{#each review.threads.all as thread (thread.id)}
						{@const waits = waiting.has(thread)}
						{@const wentIn = review.threads.handing.roundOf(thread.id)}
						<li>
							<ItemCard testId="finish-comment" {waits} onclick={() => jump(thread)}>
								{#snippet place()}
									{@render placed(thread.anchor, 'modal-comment-ref')}
								{/snippet}
								{#snippet trailing()}
									{#if thread.severity !== 'note'}
										<Tag tone={severityTone(thread)} testId="finish-severity">{thread.severity}</Tag>
									{/if}
									{#if raisedByAgent(thread)}
										<Tag tone="agent" testId="finish-raised">agent</Tag>
									{/if}
									{#if thread.resolved}
										<Tag tone="quiet" testId="finish-resolved">resolved</Tag>
									{/if}
									{#if !waits && wentIn !== undefined}
										<span class="cr-faint">round {wentIn}</span>
									{/if}
								{/snippet}
								{#snippet below()}
									{@render said(thread.body, thread.anchor)}
								{/snippet}
							</ItemCard>
						</li>
					{/each}
					{#each foundForRounds as found (found.round)}
						<li>
							<FoundForRound {found} folded={!foundOpened.has(found.round)} onToggle={() => toggleFound(found.round)} />
						</li>
					{/each}
				</ul>
			{/if}
		</div>
	</Popover>
	<UnderSend pointsAt={sendButton} />
</div>
