<script lang="ts">
	import Heading from './Heading.svelte';
	import Icon from './Icon.svelte';
	import IconButton from './IconButton.svelte';
	import { type PaneHead, UNDER_HEAD_VOICES } from './pane';

	interface Props {
		head: PaneHead;
		/** The pane's test id, which its heading and its close are known by after it. */
		testId: string;
	}

	let { head, testId }: Props = $props();
</script>

<!-- What heads a pane, the same in every pane that has a head: what it is called, at the one size a pane's
	heading has, what stands beside that, and at the far end the way to put the pane away -->
<header class="cr-ui-pane-head">
	{#if head.back}
		<!-- The way back to the page this one was opened from, its chevron turned to the one before -->
		<IconButton
			tone="quiet"
			size="xs"
			shape="square"
			label="Back to {head.back.to}"
			testId="{testId}-back"
			onclick={head.back.go}
		>
			<Icon name="chevron" size="xs" pointing="left" />
		</IconButton>
	{/if}
	<Heading tag="h2" heads="pane" testId="{testId}-heading">{head.heading}</Heading>
	{@render head.aside?.()}
	<IconButton
		tone="quiet"
		size="xs"
		shape="square"
		label={head.closing ?? `Close ${head.heading}`}
		testId="{testId}-close"
		onclick={head.close}
	>
		<Icon name="cross" size="xs" />
	</IconButton>
</header>
{#if head.under}
	<!-- Its own line, on the ground of whom it speaks of, so it reads as news of that, not as the pane's name -->
	<div data-testid="{testId}-under-head" class={['cr-ui-pane-under-head', UNDER_HEAD_VOICES[head.under.voice]]}>
		{@render head.under.says()}
	</div>
{/if}
