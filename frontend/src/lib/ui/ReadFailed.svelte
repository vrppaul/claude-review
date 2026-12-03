<script lang="ts">
	import Button from './Button.svelte';
	import Failure from './Failure.svelte';

	interface Props {
		/** Why the read failed, as the review or the browser said it. */
		why: string;
		/** Read it again. */
		readAgain: () => void;
		/**
		 * Whether the act to read again takes the keyboard as the failure is said: where it stands alone in a pane that
		 * holds nothing else to act on, but not where the reader may be at something else.
		 */
		takesTheKeyboard: boolean;
		/** Its test id; the failure is known by it followed by `-failed`, the act by `-again`. */
		testId: string;
	}

	let { why, readAgain, takesTheKeyboard, testId }: Props = $props();
	let againButton: HTMLButtonElement | undefined = $state();

	$effect(() => {
		if (takesTheKeyboard) againButton?.focus({ preventScroll: true });
	});
</script>

<!-- Where something the review reads would stand, once its read failed: why, in red, and under it the act to read it
	again -->
<div class="flex flex-col items-start gap-2">
	<Failure stands="apart" testId="{testId}-failed" said={why} />
	<Button bind:element={againButton} tone="secondary" size="xs" testId="{testId}-again" onclick={readAgain}>
		Try again
	</Button>
</div>
