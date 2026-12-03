<script lang="ts">
	import BreathingDots from './BreathingDots.svelte';
	import ReadFailed from './ReadFailed.svelte';

	/** What reading something from the review came to, short of having it: on its way, or why it could not be had. */
	type NotRead = { kind: 'reading' } | { kind: 'failed'; why: string };

	interface Props {
		read: NotRead;
		/** What is read, said while it is on its way: "Reading the file". */
		reading: string;
		/** Read it again, after a read that failed. */
		readAgain: () => void;
		/** Whether the act to read again takes the keyboard as the failure is said: see ReadFailed. */
		takesTheKeyboard: boolean;
		/** Its test id; the words read by are known by it followed by `-reading`, the failure as ReadFailed says. */
		testId: string;
	}

	let { read, reading, readAgain, takesTheKeyboard, testId }: Props = $props();
</script>

<!-- What stands where something the review reads will stand: while it is read, that it is, its dots breathing; once
	the read failed, why, with the act to read it again -->
{#if read.kind === 'reading'}
	<p data-testid="{testId}-reading" class="cr-muted flex items-center gap-2 text-xs">
		<BreathingDots tone="quiet" testId="{testId}-reading-dots" />
		{reading}
	</p>
{:else}
	<ReadFailed why={read.why} {readAgain} {takesTheKeyboard} {testId} />
{/if}
