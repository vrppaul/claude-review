<script lang="ts">
	import type { Component } from 'svelte';
	import type { DrawingName, Illustration } from '$lib/guide/news';
	import Picture from '$lib/ui/Picture.svelte';
	import BlameSketch from './BlameSketch.svelte';
	import NameLookupSketch from './NameLookupSketch.svelte';
	import PastedScreenshot from './PastedScreenshot.svelte';
	import StorySketch from './StorySketch.svelte';

	interface Props {
		illustration: Illustration;
	}

	let { illustration }: Props = $props();

	// Every drawing an entry can name; a name missing here does not type-check
	const DRAWINGS: Record<DrawingName, Component> = {
		'pasted-screenshot': PastedScreenshot,
		'story-sketch': StorySketch,
		'name-lookup-sketch': NameLookupSketch,
		'blame-sketch': BlameSketch
	};
</script>

{#if illustration.kind === 'image'}
	<Picture src={illustration.src} alt={illustration.alt} testId="news-image" />
{:else}
	<!-- A drawing of the page's own -->
	{@const Drawing = DRAWINGS[illustration.name]}
	<Drawing />
{/if}
