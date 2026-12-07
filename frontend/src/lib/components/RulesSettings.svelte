<script lang="ts">
	import { tick, untrack } from 'svelte';
	import { useReview } from '$lib/review/context';
	import type { LanguageStanding, RuleChoice, RuleStanding, SourceStanding } from '$lib/types';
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

	const review = useReview();
	const pane = review.settingsPane;

	let typed = $state('');
	const standing = $derived(review.rules.standing);
	const shown = $derived(standing.kind === 'read' ? languagesAnswering(standing.value, typed) : []);

	/** A language as the list draws it: those of its sources and rules that answer what is typed, and whether its
	 * sources are named, as they are wherever it has more than one, however many answer. */
	interface LanguageShown {
		language: LanguageStanding;
		sourcesNamed: boolean;
	}

	/** Each language with the sources whose rules answer the words typed; one none of whose rules answers is left out. */
	function languagesAnswering(languages: readonly LanguageStanding[], words: string): LanguageShown[] {
		return languages
			.map((language) => ({
				language: { ...language, sources: sourcesAnswering(language, words) },
				sourcesNamed: language.sources.length > 1
			}))
			.filter((shown) => shown.language.sources.length > 0);
	}

	/** Each source of a language with the rules that answer the words typed; one none of whose rules answers is left out. */
	function sourcesAnswering(language: LanguageStanding, words: string): SourceStanding[] {
		return language.sources
			.map((source) => ({
				...source,
				rules: source.rules.filter((rule) =>
					answers([language.name, source.name, rule.title, rule.id, rule.catches], words)
				)
			}))
			.filter((source) => source.rules.length > 0);
	}

	/** Whether the words typed are in any of what a rule is known by: its language's name, its source's, its own, its
	 * id or what it catches. */
	function answers(knownBy: readonly string[], words: string): boolean {
		const sought = words.trim().toLowerCase();
		return knownBy.some((said) => said.toLowerCase().includes(sought));
	}

	/** Opened on a card's rule, the list brings that rule's row into sight once, as it is first drawn. */
	function sightedIfPointed(row: HTMLElement, rule: string): void {
		if (untrack(() => pane.pointed) !== rule) return;
		pane.sighted();
		void tick().then(() => row.scrollIntoView({ block: 'nearest' }));
	}
</script>

<!-- A rule as the reader chooses it: its name, what it catches on the pointer, and its three choices, heard with its
	language's name, which tells it from the same rule of another -->
{#snippet ruleRow(rule: RuleStanding, language: LanguageStanding)}
	<div {@attach (row: HTMLElement) => sightedIfPointed(row, rule.id)}>
		<Setting label={rule.title} title={rule.catches} testId="rule-setting">
			<Segmented label="{rule.title} in {language.name}, in every review" size="xs" testId="rule-choice">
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
{/snippet}

<!-- The Settings pane's page of every rule the review runs, each the reader's choice for every review: its findings go
	with the round by themselves, are only marked, or are not. Grouped by the language each is written for, as Settings
	groups Stories, and in a language by where its rules come from, named only where there is more than one; a filter
	heads the list once it is long. What a rule catches is on the pointer over its name -->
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
		{#if review.rules.all.length >= FILTERED_FROM}
			<Filter label="Filter the rules" placeholder="filter" testId="rules-filter" bind:value={typed} />
		{/if}
		<!-- The languages farther apart than a language's sources, and those farther apart than the rules in one -->
		<div class="flex flex-col gap-6">
			{#each shown as { language, sourcesNamed } (language.id)}
				<section class="flex flex-col gap-3">
					<Heading tag="h3" heads="list" testId="rules-language">{language.name}</Heading>
					<div class="flex flex-col gap-4">
						{#each language.sources as source (source.id)}
							<div class="flex flex-col gap-3">
								{#if sourcesNamed}
									<Heading tag="p" heads="list" tone="quiet" testId="rules-source">{source.name}</Heading>
								{/if}
								{#each source.rules as rule (rule.id)}
									{@render ruleRow(rule, language)}
								{/each}
							</div>
						{/each}
					</div>
				</section>
			{:else}
				<EmptyNote within="list" testId="rules-nothing">No rule answers “{typed.trim()}”.</EmptyNote>
			{/each}
		</div>
	{/if}
</div>
