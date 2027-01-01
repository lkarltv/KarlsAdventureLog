<!--
	A track on the map with its photos and its charts. The cursor is one for both: over the charts,
	along the track or on a photo. Filling the screen, it is a presentation: the charts fold out below
	the map controls, and a click opens the photo in a window of its own.
-->
<script lang="ts">
	import { onMount, untrack, type Snippet } from 'svelte';
	import { MapEvents, Marker, type MapMoveEvent } from 'svelte-maplibre';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import type { ContentImage } from '#lib/types.js';
	import DetailCard from '#lib/components/detail/DetailCard.svelte';
	import DetailMap from '#lib/components/detail/DetailMap.svelte';
	import FloatingWindow from '#lib/components/shared/FloatingWindow.svelte';
	import VideoMark from '#lib/components/VideoMark.svelte';
	import TrackCharts, { type ChartKey, type TrackSeries } from './TrackCharts.svelte';
	import TrackEnds from './TrackEnds.svelte';
	import TrackPhotoMarker from './TrackPhotoMarker.svelte';
	import { CLOSED, closestPoint, closestSpot, followed, picked } from './trackChart.js';
	import ChartIcon from '~icons/mdi/chart-areaspline';
	import ChevronLeft from '~icons/mdi/chevron-left';
	import ChevronRight from '~icons/mdi/chevron-right';
	import PinIcon from '~icons/mdi/pin-outline';
	import UnpinIcon from '~icons/mdi/pin-off';

	interface Props {
		series: TrackSeries;
		line: [number, number][];
		measurementSystem?: 'metric' | 'imperial';
		basemapType?: string;
		images?: ContentImage[];
		/** A click on a photo while the map does not fill the screen, by its place in `images`. */
		onOpenPhoto?: (index: number) => void;
		/** Where another recording begins, by position in the series. */
		breaks?: number[];
		/** The parts of the line a photo can be from, when it crosses itself on another day. */
		spansOf?: (image: ContentImage) => [number, number][];
		/** The line itself. */
		children?: Snippet;
	}

	let {
		series,
		line,
		measurementSystem = 'metric',
		basemapType = $bindable('default'),
		images = [],
		onOpenPhoto,
		breaks = [],
		spansOf,
		children
	}: Props = $props();

	let cursor = $state<number | null>(null);
	let fullscreen = $state(false);

	function placed(image: ContentImage) {
		const spans = spansOf?.(image);
		return spans?.length ? spans : undefined;
	}
	/** The photos that have a place, in the order of the way. */
	const spots = $derived(
		images
			.map((image, index) => ({ image, index, id: image.id }))
			.filter(({ image }) => image.latitude != null && image.longitude != null)
			.map((spot) => ({
				...spot,
				at: closestPoint(
					line,
					Number(spot.image.longitude),
					Number(spot.image.latitude),
					placed(spot.image)
				)
			}))
			.sort((a, b) => a.at - b.at)
	);
	const marks = $derived(spots.map(({ at }) => at));

	/** The photo under the pointer, else the one the cursor is at, within two hundredths of the way. */
	let pointed = $state<string | null>(null);
	const active = $derived.by(() => {
		if (pointed || cursor == null) return pointed;
		const near = closestSpot(spots, series.distance, cursor, (series.distance.at(-1) ?? 0) / 50);
		// Of several at one spot it is the one shown, or stepping back would always end at the first.
		const open = spots.find(({ id }) => id === photo.shown);
		return (open && open.at === near?.at ? open : near)?.id ?? null;
	});
	const size = $derived((64 * (page.data.user?.track_photo_size ?? 150)) / 100);

	/** Near the line the cursor follows the pointer, as it does over the charts. */
	const REACH = 30;
	function along(event: MapMoveEvent) {
		const pointer = event as unknown as {
			lngLat: { lng: number; lat: number };
			point: { x: number; y: number };
			originalEvent: MouseEvent;
			target: { project: (at: [number, number]) => { x: number; y: number } };
		};
		if (pointer.originalEvent.buttons) return;
		const over = pointer.originalEvent.target;
		if (over instanceof Element && over.closest('.maplibregl-marker button')) return;
		const at = closestPoint(line, pointer.lngLat.lng, pointer.lngLat.lat);
		const spot = pointer.target.project(line[at]);
		const gap = Math.hypot(spot.x - pointer.point.x, spot.y - pointer.point.y);
		cursor = gap <= REACH ? at : null;
	}

	// -- filling the screen

	const KEYS: ChartKey[] = ['elevation', 'heart_rate', 'speed'];
	const LABELS = {
		elevation: 'activities.chart_elevation',
		heart_rate: 'activities.chart_heart_rate',
		speed: 'activities.chart_speed'
	};
	const REMEMBER = 'track-presentation';
	const available = $derived(
		KEYS.filter((key) => series[key].filter((value) => value != null).length > 1)
	);
	let charts = $state<{ open: boolean; shown: ChartKey[] }>({ open: true, shown: ['elevation'] });
	onMount(() => {
		try {
			const saved = JSON.parse(localStorage.getItem(REMEMBER) ?? 'null');
			if (Array.isArray(saved?.shown)) charts = { open: Boolean(saved.open), shown: saved.shown };
		} catch {
			// Then it starts with the elevation.
		}
	});
	function show(next: typeof charts) {
		charts = next;
		try {
			localStorage.setItem(REMEMBER, JSON.stringify(next));
		} catch {
			// It is only forgotten.
		}
	}
	const toggle = (key: ChartKey) =>
		show({
			open: true,
			shown: charts.shown.includes(key)
				? charts.shown.filter((other) => other !== key)
				: [...charts.shown, key]
		});

	let photo = $state.raw(CLOSED);
	$effect(() => {
		const id = active;
		untrack(() => (photo = followed(photo, id)));
	});
	$effect(() => {
		if (!fullscreen) photo = CLOSED;
	});
	const shown = $derived(spots.findIndex(({ id }) => id === photo.shown));
	const spot = $derived(spots[shown]);

	function pickSpot(at: number, touch: boolean) {
		const found = spots.find(({ id }) => id === active) ?? closestSpot(spots, series.distance, at);
		if (found) photo = picked(photo, found.id, touch);
	}
	function step(by: number) {
		const next = spots[(shown + by + spots.length) % spots.length];
		photo = { ...photo, shown: next.id, picked: next.id };
		cursor = next.at;
	}
</script>

<div class="grid grid-cols-1 gap-4 lg:grid-cols-2">
	<div
		class="grid min-w-0 grid-cols-1"
		role="presentation"
		onpointerleave={(event) => event.pointerType === 'mouse' && (cursor = null)}
	>
		<DetailMap
			center={line[0]}
			fitPoints={line}
			mapClass="h-80 w-full lg:h-full lg:min-h-112"
			bind:basemapType
			bind:fullscreen
			extraControls={fullscreen ? chartsButton : undefined}
			overlay={fullscreen ? presentation : undefined}
			busyBelow={fullscreen && charts.open}
		>
			{@render children?.()}
			<MapEvents onmousemove={along} />
			{#each spots as { image, index, id, at } (id)}
				<TrackPhotoMarker
					{image}
					label={$t('images.position', { values: { n: index + 1, total: images.length } })}
					{size}
					grown={active === id}
					marked={photo.shown === id}
					onEnter={() => {
						pointed = id;
						cursor = at;
					}}
					onLeave={() => (pointed = null)}
					onPick={(touch) =>
						fullscreen ? (photo = picked(photo, id, touch)) : onOpenPhoto?.(index)}
				/>
			{/each}
			<TrackEnds start={line[0]} finish={line[line.length - 1]} />
			{#if cursor != null && line[cursor]}
				<Marker lngLat={line[cursor]} class="pointer-events-none">
					<span
						class="block h-4 w-4 rounded-full border-2 border-base-100 bg-primary shadow-md"
						data-testid="track-cursor"
					></span>
				</Marker>
			{/if}
		</DetailMap>
	</div>
	<DetailCard title={$t('activities.charts')} icon={ChartIcon}>
		<TrackCharts
			{series}
			{measurementSystem}
			bind:cursor
			photoMarks={marks}
			litMarks={spots.filter(({ id }) => id === active).map(({ at }) => at)}
			{breaks}
		/>
	</DetailCard>
</div>

{#snippet chartsButton(look: string)}
	<button
		type="button"
		class={[look, 'rounded-s-xl', charts.open && 'text-primary']}
		aria-expanded={charts.open}
		aria-label={$t('track_map.charts')}
		title={$t('track_map.charts')}
		onclick={() => show({ ...charts, open: !charts.open })}
	>
		<ChartIcon class="h-5 w-5" />
	</button>
{/snippet}

{#snippet presentation()}
	{#if charts.open}
		<div
			class="pointer-events-auto absolute end-3 top-14 z-10 max-h-[calc(100%-5rem)] w-[30rem] max-w-[calc(100%-1.5rem)] overflow-y-auto rounded-xl border border-base-300 bg-base-100/90 p-3 shadow-md backdrop-blur-lg max-sm:top-16"
		>
			<div class="flex flex-wrap gap-2" role="group" aria-label={$t('track_map.charts')}>
				{#each available as key (key)}
					<button
						type="button"
						class={['btn btn-xs', charts.shown.includes(key) ? 'btn-primary' : 'btn-outline']}
						aria-pressed={charts.shown.includes(key)}
						onclick={() => toggle(key)}>{$t(LABELS[key])}</button
					>
				{/each}
			</div>
			{#if charts.shown.length > 0}
				<div class="mt-2">
					<TrackCharts
						{series}
						{measurementSystem}
						bind:cursor
						photoMarks={marks}
						litMarks={spots
							.filter(({ id }) => id === active || id === photo.shown)
							.map(({ at }) => at)}
						{breaks}
						only={charts.shown}
						onPick={spots.length > 0 ? pickSpot : undefined}
					/>
				</div>
			{/if}
		</div>
	{/if}
	{#if spot}
		<div class="absolute inset-0 z-30">
			<FloatingWindow
				title={$t('images.position', { values: { n: shown + 1, total: spots.length } })}
				remember="track-photo-window"
				onClose={() => (photo = CLOSED)}
				onStep={spots.length > 1 ? step : undefined}
			>
				{#snippet actions()}
					{#if spots.length > 1}
						<button
							type="button"
							class="btn btn-square btn-ghost btn-sm"
							aria-label={$t('images.previous')}
							title={$t('images.previous')}
							onclick={() => step(-1)}><ChevronLeft class="h-5 w-5 rtl:rotate-180" /></button
						>
						<button
							type="button"
							class="btn btn-square btn-ghost btn-sm"
							aria-label={$t('images.next')}
							title={$t('images.next')}
							onclick={() => step(1)}><ChevronRight class="h-5 w-5 rtl:rotate-180" /></button
						>
					{/if}
					<button
						type="button"
						class={['btn btn-sm gap-1', photo.pinned ? 'btn-primary' : 'btn-ghost']}
						onclick={() => (photo = { ...photo, pinned: !photo.pinned, picked: null })}
					>
						{#if photo.pinned}
							<UnpinIcon class="h-4 w-4" />{$t('track_map.unpin')}
						{:else}
							<PinIcon class="h-4 w-4" />{$t('track_map.pin')}
						{/if}
					</button>
				{/snippet}
				<div class="absolute inset-0 flex items-center justify-center bg-base-200">
					{#if spot.image.video && photo.pinned}
						{#key spot.id}
							<!-- svelte-ignore a11y_media_has_caption -->
							<video
								src={spot.image.video}
								poster={spot.image.image}
								controls
								autoplay
								playsinline
								class="absolute inset-x-0 top-0 h-[calc(100%-1.75rem)] w-full object-contain"
							></video>
						{/key}
					{:else if spot.image.video}
						<button
							type="button"
							class="relative h-full w-full"
							aria-label={$t('track_map.play')}
							onclick={() => (photo = { ...photo, pinned: true })}
						>
							<img src={spot.image.image} alt="" class="h-full w-full object-contain" />
							<VideoMark />
						</button>
					{:else}
						<img src={spot.image.image} alt="" class="h-full w-full object-contain" />
					{/if}
				</div>
			</FloatingWindow>
		</div>
	{/if}
{/snippet}
