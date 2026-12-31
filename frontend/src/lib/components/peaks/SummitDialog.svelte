<!-- A summit nobody recorded, or the notes of one. -->
<script lang="ts">
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { mountainApi, type Summit } from '#lib/mountains.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import FlagIcon from '~icons/mdi/flag-triangle';

	interface Props {
		peak: { id: string; name: string };
		summit?: Summit;
		onSaved: () => void;
		onClose: () => void;
	}

	let { peak, summit, onSaved, onClose }: Props = $props();

	const today = new Date().toLocaleDateString('sv');
	let date = $state(untrack(() => summit?.date ?? today));
	let notes = $state(untrack(() => summit?.notes ?? ''));
	let saving = $state(false);

	async function save(event: SubmitEvent) {
		event.preventDefault();
		saving = true;
		const saved = summit
			? await mountainApi('PATCH', `summits/${summit.id}/`, { date, notes })
			: await mountainApi('POST', 'summits/', { peak: peak.id, date, notes });
		saving = false;
		if (saved) onSaved();
	}

	async function remove() {
		saving = true;
		const gone = await mountainApi('DELETE', `summits/${summit!.id}/`);
		saving = false;
		if (gone) onSaved();
	}
</script>

<AppDialog
	title={summit ? $t('peaks.edit_summit') : $t('peaks.log_summit')}
	subtitle={peak.name}
	icon={FlagIcon}
	busy={saving}
	{onClose}
>
	<form id="summit-form" class="space-y-4" onsubmit={save}>
		<div>
			<label class="field-label" for="summit-date">{$t('adventures.date')}</label>
			<input
				id="summit-date"
				type="date"
				max={today}
				required
				class="input mt-1 w-full"
				bind:value={date}
			/>
		</div>
		<div>
			<label class="field-label" for="summit-notes">{$t('adventures.notes')}</label>
			<textarea id="summit-notes" class="textarea mt-1 w-full" rows="3" bind:value={notes}
			></textarea>
		</div>
	</form>

	{#snippet footer({ close })}
		{#if summit}
			<button
				type="button"
				class="btn btn-ghost me-auto text-error"
				disabled={saving}
				onclick={remove}
			>
				{$t('adventures.delete')}
			</button>
		{/if}
		<button type="button" class="btn btn-ghost" onclick={close}>{$t('adventures.cancel')}</button>
		<button type="submit" form="summit-form" class="btn btn-primary" disabled={saving}>
			{$t('climbing.save')}
		</button>
	{/snippet}
</AppDialog>
