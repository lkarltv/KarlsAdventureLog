<!-- A new crag (a place of yours, or a new one), or what you noted about one. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import { untrack } from 'svelte';
	import { ASPECTS, climbingApi, type Crag } from '#lib/climbing.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import OwnPlaceField from '#lib/components/shared/OwnPlaceField.svelte';
	import Carabiner from '~icons/mdi/carabiner';

	interface Props {
		crag?: Crag;
		onSaved: (crag: Crag) => void;
		onClose: () => void;
	}

	let { crag, onSaved, onClose }: Props = $props();

	let name = $state('');
	let place = $state<{ id: string; name: string } | null>(null);
	let latitude = $state<number | null>(null);
	let longitude = $state<number | null>(null);
	const notes = $state(
		untrack(() => ({
			approach: crag?.approach ?? '',
			approach_minutes: crag?.approach_minutes ?? null,
			descent: crag?.descent ?? '',
			aspect: crag?.aspect ?? '',
			rock: crag?.rock ?? ''
		}))
	);
	let saving = $state(false);

	async function save(event: SubmitEvent) {
		event.preventDefault();
		saving = true;
		const saved = crag
			? await climbingApi<Crag>('PATCH', `crags/${crag.id}/`, notes)
			: await climbingApi<Crag>('POST', 'crags/', {
					...notes,
					...(place
						? { location: place.id }
						: { name: name.trim(), latitude: latitude ?? null, longitude: longitude ?? null })
				});
		saving = false;
		if (saved) onSaved(saved);
	}
</script>

<AppDialog
	title={crag ? $t('climbing.edit_crag') : $t('climbing.new_crag')}
	icon={Carabiner}
	busy={saving}
	{onClose}
>
	<form id="crag-form" class="grid gap-4 sm:grid-cols-2" onsubmit={save}>
		{#if !crag}
			<div class="sm:col-span-2">
				<OwnPlaceField
					id="crag-place"
					label={$t('climbing.crag_place')}
					required
					bind:name
					bind:place
				/>
			</div>
			{#if name.trim() && !place}
				<div>
					<label class="field-label" for="crag-lat">{$t('climbing.latitude')}</label>
					<input
						id="crag-lat"
						type="number"
						step="any"
						min="-90"
						max="90"
						class="input mt-1 w-full"
						bind:value={latitude}
					/>
				</div>
				<div>
					<label class="field-label" for="crag-lon">{$t('climbing.longitude')}</label>
					<input
						id="crag-lon"
						type="number"
						step="any"
						min="-180"
						max="180"
						class="input mt-1 w-full"
						bind:value={longitude}
					/>
				</div>
			{/if}
		{/if}
		<div>
			<label class="field-label" for="crag-aspect">{$t('climbing.aspect')}</label>
			<select id="crag-aspect" class="select mt-1 w-full" bind:value={notes.aspect}>
				<option value="">–</option>
				{#each ASPECTS as aspect (aspect)}
					<option value={aspect}>{$t(`climbing.aspect_${aspect}`)}</option>
				{/each}
			</select>
		</div>
		<div>
			<label class="field-label" for="crag-rock">{$t('climbing.rock')}</label>
			<input
				id="crag-rock"
				class="input mt-1 w-full"
				maxlength="60"
				placeholder={$t('climbing.rock_example')}
				bind:value={notes.rock}
			/>
		</div>
		<div class="sm:col-span-2">
			<label class="field-label" for="crag-approach">{$t('climbing.approach')}</label>
			<textarea id="crag-approach" class="textarea mt-1 w-full" rows="3" bind:value={notes.approach}
			></textarea>
		</div>
		<div>
			<label class="field-label" for="crag-minutes">{$t('climbing.approach_minutes')}</label>
			<input
				id="crag-minutes"
				type="number"
				min="0"
				class="input mt-1 w-full"
				bind:value={notes.approach_minutes}
			/>
		</div>
		<div class="sm:col-span-2">
			<label class="field-label" for="crag-descent">{$t('climbing.descent')}</label>
			<textarea id="crag-descent" class="textarea mt-1 w-full" rows="2" bind:value={notes.descent}
			></textarea>
		</div>
	</form>

	{#snippet footer({ close })}
		<button type="button" class="btn btn-ghost" onclick={close}>{$t('adventures.cancel')}</button>
		<button type="submit" form="crag-form" class="btn btn-primary" disabled={saving}>
			{$t('climbing.save')}
		</button>
	{/snippet}
</AppDialog>
