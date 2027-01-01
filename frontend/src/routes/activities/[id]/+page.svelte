<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import { GeoJSON, LineLayer, Marker } from 'svelte-maplibre';
	import {
		formatDistance,
		getActivityColor,
		getActivityIcon,
		getActivityLabel,
		getElevation,
		normalizeBasemapType
	} from '#lib';
	import { dateFormatFromUser } from '#lib/dateFormat.js';
	import { formatDateInTimezone, localTimeZone } from '#lib/dateUtils.js';
	import { addToast } from '#lib/toasts.js';
	import type { Activity } from '#lib/types.js';
	import ActivityComposer from '#lib/components/activities/ActivityComposer.svelte';
	import GradeBadge from '#lib/components/activities/GradeBadge.svelte';
	import TrackCharts from '#lib/components/activities/TrackCharts.svelte';
	import TrackPhotosDialog from '#lib/components/activities/TrackPhotosDialog.svelte';
	import {
		formatDuration,
		metersPerSecondToSpeed,
		parseDuration
	} from '#lib/components/activities/activityForm.js';
	import SessionClimbs from '#lib/components/climbing/SessionClimbs.svelte';
	import TrackPeaks from '#lib/components/peaks/TrackPeaks.svelte';
	import DeleteWarning from '#lib/components/DeleteWarning.svelte';
	import DetailCard from '#lib/components/detail/DetailCard.svelte';
	import DetailHeader from '#lib/components/detail/DetailHeader.svelte';
	import DetailMap from '#lib/components/detail/DetailMap.svelte';
	import DetailPhotos from '#lib/components/detail/DetailPhotos.svelte';
	import DetailStat from '#lib/components/detail/DetailStat.svelte';
	import ImageDisplayModal from '#lib/components/ImageDisplayModal.svelte';
	import { makeCover } from '#lib/cover.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import type { PageData } from './$types';
	import ChartIcon from '~icons/mdi/chart-areaspline';
	import DeleteIcon from '~icons/mdi/delete-outline';
	import ImageMultiple from '~icons/mdi/image-multiple-outline';
	import ImagePlus from '~icons/mdi/image-plus';
	import MapMarker from '~icons/mdi/map-marker';
	import Pencil from '~icons/mdi/pencil';

	let { data }: { data: PageData } = $props();

	const activity = $derived(data.activity as Activity);
	const series = $derived(data.series);
	const units = $derived(page.data.user?.measurement_system ?? 'metric');
	const dateFormat = $derived(dateFormatFromUser(page.data?.user));
	const color = $derived(getActivityColor(activity.sport_type));
	const elevation = (meters: number) => String(getElevation(units, meters));
	const elevationUnit = $derived(units === 'imperial' ? 'ft' : 'm');

	const stats = $derived(
		[
			activity.distance && {
				label: $t('adventures.distance'),
				value: formatDistance(units, activity.distance)
			},
			activity.elevation_gain && {
				label: $t('adventures.elevation_gain'),
				value: elevation(activity.elevation_gain),
				unit: elevationUnit
			},
			activity.moving_time && {
				label: $t('adventures.moving_time'),
				value: formatDuration(parseDuration(activity.moving_time))
			},
			activity.elapsed_time && {
				label: $t('adventures.elapsed_time'),
				value: formatDuration(parseDuration(activity.elapsed_time))
			},
			activity.elev_high && {
				label: $t('activities.highest_point'),
				value: elevation(activity.elev_high),
				unit: elevationUnit
			},
			activity.average_speed && {
				label: $t('adventures.average_speed'),
				value: String(metersPerSecondToSpeed(activity.average_speed, units)),
				unit: units === 'imperial' ? 'mph' : 'km/h'
			},
			activity.average_heart_rate && {
				label: $t('activities.average_heart_rate'),
				value: String(Math.round(activity.average_heart_rate)),
				unit: 'bpm'
			},
			activity.calories && {
				label: $t('adventures.calories'),
				value: String(Math.round(activity.calories)),
				unit: 'kcal'
			}
		].filter((stat): stat is { label: string; value: string; unit?: string } => Boolean(stat))
	);

	// -- the track, and what is on it

	const line = $derived(
		series
			? series.longitude.map((lon, index) => [lon, series.latitude[index]] as [number, number])
			: []
	);
	const track = $derived({
		type: 'Feature' as const,
		properties: {},
		geometry: { type: 'LineString' as const, coordinates: line }
	});
	let cursor = $state<number | null>(null);
	let basemapType = $state('default');
	$effect.pre(() => {
		basemapType = normalizeBasemapType(page.data.user?.map_style);
	});

	const pinned = $derived(
		data.images
			.map((image, index) => ({ image, index }))
			.filter(({ image }) => image.latitude != null && image.longitude != null)
	);
	/** How far along the track each photo is, by the closest point. */
	const photoMarks = $derived(
		series
			? pinned.map(({ image }) => {
					let best = 0;
					let closest = Infinity;
					const shrink = Math.cos((image.latitude! * Math.PI) / 180);
					for (let i = 0; i < line.length; i++) {
						const gap =
							(line[i][1] - image.latitude!) ** 2 + ((line[i][0] - image.longitude!) * shrink) ** 2;
						if (gap < closest) [best, closest] = [i, gap];
					}
					return series.distance[best];
				})
			: []
	);
	/** The photo the cursor is at, within two hundredths of the way. */
	const near = $derived.by(() => {
		if (cursor == null || !series || photoMarks.length === 0) return null;
		const here = series.distance[cursor];
		const reach = (series.distance.at(-1) ?? 0) / 50;
		let best: number | null = null;
		photoMarks.forEach((mark, index) => {
			const gap = Math.abs(mark - here);
			if (gap <= reach && (best == null || gap < Math.abs(photoMarks[best] - here))) best = index;
		});
		return best == null ? null : pinned[best].image.id;
	});

	let openAt = $state<number | null>(null);
	let finding = $state(false);
	let editing = $state.raw<Activity | null>(null);
	let deleting = $state(false);
	const mine = $derived(Boolean(page.data.user) && activity.user === page.data.user?.uuid);

	async function edit() {
		const response = await fetch(`/api/activities/${activity.id}/`).catch(() => null);
		if (response?.ok) editing = await response.json();
		else addToast('error', $t('activities.open_failed'));
	}

	async function remove() {
		const response = await fetch(`/api/activities/${activity.id}/`, { method: 'DELETE' }).catch(
			() => null
		);
		if (response?.ok) await goto('/activities');
		else {
			deleting = false;
			addToast('error', $t('activities.delete_failed'));
		}
	}
</script>

<svelte:head>
	<title>{activity.name} · AdventureLog</title>
</svelte:head>

<DetailHeader
	title={activity.name}
	emoji={getActivityIcon(activity.sport_type)}
	images={data.images}
	onOpenImage={(index) => (openAt = index)}
>
	{#snippet chips()}
		<span class="badge badge-outline">{getActivityLabel(activity.sport_type)}</span>
		<GradeBadge
			grade={activity.grade}
			system={activity.grade_system}
			french={activity.grade_french}
		/>
		{#if activity.start_date}
			<span class="text-sm text-base-content/70">
				{formatDateInTimezone(
					activity.start_date,
					activity.timezone || localTimeZone(),
					dateFormat
				)}
			</span>
		{/if}
		{#if activity.visit_location}
			<a
				class="link link-primary inline-flex items-center gap-1 text-sm"
				href="/locations/{activity.visit_location}"
			>
				<MapMarker class="h-4 w-4" />{$t('activities.open_place')}
			</a>
		{:else if activity.day_collection}
			<a class="link link-primary text-sm" href="/collections/{activity.day_collection}">
				{$t('activities.open_trip')}
			</a>
		{/if}
	{/snippet}
	{#snippet actions()}
		{#if mine}
			<button type="button" class="btn btn-primary btn-sm" onclick={edit}>
				<Pencil class="h-4 w-4" />{$t('activities.edit_activity')}
			</button>
			<button
				type="button"
				class="btn btn-square btn-ghost btn-sm text-error"
				aria-label={$t('activities.delete_activity')}
				title={$t('activities.delete_activity')}
				onclick={() => (deleting = true)}
			>
				<DeleteIcon class="h-5 w-5" />
			</button>
		{/if}
	{/snippet}
</DetailHeader>

<div class="mx-auto max-w-7xl space-y-4 px-4 py-4 sm:px-6">
	{#if stats.length > 0}
		<div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
			{#each stats as stat (stat.label)}
				<DetailStat label={stat.label} value={stat.value} unit={stat.unit} />
			{/each}
		</div>
	{/if}

	{#if series && line.length > 1}
		<div class="grid gap-4 lg:grid-cols-2">
			<DetailMap
				center={line[0]}
				fitPoints={line}
				mapClass="h-80 w-full lg:h-full lg:min-h-112"
				bind:basemapType
			>
				<GeoJSON data={track}>
					<LineLayer
						layout={{ 'line-cap': 'round', 'line-join': 'round' }}
						paint={{ 'line-color': color, 'line-width': 4, 'line-opacity': 0.9 }}
					/>
				</GeoJSON>
				{#each pinned as { image, index } (image.id)}
					<Marker lngLat={[Number(image.longitude), Number(image.latitude)]}>
						<button
							type="button"
							class={[
								'block overflow-hidden rounded-full border-2 border-base-100 shadow-md transition-all',
								near === image.id ? 'z-10 h-16 w-16 ring-2 ring-primary' : 'h-8 w-8'
							]}
							aria-label={$t('images.position', {
								values: { n: index + 1, total: data.images.length }
							})}
							onclick={() => (openAt = index)}
						>
							<img src={image.image} alt="" class="h-full w-full object-cover" loading="lazy" />
						</button>
					</Marker>
				{/each}
				{#if cursor != null}
					<Marker lngLat={line[cursor]}>
						<span
							class="block h-4 w-4 rounded-full border-2 border-base-100 bg-primary shadow-md"
							data-testid="track-cursor"
						></span>
					</Marker>
				{/if}
			</DetailMap>
			<DetailCard title={$t('activities.charts')} icon={ChartIcon}>
				<TrackCharts {series} measurementSystem={units} bind:cursor {photoMarks} />
			</DetailCard>
		</div>
	{:else}
		<p class="rounded-box border border-base-300 bg-base-100 p-6 text-center text-base-content/70">
			{$t('activities.no_track')}
		</p>
	{/if}

	{#if mine && series}
		{#key activity.id}
			<TrackPeaks
				activity={activity.id}
				timezone={activity.timezone || localTimeZone()}
				look={[
					'Hike',
					'TrailRun',
					'Mountaineering',
					'ViaFerrata',
					'Snowshoe',
					'BackcountrySki'
				].includes(activity.sport_type ?? '')}
			/>
		{/key}
	{/if}

	{#if mine && activity.visit_location}
		{#key activity.id}
			<SessionClimbs
				activity={activity.id}
				location={activity.visit_location}
				climbing={[
					'RockClimbing',
					'Bouldering',
					'ViaFerrata',
					'IceClimbing',
					'Mountaineering'
				].includes(activity.sport_type ?? '')}
			/>
		{/key}
	{/if}

	{#if activity.visit && (data.images.length > 0 || (mine && data.hasImmich && series))}
		<DetailCard title={$t('adventures.photos')} icon={ImageMultiple}>
			{#snippet actions()}
				{#if mine && data.hasImmich && series}
					<button type="button" class="btn btn-sm" onclick={() => (finding = true)}>
						<ImagePlus class="h-4 w-4" />{$t('track_photos.find')}
					</button>
				{/if}
			{/snippet}
			{#if data.images.length > 0}
				<DetailPhotos
					images={data.images}
					name={activity.name}
					columns={4}
					onOpen={(index) => (openAt = index)}
				/>
			{:else}
				<p class="text-sm text-base-content/70">{$t('track_photos.empty')}</p>
			{/if}
		</DetailCard>
	{/if}
</div>

{#if openAt !== null}
	<ImageDisplayModal
		images={data.images}
		initialIndex={openAt}
		name={activity.name}
		onMakeCover={mine ? (image) => makeCover(image) : undefined}
		on:close={() => (openAt = null)}
	/>
{/if}

{#if finding}
	<TrackPhotosDialog
		activityId={activity.id}
		{units}
		onAdded={() => {
			finding = false;
			void invalidateAll();
		}}
		onClose={() => (finding = false)}
	/>
{/if}

{#if editing}
	<AppDialog
		size="lg"
		title={$t('activities.edit_activity')}
		icon={Pencil}
		onClose={() => (editing = null)}
	>
		<ActivityComposer
			activity={editing}
			timezone={editing.timezone}
			measurementSystem={units}
			onSaved={() => {
				editing = null;
				void invalidateAll();
			}}
			onCancel={() => (editing = null)}
		/>
	</AppDialog>
{/if}

{#if deleting}
	<DeleteWarning
		title={$t('activities.delete_activity')}
		button_text={$t('adventures.delete')}
		description={$t('activities.delete_confirm')}
		is_delete
		on:close={() => (deleting = false)}
		on:confirm={remove}
	/>
{/if}
