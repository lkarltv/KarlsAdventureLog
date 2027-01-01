<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import { GeoJSON, LineLayer, Marker } from 'svelte-maplibre';
	import {
		formatDistance,
		getActivityIcon,
		getActivityLabel,
		getElevation,
		normalizeBasemapType
	} from '#lib';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import { localTimeZone } from '#lib/dateUtils.js';
	import {
		dayColor,
		seriesOf,
		spansOf,
		sportsOf,
		type EpicDay,
		type EpicPhoto
	} from '#lib/epics.js';
	import type { LoggedActivity } from '#lib/types.js';
	import { mountainApi } from '#lib/mountains.js';
	import { formatDuration, parseDuration } from '#lib/components/activities/activityForm.js';
	import GradeBadge from '#lib/components/activities/GradeBadge.svelte';
	import TrackMap from '#lib/components/activities/TrackMap.svelte';
	import DeleteWarning from '#lib/components/DeleteWarning.svelte';
	import DetailCard from '#lib/components/detail/DetailCard.svelte';
	import DetailHeader from '#lib/components/detail/DetailHeader.svelte';
	import DetailPhotos from '#lib/components/detail/DetailPhotos.svelte';
	import DetailStat from '#lib/components/detail/DetailStat.svelte';
	import EpicDialog from '#lib/components/epics/EpicDialog.svelte';
	import ImageDisplayModal from '#lib/components/ImageDisplayModal.svelte';
	import type { PageData } from './$types';
	import DeleteIcon from '~icons/mdi/delete-outline';
	import EpicIcon from '~icons/mdi/flag-variant';
	import ImageMultiple from '~icons/mdi/image-multiple-outline';
	import ListIcon from '~icons/mdi/format-list-numbered';
	import Pencil from '~icons/mdi/pencil';

	let { data }: { data: PageData } = $props();

	const epic = $derived(data.epic);
	const units = $derived(page.data.user?.measurement_system ?? 'metric');
	const dateFormat = $derived(dateFormatFromUser(page.data?.user));
	const elevationUnit = $derived(units === 'imperial' ? 'ft' : 'm');
	const elevation = (meters: number) => String(getElevation(units, meters));

	const nameOf = (day: EpicDay) =>
		day.number == null ? $t('epics.undated') : $t('epics.day', { values: { n: day.number } });

	// -- one day, or all of them; the address remembers which

	const chosen = $derived.by(() => {
		const wanted = Number(page.url.searchParams.get('day'));
		const index = epic.days.findIndex((day) => day.number === wanted);
		return index >= 0 ? index : null;
	});
	const choose = (day: EpicDay | null) =>
		goto(day?.number == null ? page.url.pathname : `?day=${day.number}`, {
			reset: false,
			replace: true
		});
	const days = $derived(
		epic.days
			.map((day, index) => ({ day, color: dayColor(index), index }))
			.filter(({ index }) => chosen == null || index === chosen)
	);
	const shown = $derived(new Set(days.flatMap(({ day }) => day.activities)));
	const colors = $derived(
		new Map(
			epic.days.flatMap((day, index) =>
				day.activities.map((id) => [id, { color: dayColor(index), number: day.number }] as const)
			)
		)
	);
	const byId = $derived(new Map(epic.activities.map((activity) => [activity.id, activity])));
	const totals = $derived(chosen == null ? epic.totals : epic.days[chosen].totals);

	const series = $derived(data.series && seriesOf(data.series, shown));
	const line = $derived(
		series
			? series.longitude.map((lon, index) => [lon, series.latitude[index]] as [number, number])
			: []
	);
	const parts = $derived(
		(series?.parts ?? []).map((part, index, all) => ({
			...part,
			...colors.get(part.activity)!,
			points: line.slice(part.start, all[index + 1]?.start ?? line.length)
		}))
	);
	const images = $derived(
		(data.images as EpicPhoto[]).filter((image) => image.activities.some((id) => shown.has(id)))
	);

	const stats = $derived(
		[
			{ label: $t('adventures.distance'), value: formatDistance(units, totals.distance) },
			{
				label: $t('adventures.elevation_gain'),
				value: elevation(totals.elevation_gain),
				unit: elevationUnit
			},
			{
				label: $t('adventures.moving_time'),
				value: formatDuration(totals.moving_seconds) || '–'
			},
			totals.highest != null && {
				label: $t('activities.highest_point'),
				value: elevation(totals.highest),
				unit: elevationUnit
			},
			{
				label: $t('epics.activities'),
				value: String(totals.count)
			},
			totals.calories > 0 && {
				label: $t('adventures.calories'),
				value: String(Math.round(totals.calories)),
				unit: 'kcal'
			}
		].filter((stat): stat is { label: string; value: string; unit?: string } => Boolean(stat))
	);
	const when = $derived.by(() => {
		const dated = epic.days.filter((day) => day.date);
		if (dated.length === 0) return '';
		return [...new Set([dated[0].date!, dated.at(-1)!.date!])]
			.map((date) => formatDisplayDate(date, dateFormat))
			.join(' – ');
	});

	const startTime = (activity: LoggedActivity) =>
		new Date(activity.start_date!).toLocaleTimeString(undefined, {
			hour: '2-digit',
			minute: '2-digit',
			timeZone: activity.timezone || localTimeZone()
		});

	/** In the photos of all days: the banner shows those whatever day is open. */
	let openAt = $state<number | null>(null);
	const openPhoto = (index: number) =>
		(openAt = data.images.findIndex((image) => image.id === images[index].id));
	let editing = $state(false);
	let deleting = $state(false);
	let basemapType = $state('default');
	$effect.pre(() => {
		basemapType = normalizeBasemapType(page.data.user?.map_style);
	});

	async function makeCover(image: { id: string }) {
		const saved = await mountainApi('PATCH', `epics/${epic.id}/`, { cover_image: image.id });
		if (saved) void invalidateAll();
		return Boolean(saved);
	}
</script>

<svelte:head>
	<title>{epic.name} · AdventureLog</title>
</svelte:head>

<DetailHeader
	title={epic.name}
	emoji="🏔️"
	images={data.images}
	onOpenImage={(index) => (openAt = index)}
>
	{#snippet chips()}
		<a class="badge badge-primary gap-1" href="/epics">
			<EpicIcon class="h-3.5 w-3.5" />{$t('epics.epic')}
		</a>
		{#each sportsOf(epic.activities) as sport (sport)}
			<span class="badge badge-outline">{getActivityIcon(sport)} {getActivityLabel(sport)}</span>
		{/each}
		{#if when}<span class="text-sm text-base-content/70">{when}</span>{/if}
	{/snippet}
	{#snippet actions()}
		<button type="button" class="btn btn-primary btn-sm" onclick={() => (editing = true)}>
			<Pencil class="h-4 w-4" />{$t('epics.edit')}
		</button>
		<button
			type="button"
			class="btn btn-square btn-ghost btn-sm text-error"
			aria-label={$t('epics.delete')}
			title={$t('epics.delete')}
			onclick={() => (deleting = true)}
		>
			<DeleteIcon class="h-5 w-5" />
		</button>
	{/snippet}
</DetailHeader>

<div class="mx-auto max-w-7xl space-y-4 px-4 py-4 sm:px-6">
	{#if epic.notes}<p class="whitespace-pre-line">{epic.notes}</p>{/if}

	{#if epic.days.length > 1}
		<div
			class="-mx-4 flex gap-2 overflow-x-auto px-4 py-1 sm:mx-0 sm:px-0"
			role="group"
			aria-label={$t('epics.days')}
		>
			<button
				type="button"
				class={[
					'shrink-0 rounded-xl border px-4 py-2 text-start',
					chosen == null ? 'border-primary bg-primary/10' : 'border-base-300 bg-base-100'
				]}
				aria-pressed={chosen == null}
				onclick={() => choose(null)}
			>
				<span class="block font-semibold">{$t('epics.all_days')}</span>
				<span class="block text-xs text-base-content/70">
					{$t('epics.day_count', { values: { count: epic.days.length } })}
				</span>
			</button>
			{#each epic.days as day, index (index)}
				<button
					type="button"
					class={[
						'shrink-0 rounded-xl border px-4 py-2 text-start',
						chosen === index ? 'border-primary bg-primary/10' : 'border-base-300 bg-base-100'
					]}
					aria-pressed={chosen === index}
					disabled={day.number == null}
					onclick={() => choose(day)}
				>
					<span class="flex items-center gap-2 font-semibold">
						<span class="h-3 w-3 rounded-full" style:background-color={dayColor(index)}></span>
						{nameOf(day)}
						<span aria-hidden="true">
							{#each sportsOf(day.activities.map((id) => byId.get(id)!)) as sport (sport)}
								{getActivityIcon(sport)}
							{/each}
						</span>
					</span>
					<span class="block text-xs text-base-content/70">
						{[
							day.date && formatDisplayDate(day.date, dateFormat),
							day.totals.distance && formatDistance(units, day.totals.distance)
						]
							.filter(Boolean)
							.join(' · ')}
					</span>
				</button>
			{/each}
		</div>
	{/if}

	<div class="grid grid-cols-2 gap-3 sm:grid-cols-3">
		{#each stats as stat (stat.label)}
			<DetailStat label={stat.label} value={stat.value} unit={stat.unit} />
		{/each}
	</div>

	{#if series && line.length > 1}
		<!-- Another day is another map: it fits itself to it. -->
		{#key chosen}
			<TrackMap
				{series}
				{line}
				measurementSystem={units}
				bind:basemapType
				{images}
				spansOf={(image) => spansOf(series, (image as EpicPhoto).activities)}
				onOpenPhoto={openPhoto}
				breaks={parts.slice(1).map((part) => part.start)}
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
							paint={{ 'line-color': part.color, 'line-width': 4, 'line-opacity': 0.9 }}
						/>
					</GeoJSON>
					{#if chosen == null && part.number != null && part.number !== parts[index - 1]?.number}
						<Marker lngLat={part.points[0]} class="pointer-events-none">
							<span
								class="flex h-6 w-6 items-center justify-center rounded-full border-2 border-white text-xs font-bold text-white shadow"
								title={$t('epics.day', { values: { n: part.number } })}
								style:background-color={part.color}>{part.number}</span
							>
						</Marker>
					{/if}
				{/each}
			</TrackMap>
		{/key}
	{:else}
		<p class="rounded-box border border-base-300 bg-base-100 p-6 text-center text-base-content/70">
			{$t('epics.no_tracks')}
		</p>
	{/if}

	<DetailCard title={$t('epics.activities')} icon={ListIcon}>
		<div class="space-y-4">
			{#each days as { day, color, index } (index)}
				<section>
					<h3 class="flex items-center gap-2 text-sm font-semibold">
						<span class="h-3 w-3 rounded-full" style:background-color={color}></span>
						{nameOf(day)}
						{#if day.date}
							<span class="font-normal text-base-content/70">
								{formatDisplayDate(day.date, dateFormat)}
							</span>
						{/if}
					</h3>
					<ul class="mt-1 divide-y divide-base-300">
						{#each day.activities.map((id) => byId.get(id)!) as activity (activity.id)}
							<li>
								<a
									href="/activities/{activity.id}"
									class="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg px-2 py-2.5 hover:bg-base-200/60"
								>
									<span
										class="text-xl"
										role="img"
										aria-label={getActivityLabel(activity.sport_type)}
										>{getActivityIcon(activity.sport_type)}</span
									>
									<span class="min-w-0 flex-1 basis-40">
										<span class="flex items-center gap-2">
											<span class="truncate font-medium">{activity.name}</span>
											<GradeBadge
												grade={activity.grade}
												system={activity.grade_system}
												french={activity.grade_french}
											/>
										</span>
										<span class="block text-xs text-base-content/70">
											{[activity.start_date && startTime(activity), activity.location?.name]
												.filter(Boolean)
												.join(' · ')}
										</span>
									</span>
									<span class="text-sm tabular-nums text-base-content/80">
										{[
											activity.distance && formatDistance(units, activity.distance),
											activity.elevation_gain &&
												`↑ ${elevation(activity.elevation_gain)} ${elevationUnit}`,
											activity.moving_time && formatDuration(parseDuration(activity.moving_time))
										]
											.filter(Boolean)
											.join(' · ')}
									</span>
								</a>
							</li>
						{/each}
					</ul>
				</section>
			{/each}
		</div>
	</DetailCard>

	{#if images.length > 0}
		<DetailCard title={$t('adventures.photos')} icon={ImageMultiple}>
			<DetailPhotos {images} name={epic.name} columns={4} onOpen={openPhoto} />
		</DetailCard>
	{/if}
</div>

{#if openAt !== null}
	<ImageDisplayModal
		images={data.images}
		initialIndex={openAt}
		name={epic.name}
		onMakeCover={makeCover}
		on:close={() => (openAt = null)}
	/>
{/if}

{#if editing}
	<EpicDialog
		{epic}
		onSaved={() => {
			editing = false;
			void invalidateAll();
		}}
		onClose={() => (editing = false)}
	/>
{/if}

{#if deleting}
	<DeleteWarning
		title={$t('epics.delete')}
		button_text={$t('adventures.delete')}
		description={$t('epics.delete_text')}
		is_delete
		on:close={() => (deleting = false)}
		on:confirm={async () => {
			if (await mountainApi('DELETE', `epics/${epic.id}/`)) await goto('/epics');
		}}
	/>
{/if}
