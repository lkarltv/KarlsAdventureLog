<!-- A peak: new, found by name or put on the map, or to change. -->
<script lang="ts">
	import { page } from '$app/state';
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { MapEvents, Marker } from 'svelte-maplibre';
	import { getElevation, normalizeBasemapType } from '#lib';
	import { mountainApi, type Peak } from '#lib/mountains.js';
	import DetailMap from '#lib/components/detail/DetailMap.svelte';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import PlaceSearchField from '#lib/components/shared/PlaceSearchField.svelte';
	import MapMarker from '~icons/mdi/map-marker';
	import PeakIcon from '~icons/mdi/image-filter-hdr';

	interface Props {
		peak?: {
			id: string;
			name: string;
			elevation?: number | null;
			latitude?: number | null;
			longitude?: number | null;
			notes?: string;
		};
		onSaved: (peak: Peak) => void;
		onClose: () => void;
	}

	let { peak, onSaved, onClose }: Props = $props();

	const imperial = $derived(page.data.user?.measurement_system === 'imperial');
	let name = $state(untrack(() => peak?.name ?? ''));
	let elevation = $state<number | null>(
		untrack(() =>
			peak?.elevation == null
				? null
				: Number(getElevation(imperial ? 'imperial' : 'metric', peak.elevation))
		)
	);
	let notes = $state(untrack(() => peak?.notes ?? ''));
	let point = $state<[number, number] | null>(
		untrack(() =>
			peak?.latitude != null && peak.longitude != null ? [peak.longitude, peak.latitude] : null
		)
	);
	let center = $state<[number, number]>(untrack(() => point ?? [11, 46.8]));
	let zoom = $state(untrack(() => (point ? 12 : 5)));
	let basemapType = $state('default');
	$effect.pre(() => {
		basemapType = normalizeBasemapType(page.data.user?.map_style);
	});
	let saving = $state(false);

	async function save(event: SubmitEvent) {
		event.preventDefault();
		if (!point || !name.trim()) return;
		saving = true;
		const saved = await mountainApi<Peak>(
			peak ? 'PATCH' : 'POST',
			peak ? `peaks/${peak.id}/` : 'peaks/',
			{
				name: name.trim(),
				elevation: elevation == null ? null : Math.round(imperial ? elevation * 0.3048 : elevation),
				notes,
				latitude: Number(point[1].toFixed(6)),
				longitude: Number(point[0].toFixed(6))
			}
		);
		saving = false;
		if (saved) onSaved(saved);
	}
</script>

<AppDialog
	title={peak ? $t('peaks.edit_peak') : $t('peaks.new_peak')}
	subtitle={peak ? undefined : $t('peaks.new_peak_hint')}
	icon={PeakIcon}
	busy={saving}
	{onClose}
>
	<form id="peak-form" class="grid gap-4 sm:grid-cols-3" onsubmit={save}>
		<div class="sm:col-span-2">
			<label class="field-label" for="peak-name">{$t('adventures.name')}</label>
			<div class="mt-1">
				<PlaceSearchField
					id="peak-name"
					label={$t('adventures.name')}
					bind:value={name}
					onpick={(place) => {
						name = place.name;
						point = center = [place.lng, place.lat];
						zoom = 13;
					}}
					onclear={() => (name = '')}
				/>
			</div>
		</div>
		<div>
			<label class="field-label" for="peak-elevation">
				{$t('peaks.elevation', { values: { unit: imperial ? 'ft' : 'm' } })}
			</label>
			<input
				id="peak-elevation"
				type="number"
				class="input mt-1 h-12 w-full"
				bind:value={elevation}
			/>
		</div>
		<div class="sm:col-span-3">
			<p class="mb-1 text-sm text-base-content/70">{$t('peaks.map_hint')}</p>
			<DetailMap {center} {zoom} mapClass="h-64 w-full" bind:basemapType>
				<MapEvents onclick={(event: any) => (point = [event.lngLat.lng, event.lngLat.lat])} />
				{#if point}
					<Marker lngLat={point}><MapMarker class="h-8 w-8 -translate-y-1/2 text-error" /></Marker>
				{/if}
			</DetailMap>
		</div>
		<div class="sm:col-span-3">
			<label class="field-label" for="peak-notes">{$t('adventures.notes')}</label>
			<textarea id="peak-notes" class="textarea mt-1 w-full" rows="2" bind:value={notes}></textarea>
		</div>
	</form>

	{#snippet footer({ close })}
		<button type="button" class="btn btn-ghost" onclick={close}>{$t('adventures.cancel')}</button>
		<button
			type="submit"
			form="peak-form"
			class="btn btn-primary"
			disabled={saving || !point || !name.trim()}
		>
			{$t('climbing.save')}
		</button>
	{/snippet}
</AppDialog>
