<script lang="ts">
	import { fileName, folderOf } from '$lib/utils/paths';

	interface Props {
		/** Where the file a heading names is. */
		path: string;
		/** Where it was, for a file the change moved; none for any other. */
		formerPath: string | null;
	}

	let { path, formerPath }: Props = $props();

	// What leads from where a moved file was to where it is, its spaces inside it
	const MOVED_TO = ' → ';
</script>

<!-- A file's path as a heading says it, wherever its lines are drawn: whole among the files, a piece of it in a story,
	or a file read alone. Moved, where it was stands quieter before it, so nothing stands before the path of a file
	not moved. On one line: where the bar is too short for it, where it was and its folders are cut, and the arrow and
	its name stay whole -->
<span class="cr-file-path"
	>{#if formerPath}<span class="cr-file-path-cut cr-muted font-normal">{formerPath}</span><span
			class="cr-file-path-whole cr-muted font-normal">{MOVED_TO}</span
		>{/if}<span class="cr-file-path-cut">{folderOf(path)}</span><span class="cr-file-path-whole">{fileName(path)}</span
	></span
>
