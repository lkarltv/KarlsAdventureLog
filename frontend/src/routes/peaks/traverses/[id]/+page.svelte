<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import { GeoJSON, LineLayer, Marker } from 'svelte-maplibre';
	import { formatDistance, getActivityIcon, getElevation, normalizeBasemapType } from '#lib';
	import { dateFormatFromUser } from '#lib/dateFormat.js';
	import { formatDateInTimezone, localTimeZone } from '#lib/dateUtils.js';
	import { mountainApi } from '#lib/mountains.js';
	import type { LoggedActivity } from '#lib/types.js';
	import TrackCharts from '#lib/components/activities/TrackCharts.svelte';
	import { formatDuration } from '#lib/components/activities/activityForm.js';
	import TraverseDialog from '#lib/components/peaks/TraverseDialog.svelte';
	import DeleteWarning from '#lib/components/DeleteWarning.svelte';
	import DetailCard from '#lib/components/detail/DetailCard.svelte';
	import DetailMap from '#lib/components/detail/DetailMap.svelte';
	import DetailStat from '#lib/components/detail/DetailStat.svelte';
	import PageHeader from '#lib/components/shared/PageHeader.svelte';
	import type { PageData } from './$types';
	import ChartIcon from '~icons/mdi/chart-areaspline';
	import DeleteIcon from '~icons/mdi/delete-outline';
	import ListIcon from '~icons/mdi/format-list-numbered';
	import Pencil from '~icons/mdi/pencil';
	import RouteIcon from '~icons/mdi/map-marker-path';

	let { data }: { data: PageData } = $props();

	const traverse = $derived(data.traverse);
	const series = $derived(data.series);
	const activities = $derived(traverse.activities as unknown as LoggedActivity[]);
	const units = $derived(page.data.user?.measurement_system ?? 'metric');
	const dateFormat = $derived(dateFormatFromUser(page.data?.user));
	const elevationUnit = $derived(units === 'imperial' ? 'ft' : 'm');
	const elevation = (meters: number) => String(getElevation(units, meters));

	// Two shades in turn: where one recording ends and the next begins is what matters.
	const COLORS = ['#e4572e', '#2e6fe4'];
	const line = $derived(
		series
			? series.longitude.map((lon, index) => [lon, series.latitude[index]] as [number, number])
			: []
	);
	const parts = $derived(
		(series?.parts ?? []).map((part, index, all) => ({
			...part,
			points: line.slice(part.start, all[index + 1]?.start ?? line.length)
		}))
	);

	let cursor = $state<number | null>(null);
	let editing = $state(false);
	let deleting = $state(false);
	let basemapType = $state('default');
	$effect.pre(() => {
		basemapType = normalizeBasemapType(page.data.user?.map_style);
	});
</script>

<PageHeader
	title={traverse.name}
	icon={RouteIcon}
	trail={[
		{ label: $t('peaks.title'), href: '/peaks' },
		{ label: $t('peaks.traverses'), href: '/peaks?tab=traverses' }
	]}
>
	{#snippet actions()}
		<button type="button" class="btn btn-primary btn-sm" onclick={() => (editing = true)}>
			<Pencil class="h-4 w-4" />{$t('detail.edit')}
		</button>
		<button
			type="button"
			class="btn btn-square btn-ghost btn-sm text-error"
			aria-label={$t('peaks.delete_traverse')}
			title={$t('peaks.delete_traverse')}
			onclick={() => (deleting = true)}
		>
			<DeleteIcon class="h-5 w-5" />
		</button>
	{/snippet}
</PageHeader>

<div class="mx-auto max-w-7xl space-y-4 px-4 py-4 sm:px-6">
	{#if traverse.notes}<p class="whitespace-pre-line">{traverse.notes}</p>{/if}
	<div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
		<DetailStat
			label={$t('adventures.distance')}
			value={formatDistance(units, traverse.totals.distance)}
		/>
		<DetailStat
			label={$t('adventures.elevation_gain')}
			value={elevation(traverse.totals.elevation_gain)}
			unit={elevationUnit}
		/>
		<DetailStat
			label={$t('adventures.moving_time')}
			value={formatDuration(traverse.totals.moving_seconds)}
		/>
		{#if traverse.totals.highest != null}
			<DetailStat
				label={$t('activities.highest_point')}
				value={elevation(traverse.totals.highest)}
				unit={elevationUnit}
			/>
		{/if}
	</div>

	{#if series && line.length > 1}
		<div class="grid gap-4 lg:grid-cols-2">
			<DetailMap
				center={line[0]}
				fitPoints={line}
				mapClass="h-80 w-full lg:h-full lg:min-h-112"
				bind:basemapType
			>
				{#each parts as part, index (part.activity)}
					<GeoJSON
						data={{
							type: 'Feature',
							properties: {},
							geometry: { type: 'LineString', coordinates: part.points }
						}}
					>
						<LineLayer
							layout={{ 'line-cap': 'round', 'line-join': 'round' }}
							paint={{ 'line-color': COLORS[index % 2], 'line-width': 4, 'line-opacity': 0.9 }}
						/>
					</GeoJSON>
					{#if part.points.length > 0}
						<Marker lngLat={part.points[0]}>
							<span
								class="flex h-6 w-6 items-center justify-center rounded-full border-2 border-white text-xs font-bold text-white shadow"
								style:background-color={COLORS[index % 2]}>{index + 1}</span
							>
						</Marker>
					{/if}
				{/each}
				{#if cursor != null && line[cursor]}
					<Marker lngLat={line[cursor]}>
						<span class="block h-4 w-4 rounded-full border-2 border-base-100 bg-primary shadow-md"
						></span>
					</Marker>
				{/if}
			</DetailMap>
			<DetailCard title={$t('activities.charts')} icon={ChartIcon}>
				<TrackCharts
					{series}
					measurementSystem={units}
					bind:cursor
					breaks={parts.slice(1).map((part) => part.start)}
				/>
			</DetailCard>
		</div>
	{/if}

	<DetailCard title={$t('peaks.recordings')} icon={ListIcon}>
		<ol class="divide-y divide-base-300">
			{#each activities as activity (activity.id)}
				<li class="flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5">
					<span aria-hidden="true">{getActivityIcon(activity.sport_type)}</span>
					<a class="link link-hover min-w-0 flex-1 font-medium" href="/activities/{activity.id}">
						{activity.name}
					</a>
					<span class="text-sm text-base-content/70">
						{[
							activity.start_date &&
								formatDateInTimezone(
									activity.start_date,
									activity.timezone || localTimeZone(),
									dateFormat
								),
							activity.distance && formatDistance(units, activity.distance),
							activity.elevation_gain && `↑ ${elevation(activity.elevation_gain)} ${elevationUnit}`
						]
							.filter(Boolean)
							.join(' · ')}
					</span>
				</li>
			{/each}
		</ol>
	</DetailCard>
</div>

{#if editing}
	<TraverseDialog
		{traverse}
		onSaved={() => {
			editing = false;
			void invalidateAll();
		}}
		onClose={() => (editing = false)}
	/>
{/if}

{#if deleting}
	<DeleteWarning
		title={$t('peaks.delete_traverse')}
		button_text={$t('adventures.delete')}
		description={$t('peaks.delete_traverse_text')}
		is_delete
		on:close={() => (deleting = false)}
		on:confirm={async () => {
			if (await mountainApi('DELETE', `traverses/${traverse.id}/`))
				await goto('/peaks?tab=traverses');
		}}
	/>
{/if}
