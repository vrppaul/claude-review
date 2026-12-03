<script lang="ts">
	import BreathingDots from './BreathingDots.svelte';
	import Button from './Button.svelte';
	import Failure from './Failure.svelte';

	/** What reading something from the review came to, short of having it: on its way, or why it could not be had. */
	type NotRead = { kind: 'reading' } | { kind: 'failed'; why: string };

	interface Props {
		read: NotRead;
		/** What is read, said while it is on its way: "Reading the file". */
		reading: string;
		/** Read it again, after a read that failed. */
		readAgain: () => void;
		/**
		 * Whether the act to read again takes the keyboard as the failure is said: where it stands alone in a pane that
		 * holds nothing else to act on, but not where the reader may be at something else.
		 */
		takesTheKeyboard: boolean;
		/** Its test id; the words read by are known by it followed by `-reading`, the failure `-failed`, the act `-again`. */
		testId: string;
	}

	let { read, reading, readAgain, takesTheKeyboard, testId }: Props = $props();
	let againButton: HTMLButtonElement | undefined = $state();

	$effect(() => {
		if (takesTheKeyboard) againButton?.focus({ preventScroll: true });
	});
</script>

<!-- What stands where something the review reads will stand: while it is read, that it is, its dots breathing; once
	the read failed, why, in red, and under it the act to read it again -->
{#if read.kind === 'reading'}
	<p data-testid="{testId}-reading" class="cr-muted flex items-center gap-2 text-xs">
		<BreathingDots tone="quiet" testId="{testId}-reading-dots" />
		{reading}
	</p>
{:else}
	<div class="flex flex-col items-start gap-2">
		<Failure stands="apart" testId="{testId}-failed" said={read.why} />
		<Button bind:element={againButton} tone="secondary" size="xs" testId="{testId}-again" onclick={readAgain}>
			Try again
		</Button>
	</div>
{/if}
