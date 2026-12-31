<script lang="ts">
	import { t } from 'svelte-i18n';
	import { isSend, type AscentStyle } from '#lib/climbing.js';

	let { style }: { style: AscentStyle | null | undefined } = $props();
</script>

{#if style}
	<span
		class={[
			'badge badge-sm whitespace-nowrap',
			isSend(style) ? 'badge-success' : style === 'attempt' ? 'badge-ghost' : 'badge-info'
		]}
	>
		{$t(`climbing.style_${style}`)}
	</span>
{/if}
