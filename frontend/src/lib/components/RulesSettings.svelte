<script lang="ts">
	import { tick, untrack } from 'svelte';
	import { useReview } from '$lib/review/context';
	import type { RuleChoice, RuleStanding } from '$lib/types';
	import EmptyNote from '$lib/ui/EmptyNote.svelte';
	import Failure from '$lib/ui/Failure.svelte';
	import Filter from '$lib/ui/Filter.svelte';
	import Heading from '$lib/ui/Heading.svelte';
	import ReadingOrFailed from '$lib/ui/ReadingOrFailed.svelte';
	import Segment from '$lib/ui/Segment.svelte';
	import Segmented from '$lib/ui/Segmented.svelte';
	import Setting from '$lib/ui/Setting.svelte';

	// The reader's three choices of a rule, as the segments say them
	const CHOICES: { value: RuleChoice; label: string }[] = [
		{ value: 'send', label: 'Send' },
		{ value: 'show', label: 'Show' },
		{ value: 'off', label: 'Off' }
	];
	// From how many rules the list is headed by a filter: fewer are read at a glance
	const FILTERED_FROM = 8;
	// What a source of rules is called where it heads its rules; one not named here is called by its id, a linter's name
	const SOURCE_NAMES: Record<string, string> = { builtin: 'Built in' };

	const review = useReview();
	const pane = review.settingsPane;

	let typed = $state('');
	const standing = $derived(review.rules.standing);

	/** Whether a rule answers the words typed: in its name, its id or what it catches. */
	function answers(rule: RuleStanding, words: string): boolean {
		const sought = words.trim().toLowerCase();
		return [rule.title, rule.id, rule.catches].some((said) => said.toLowerCase().includes(sought));
	}

	/** Opened on a card's rule, the list brings that rule's row into sight once, as it is first drawn. */
	function sightedIfPointed(row: HTMLElement, rule: string): void {
		if (untrack(() => pane.pointed) !== rule) return;
		pane.sighted();
		void tick().then(() => row.scrollIntoView({ block: 'nearest' }));
	}
</script>

<!-- The Settings pane's page of every rule the review runs, each the reader's choice for every review: its findings go
	with the round by themselves, are only marked, or are not. Grouped by where the rules come from, as Settings groups
	Stories; a filter heads the list once it is long. What a rule catches is on the pointer over its name -->
<div class="flex flex-col gap-3 p-3 text-xs" data-testid="rules-page">
	<p class="cr-muted">
		In every review. <b>Send</b>: the rule's findings go with your round by themselves. <b>Show</b>: marked on the line,
		you send them. <b>Off</b>: not marked.
	</p>
	{#if standing.kind !== 'read'}
		<ReadingOrFailed
			read={standing}
			reading="Reading the rules"
			readAgain={() => void review.rules.read()}
			takesTheKeyboard={false}
			testId="rules"
		/>
	{:else}
		{@const shown = standing.value.filter((rule) => answers(rule, typed))}
		{#if standing.value.length >= FILTERED_FROM}
			<Filter label="Filter the rules" placeholder="filter" testId="rules-filter" bind:value={typed} />
		{/if}
		<!-- The groups farther apart than the rules in one -->
		<div class="flex flex-col gap-6">
			{#each Map.groupBy(shown, (rule) => rule.source) as [source, rules] (source)}
				<section class="flex flex-col gap-3">
					<Heading tag="h3" heads="list">{SOURCE_NAMES[source] ?? source}</Heading>
					{#each rules as rule (rule.id)}
						<div {@attach (row: HTMLElement) => sightedIfPointed(row, rule.id)}>
							<Setting label={rule.title} title={rule.catches} testId="rule-setting">
								<Segmented label="{rule.title} in every review" size="xs" testId="rule-choice">
									{#each CHOICES as choice (choice.value)}
										<Segment
											testId="rule-{choice.value}"
											pressed={rule.choice === choice.value}
											onclick={() => void review.rules.choose(rule.id, choice.value)}
										>
											{choice.label}
										</Segment>
									{/each}
								</Segmented>
							</Setting>
							{#if review.rules.choiceFailed?.rule === rule.id}
								<!-- Under the rule whose choice failed: the choices stay, to try again -->
								<Failure stands="inline" testId="rule-choice-failed" said={review.rules.choiceFailed.why} />
							{/if}
						</div>
					{/each}
				</section>
			{:else}
				<EmptyNote within="list" testId="rules-nothing">No rule answers “{typed.trim()}”.</EmptyNote>
			{/each}
		</div>
	{/if}
</div>
