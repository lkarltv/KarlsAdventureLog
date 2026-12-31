<script lang="ts">
	import { t } from 'svelte-i18n';

	interface Props {
		grade?: string | null;
		system?: string | null;
		/** About what it is in French grades, for a grade of another system. */
		french?: string | null;
	}

	let { grade, system, french }: Props = $props();
</script>

{#if grade}
	<span
		class="badge badge-outline badge-sm shrink-0 font-semibold whitespace-nowrap"
		title={system ? $t(`activities.system_${system}`) : undefined}
	>
		{grade}{#if french}<span class="font-normal opacity-70">≈ {french}</span>{/if}
	</span>
{/if}
