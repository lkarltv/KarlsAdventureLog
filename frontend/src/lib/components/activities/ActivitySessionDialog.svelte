<!-- Logs an outing nobody recorded, such as an evening at the climbing gym. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import { SPORT_TYPE_CHOICES } from '#lib';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { localTimeZone, toUTCDatetime } from '#lib/dateUtils.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import DateInput from '#lib/components/shared/DateInput.svelte';
	import DurationInput from '#lib/components/shared/DurationInput.svelte';
	import OwnPlaceField from '#lib/components/shared/OwnPlaceField.svelte';
	import GradeField from './GradeField.svelte';
	import PlusIcon from '~icons/mdi/plus';

	interface Props {
		onSaved: () => void;
		onClose: () => void;
	}

	let { onSaved, onClose }: Props = $props();

	let name = $state('');
	let sportType = $state('RockClimbing');
	let grade = $state('');
	let gradeSystem = $state('');
	let placeName = $state('');
	let place = $state<{ id: string; name: string } | null>(null);
	let start = $state<string | null>('');
	let seconds = $state<number | null>(null);
	let saving = $state(false);
	let error = $state('');

	async function save(event: SubmitEvent) {
		event.preventDefault();
		if (saving) return;
		error = '';
		if (!start) {
			error = $t('activities.session_date_missing');
			return;
		}
		saving = true;
		const zone = localTimeZone();
		const body = {
			name: name.trim(),
			sport_type: sportType,
			start_date: toUTCDatetime(start, zone),
			timezone: zone,
			...(place ? { location: place.id } : { location_name: placeName.trim() }),
			elapsed_time: seconds == null ? null : `PT${seconds}S`,
			...(grade ? { grade, grade_system: gradeSystem } : {})
		};
		try {
			const response = await fetch('/api/activities/session/', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(body)
			});
			if (response.ok) return onSaved();
			error = apiErrorMessage(
				await response.json().catch(() => null),
				$t('activities.session_failed')
			);
		} catch (cause) {
			console.error(cause);
			error = $t('activities.session_failed');
		} finally {
			saving = false;
		}
	}
</script>

<AppDialog
	title={$t('activities.session_title')}
	subtitle={$t('activities.session_subtitle')}
	icon={PlusIcon}
	busy={saving}
	isDirty={() => Boolean(name || placeName || start)}
	{onClose}
>
	<form id="session-form" class="grid gap-4 md:grid-cols-2" onsubmit={save}>
		<div>
			<label class="field-label" for="session-sport">{$t('activities.sport')}</label>
			<select id="session-sport" class="select mt-1 w-full" bind:value={sportType}>
				{#each SPORT_TYPE_CHOICES as choice (choice.key)}
					<option value={choice.key}>{choice.icon} {choice.label}</option>
				{/each}
			</select>
		</div>
		<OwnPlaceField
			id="session-place"
			label={$t('activities.place')}
			bind:name={placeName}
			bind:place
			required
		/>
		<GradeField {sportType} bind:grade bind:system={gradeSystem} />
		<div>
			<label class="field-label" for="session-start">{$t('activities.session_start')}</label>
			<div class="mt-1"><DateInput id="session-start" showTime bind:value={start} /></div>
		</div>
		<div>
			<label class="field-label" for="session-duration">{$t('activities.total_time')}</label>
			<div class="mt-1"><DurationInput id="session-duration" bind:value={seconds} /></div>
		</div>
		<div class="md:col-span-2">
			<label class="field-label" for="session-name">{$t('activities.session_name')}</label>
			<input id="session-name" class="input mt-1 w-full" maxlength="200" bind:value={name} />
		</div>
		{#if error}<p class="text-sm text-error md:col-span-2" role="alert">{error}</p>{/if}
	</form>
	{#snippet footer({ close })}
		<button type="button" class="btn btn-ghost" onclick={close}>{$t('adventures.cancel')}</button>
		<button type="submit" form="session-form" class="btn btn-primary" disabled={saving}>
			{$t('activities.session_save')}
		</button>
	{/snippet}
</AppDialog>
