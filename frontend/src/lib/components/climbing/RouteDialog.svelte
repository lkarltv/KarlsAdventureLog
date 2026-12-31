<!-- One route: new, or to change. -->
<script lang="ts">
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import {
		climbingApi,
		DISCIPLINES,
		DISCIPLINE_SPORTS,
		type ClimbingRoute,
		type Discipline,
		type Sector
	} from '#lib/climbing.js';
	import GradeField from '#lib/components/activities/GradeField.svelte';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import StarInput from '#lib/components/shared/StarInput.svelte';
	import RouteIcon from '~icons/mdi/chart-line-variant';

	interface Props {
		crag: string;
		sectors: Sector[];
		route?: ClimbingRoute;
		/** What a new route starts with, so a second one in a row takes less typing. */
		start?: { discipline?: Discipline; sector?: string | null };
		onSaved: (route: ClimbingRoute, again: boolean) => void;
		onClose: () => void;
	}

	let { crag, sectors, route, start = {}, onSaved, onClose }: Props = $props();

	const blank = () => ({
		name: route?.name ?? '',
		discipline: (route?.discipline ?? start.discipline ?? 'sport') as Discipline,
		sector: route?.sector ?? start.sector ?? '',
		grade: route?.grade ?? '',
		grade_system: (route?.grade_system ?? '') as string,
		length: route?.length ?? null,
		pitches: route?.pitches ?? null,
		bolts: route?.bolts ?? null,
		stars: route?.stars ?? null,
		notes: route?.notes ?? '',
		is_project: route?.is_project ?? false
	});
	let form = $state(untrack(blank));
	let saving = $state(false);
	let nameInput: HTMLInputElement | undefined = $state();

	async function save(again = false) {
		if (!form.name.trim() || saving) return;
		saving = true;
		const body = {
			...form,
			crag,
			sector: form.sector || null,
			grade_system: form.grade ? form.grade_system : ''
		};
		const saved = route
			? await climbingApi<ClimbingRoute>('PATCH', `routes/${route.id}/`, body)
			: await climbingApi<ClimbingRoute>('POST', 'routes/', body);
		saving = false;
		if (!saved) return;
		if (again) {
			const { discipline, sector, grade_system } = form;
			form = { ...blank(), discipline, sector, grade_system };
			nameInput?.focus();
		}
		onSaved(saved, again);
	}
</script>

{#snippet amount(id: string, label: string, key: 'length' | 'pitches' | 'bolts')}
	<div>
		<label class="field-label" for={id}>{label}</label>
		<input {id} type="number" min="0" class="input mt-1 w-full" bind:value={form[key]} />
	</div>
{/snippet}

<AppDialog
	title={route ? $t('climbing.edit_route') : $t('climbing.new_route')}
	icon={RouteIcon}
	busy={saving}
	{onClose}
>
	<form
		id="route-form"
		class="grid gap-4 md:grid-cols-2"
		onsubmit={(event) => {
			event.preventDefault();
			void save();
		}}
	>
		<div class="md:col-span-2">
			<label class="field-label" for="route-name">{$t('adventures.name')}</label>
			<input
				id="route-name"
				class="input mt-1 w-full"
				maxlength="200"
				required
				bind:this={nameInput}
				bind:value={form.name}
			/>
		</div>
		<div>
			<label class="field-label" for="route-discipline">{$t('climbing.discipline')}</label>
			<select
				id="route-discipline"
				class="select mt-1 w-full"
				value={form.discipline}
				onchange={(event) => {
					const next = event.currentTarget.value as Discipline;
					// Another kind of climbing is graded on another scale.
					if (DISCIPLINE_SPORTS[next] !== DISCIPLINE_SPORTS[form.discipline]) {
						form.grade = '';
						form.grade_system = '';
					}
					form.discipline = next;
				}}
			>
				{#each DISCIPLINES as discipline (discipline)}
					<option value={discipline}>{$t(`climbing.discipline_${discipline}`)}</option>
				{/each}
			</select>
		</div>
		<div>
			<label class="field-label" for="route-sector">{$t('climbing.sector')}</label>
			<select
				id="route-sector"
				class="select mt-1 w-full"
				disabled={sectors.length === 0}
				bind:value={form.sector}
			>
				<option value="">–</option>
				{#each sectors as sector (sector.id)}<option value={sector.id}>{sector.name}</option>{/each}
			</select>
		</div>
		<GradeField
			sportType={DISCIPLINE_SPORTS[form.discipline]}
			bind:grade={form.grade}
			bind:system={form.grade_system}
		/>
		<div class="grid grid-cols-3 gap-4 md:col-span-2">
			{@render amount('route-length', $t('climbing.length'), 'length')}
			{@render amount('route-pitches', $t('climbing.pitches'), 'pitches')}
			{@render amount('route-bolts', $t('climbing.bolts'), 'bolts')}
		</div>
		<div class="md:col-span-2">
			<label class="field-label" for="route-notes">{$t('adventures.notes')}</label>
			<textarea id="route-notes" class="textarea mt-1 w-full" rows="3" bind:value={form.notes}
			></textarea>
		</div>
		<div>
			<span class="field-label">{$t('climbing.quality')}</span>
			<div class="mt-1">
				<StarInput
					label={$t('climbing.quality')}
					value={form.stars}
					onchange={(value) => (form.stars = value)}
				/>
			</div>
		</div>
		<label class="flex items-center gap-2 self-end pb-1">
			<input type="checkbox" class="checkbox checkbox-sm" bind:checked={form.is_project} />
			{$t('climbing.is_project')}
		</label>
	</form>

	{#snippet footer({ close })}
		<button type="button" class="btn btn-ghost" onclick={close}>{$t('adventures.cancel')}</button>
		{#if !route}
			<button type="button" class="btn" disabled={saving} onclick={() => save(true)}>
				{$t('climbing.save_and_next')}
			</button>
		{/if}
		<button type="submit" form="route-form" class="btn btn-primary" disabled={saving}>
			{$t('climbing.save')}
		</button>
	{/snippet}
</AppDialog>
