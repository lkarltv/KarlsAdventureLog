<!-- Importing track files, as a dialog. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import ActivityFiles from './ActivityFiles.svelte';
	import FileUploadIcon from '~icons/mdi/file-upload-outline';

	interface Props {
		/** Whether anything was imported. */
		onClose: (imported: boolean) => void;
	}

	let { onClose }: Props = $props();

	let running = $state(false);
	let stopping = $state(false);
	let imported = false;
</script>

<AppDialog
	title={$t('activities.import_title')}
	subtitle={$t('activities.import_subtitle')}
	icon={FileUploadIcon}
	busy={running}
	onClose={() => onClose(imported)}
>
	<ActivityFiles bind:running bind:stopping onImported={() => (imported = true)} />

	{#snippet footer({ close })}
		{#if running}
			<button type="button" class="btn" disabled={stopping} onclick={() => (stopping = true)}>
				{$t('activities.import_stop')}
			</button>
		{:else}
			<button type="button" class="btn btn-primary" onclick={close}>{$t('about.close')}</button>
		{/if}
	{/snippet}
</AppDialog>
