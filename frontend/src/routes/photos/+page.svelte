<!-- Immich photos that have no position: say where they were taken, or put them away. -->
<script lang="ts">
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { SvelteSet } from 'svelte/reactivity';
	import { MapEvents, Marker } from 'svelte-maplibre';
	import { normalizeBasemapType } from '#lib';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { dateFormatFromUser } from '#lib/dateFormat.js';
	import { formatDateInTimezone, localTimeZone } from '#lib/dateUtils.js';
	import { pick } from '#lib/selection.js';
	import { addToast } from '#lib/toasts.js';
	import DetailMap from '#lib/components/detail/DetailMap.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import OwnPlaceField from '#lib/components/shared/OwnPlaceField.svelte';
	import PageHeader from '#lib/components/shared/PageHeader.svelte';
	import SelectPhotos from '#lib/components/shared/SelectPhotos.svelte';
	import VideoMark from '#lib/components/VideoMark.svelte';
	import type { PageData } from './$types';
	import CheckIcon from '~icons/mdi/check-circle';
	import MapMarker from '~icons/mdi/map-marker';
	import MapMarkerQuestion from '~icons/mdi/map-marker-question-outline';

	type Photo = {
		id: string;
		file_name: string;
		taken: string | null;
		is_video: boolean;
		image_url: string;
		suggestion: {
			latitude: number;
			longitude: number;
			activity: string;
			activity_name: string;
			location: string | null;
		} | null;
	};

	let { data }: { data: PageData } = $props();

	const dateFormat = $derived(dateFormatFromUser(page.data?.user));
	const WRITE_KEY = 'geotag-write-back';

	let photos = $state.raw<Photo[]>([]);
	let next = $state<string | null>(null);
	let loading = $state(false);
	let loaded = $state(false);
	let error = $state('');
	let saving = $state(false);
	const chosen = new SvelteSet<string>();

	let point = $state<{ lat: number; lng: number } | null>(null);
	let placeName = $state('');
	let place = $state<{ id: string; name: string } | null>(null);
	let writeBack = $state(false);
	let basemapType = $state('default');
	$effect.pre(() => {
		basemapType = normalizeBasemapType(page.data.user?.map_style);
	});

	const selection = $derived(photos.filter((photo) => chosen.has(photo.id)));
	/** What your recordings say about the chosen photos, when they all have a suggestion. */
	const suggested = $derived(
		selection.length > 0 && selection.every((photo) => photo.suggestion) ? selection : []
	);
	const center = $derived<[number, number]>(
		point
			? [point.lng, point.lat]
			: photos.find((photo) => photo.suggestion)
				? [
						photos.find((photo) => photo.suggestion)!.suggestion!.longitude,
						photos.find((photo) => photo.suggestion)!.suggestion!.latitude
					]
				: [11, 47]
	);
	const opening = $derived(photos.some((photo) => photo.suggestion) ? 12 : 4);

	async function load(more = false) {
		loading = true;
		error = '';
		const params = new URLSearchParams();
		if (more && next) params.set('cursor', next);
		const response = await fetch(`/api/integrations/immich/untagged/?${params}`).catch(() => null);
		const answer = await response?.json().catch(() => null);
		loading = false;
		loaded = true;
		if (!response?.ok) {
			error = apiErrorMessage(answer, $t('geotag.failed'));
			return;
		}
		photos = more ? [...photos, ...answer.results] : answer.results;
		next = answer.cursor;
	}

	let lastClicked: string | null = null;
	function toggle(photo: Photo, shift: boolean) {
		pick(
			chosen,
			photos.map((item) => item.id),
			photo.id,
			lastClicked,
			shift
		);
		lastClicked = photo.id;
	}

	function done(ids: string[]) {
		photos = photos.filter((photo) => !ids.includes(photo.id));
		for (const id of ids) chosen.delete(id);
		if (photos.length === 0 && next) void load(true);
	}

	async function send(path: string, body: unknown) {
		const response = await fetch(`/api/integrations/immich/untagged/${path}/`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body)
		}).catch(() => null);
		if (response?.ok) return true;
		addToast(
			'error',
			apiErrorMessage(await response?.json().catch(() => null), $t('geotag.save_failed'))
		);
		return false;
	}

	/** Each photo to where the recording was at its moment. */
	async function useSuggestions() {
		saving = true;
		const placed: string[] = [];
		for (const photo of suggested) {
			const { latitude, longitude, location } = photo.suggestion!;
			const ok = await send('place', {
				photos: [{ id: photo.id, is_video: photo.is_video }],
				latitude,
				longitude,
				location,
				write_back: writeBack
			});
			if (!ok) break;
			placed.push(photo.id);
		}
		saving = false;
		if (placed.length)
			addToast('success', $t('geotag.placed', { values: { count: placed.length } }));
		done(placed);
	}

	async function putOnMap() {
		if (!point) return;
		saving = true;
		const ids = selection.map((photo) => photo.id);
		const ok = await send('place', {
			photos: selection.map(({ id, is_video }) => ({ id, is_video })),
			latitude: point.lat,
			longitude: point.lng,
			...(place ? { location: place.id } : { location_name: placeName.trim() }),
			write_back: writeBack
		});
		saving = false;
		if (!ok) return;
		addToast('success', $t('geotag.placed', { values: { count: ids.length } }));
		point = null;
		done(ids);
	}

	async function putAway(days: number | null) {
		saving = true;
		const ids = selection.map((photo) => photo.id);
		const ok = await send('put-away', { asset_ids: ids, days });
		saving = false;
		if (ok) done(ids);
	}

	onMount(() => {
		try {
			writeBack = localStorage.getItem(WRITE_KEY) === 'yes';
		} catch {
			// Only a convenience: without storage it starts off.
		}
		if (data.hasImmich) void load();
	});

	function rememberWriteBack() {
		try {
			localStorage.setItem(WRITE_KEY, writeBack ? 'yes' : 'no');
		} catch {
			// As above.
		}
	}
</script>

<PageHeader
	title={$t('geotag.title')}
	icon={MapMarkerQuestion}
	subtitle={$t('geotag.subtitle')}
	trail={[{ label: $t('activities.title'), href: '/activities' }]}
/>

<div class="mx-auto max-w-7xl px-4 py-4 sm:px-6">
	{#if !data.hasImmich}
		<EmptyState
			icon={MapMarkerQuestion}
			title={$t('geotag.connect_title')}
			text={$t('geotag.connect_text')}
		>
			<a class="btn btn-primary" href="/settings?tab=integrations">{$t('geotag.connect')}</a>
		</EmptyState>
	{:else if loaded && photos.length === 0 && !next && !error}
		<EmptyState icon={CheckIcon} title={$t('geotag.empty_title')} text={$t('geotag.empty_text')} />
	{:else}
		{#if error}<p class="alert alert-error mb-4 text-sm" role="alert">{error}</p>{/if}
		<div class="grid gap-4 lg:grid-cols-[1fr_24rem]">
			<div>
				{#if photos.length > 0}
					<div class="mb-3">
						<SelectPhotos
							{photos}
							{chosen}
							label={$t('track_photos.picked', {
								values: { count: selection.length, total: photos.length }
							})}
						/>
					</div>
				{/if}
				<div class="grid grid-cols-3 gap-2 sm:grid-cols-4 xl:grid-cols-6">
					{#each photos as photo (photo.id)}
						<button
							type="button"
							aria-pressed={chosen.has(photo.id)}
							aria-label={photo.file_name}
							class={[
								'relative flex flex-col justify-start overflow-hidden rounded-lg border-2 text-start',
								chosen.has(photo.id) ? 'border-primary' : 'border-base-300'
							]}
							onclick={(event) => toggle(photo, event.shiftKey)}
						>
							<span class="relative block aspect-square w-full bg-base-200">
								<img
									src={photo.image_url}
									alt=""
									loading="lazy"
									class="h-full w-full object-cover"
								/>
								{#if photo.is_video}<VideoMark />{/if}
								{#if chosen.has(photo.id)}
									<CheckIcon
										class="absolute end-1 top-1 h-6 w-6 rounded-full bg-base-100 text-primary"
									/>
								{/if}
							</span>
							<span class="block w-full px-1.5 py-1 text-xs">
								{#if photo.taken}
									<span class="block">
										{formatDateInTimezone(photo.taken, localTimeZone(), dateFormat)}
									</span>
								{/if}
								{#if photo.suggestion}
									<span class="flex items-center gap-0.5 truncate font-medium text-primary">
										<MapMarker class="h-3.5 w-3.5 shrink-0" />{photo.suggestion.activity_name}
									</span>
								{/if}
							</span>
						</button>
					{/each}
				</div>
				{#if loading}
					<div class="flex justify-center py-8"><span class="loading loading-spinner"></span></div>
				{:else if next}
					<div class="flex justify-center py-4">
						<button type="button" class="btn" onclick={() => load(true)}>{$t('geotag.more')}</button
						>
					</div>
				{/if}
			</div>

			<aside
				class="h-fit space-y-4 rounded-box border border-base-300 bg-base-100 p-4 lg:sticky lg:top-40"
			>
				<h2 class="font-bold">
					{selection.length
						? $t('geotag.chosen', { values: { count: selection.length } })
						: $t('geotag.choose')}
				</h2>
				{#if suggested.length > 0}
					<button
						type="button"
						class="btn btn-primary w-full"
						disabled={saving}
						onclick={useSuggestions}
					>
						<MapMarker class="h-5 w-5" />{$t('geotag.use_suggestions')}
					</button>
				{/if}
				<div>
					<p class="mb-2 text-sm text-base-content/70">{$t('geotag.map_hint')}</p>
					<DetailMap {center} zoom={opening} mapClass="h-64 w-full" bind:basemapType>
						<MapEvents
							onclick={(event: any) => (point = { lat: event.lngLat.lat, lng: event.lngLat.lng })}
						/>
						{#if point}
							<Marker lngLat={[point.lng, point.lat]}>
								<MapMarker class="h-8 w-8 -translate-y-1/2 text-error" />
							</Marker>
						{/if}
					</DetailMap>
				</div>
				{#if point}
					<OwnPlaceField
						id="geotag-place"
						label={$t('geotag.place')}
						hint={false}
						bind:name={placeName}
						bind:place
					/>
				{/if}
				<label class="flex items-start gap-2 text-sm">
					<input
						type="checkbox"
						class="checkbox checkbox-sm mt-0.5"
						bind:checked={writeBack}
						onchange={rememberWriteBack}
					/>
					<span>
						{$t('geotag.write_back')}
						<span class="block text-xs text-base-content/70">{$t('geotag.write_back_hint')}</span>
					</span>
				</label>
				<button
					type="button"
					class="btn w-full"
					disabled={saving || !point || selection.length === 0}
					onclick={putOnMap}
				>
					{$t('geotag.put_here')}
				</button>
				<div class="grid grid-cols-2 gap-2 border-t border-base-300 pt-4">
					<button
						type="button"
						class="btn btn-sm"
						disabled={saving || selection.length === 0}
						onclick={() => putAway(30)}
					>
						{$t('geotag.snooze')}
					</button>
					<button
						type="button"
						class="btn btn-sm"
						disabled={saving || selection.length === 0}
						onclick={() => putAway(null)}
					>
						{$t('geotag.dismiss')}
					</button>
				</div>
			</aside>
		</div>
	{/if}
</div>
