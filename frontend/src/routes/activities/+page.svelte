<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { onDestroy, tick, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { SvelteMap, SvelteSet } from 'svelte/reactivity';
	import {
		formatDistance,
		getActivityColor,
		getActivityIcon,
		getActivityLabel,
		getElevation
	} from '#lib';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import { formatDateInTimezone, localTimeZone } from '#lib/dateUtils.js';
	import { sectionIcons } from '#lib/icons.js';
	import { sportsOf, type Epic } from '#lib/epics.js';
	import { mountainApi } from '#lib/mountains.js';
	import { syncGarmin } from '#lib/garmin.js';
	import { addToast } from '#lib/toasts.js';
	import type { Activity, LoggedActivity } from '#lib/types.js';
	import ActivityComposer from '#lib/components/activities/ActivityComposer.svelte';
	import ActivityImportDialog from '#lib/components/activities/ActivityImportDialog.svelte';
	import ActivitySessionDialog from '#lib/components/activities/ActivitySessionDialog.svelte';
	import GradeBadge from '#lib/components/activities/GradeBadge.svelte';
	import { formatDuration, parseDuration } from '#lib/components/activities/activityForm.js';
	import EpicDialog from '#lib/components/epics/EpicDialog.svelte';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import FilterChip from '#lib/components/shared/FilterChip.svelte';
	import FilterSection from '#lib/components/shared/FilterSection.svelte';
	import Menu from '#lib/components/shared/Menu.svelte';
	import ListPage from '#lib/components/shared/ListPage.svelte';
	import type { PageData } from './$types';
	import SelectIcon from '~icons/mdi/checkbox-multiple-marked-outline';
	import ChevronDown from '~icons/mdi/chevron-down';
	import EpicIcon from '~icons/mdi/flag-variant';
	import Calendar from '~icons/mdi/calendar';
	import Pencil from '~icons/mdi/pencil';
	import FileUpload from '~icons/mdi/file-upload-outline';
	import SearchIcon from '~icons/mdi/magnify';
	import Plus from '~icons/mdi/plus';
	import MapMarkerQuestion from '~icons/mdi/map-marker-question-outline';
	import MapMarker from '~icons/mdi/map-marker';
	import Sort from '~icons/mdi/sort';
	import SyncIcon from '~icons/mdi/sync';

	let { data }: { data: PageData } = $props();

	const units = $derived(page.data.user?.measurement_system ?? 'metric');
	const dateFormat = $derived(dateFormatFromUser(page.data?.user));
	const { log, filters: chosen } = $derived(data);
	const filterCount = $derived([chosen.q, chosen.sport, chosen.year].filter(Boolean).length);
	const elevationUnit = $derived(units === 'imperial' ? 'ft' : 'm');

	const sorts = [
		{ value: '-start_date', label: 'activities.sort_newest' },
		{ value: '-distance', label: 'activities.sort_longest' },
		{ value: '-elevation_gain', label: 'activities.sort_climb' },
		{ value: '-elev_high', label: 'activities.sort_highest' },
		{ value: '-moving_time', label: 'activities.sort_time' }
	];

	const elevation = (meters: number) => `${getElevation(units, meters)} ${elevationUnit}`;
	/** "5:12:00". */
	const hours = (value: string | null) => formatDuration(parseDuration(value)) || '0:00';

	const totals = $derived([
		{ label: $t('adventures.distance'), value: formatDistance(units, log.totals.distance) },
		{ label: $t('adventures.elevation_gain'), value: elevation(log.totals.elevation_gain) },
		{ label: $t('activities.total_time'), value: hours(log.totals.moving_time) },
		{
			label: $t('activities.highest_point'),
			value: log.totals.highest == null ? '–' : elevation(log.totals.highest)
		}
	]);

	// The address holds the search, the filters and the page; the server does the rest.
	function show(changes: Record<string, string | null>) {
		clearTimeout(typing);
		const url = new URL(page.url.href);
		for (const [key, value] of Object.entries({ page: null, q: searchText.trim(), ...changes })) {
			if (value) url.searchParams.set(key, value);
			else url.searchParams.delete(key);
		}
		return goto(`${url.pathname}${url.search}`, { reset: false });
	}

	let typing: ReturnType<typeof setTimeout> | undefined;
	let searchInput: HTMLInputElement | undefined = $state();
	let searchText = $state(untrack(() => data.filters.q));
	function search() {
		clearTimeout(typing);
		typing = setTimeout(() => void show({}), 300);
	}
	// Going back or forward changes the search too, but never what is being typed.
	$effect(() => {
		const q = chosen.q;
		if (document.activeElement !== searchInput) searchText = q;
	});
	onDestroy(() => clearTimeout(typing));

	function clearFilters() {
		searchText = '';
		void show({ q: null, sport: null, year: null });
	}

	let results: HTMLElement | undefined = $state();
	async function changePage(n: number) {
		await show({ page: String(n) });
		await tick();
		results?.focus({ preventScroll: true });
		results?.scrollIntoView({ block: 'start' });
	}

	let adding = $state(false);
	let importing = $state(false);
	function closeImport(imported: boolean) {
		importing = false;
		if (imported) void invalidateAll();
	}

	let syncing = $state(false);
	const leaving = new AbortController();
	onDestroy(() => leaving.abort());
	async function syncNow() {
		syncing = true;
		try {
			// What has come in shows while the rest is still coming.
			let waiting = 0;
			const done = await syncGarmin((state) => {
				if (state.waiting !== waiting) void invalidateAll();
				waiting = state.waiting;
			}, leaving.signal);
			if (leaving.signal.aborted) return;
			if (done.last_error) addToast('error', done.last_error);
			else addToast('success', $t('garmin.done', { values: { count: done.last_imported } }));
			await invalidateAll();
		} catch {
			if (!leaving.signal.aborted) addToast('error', $t('garmin.sync_failed'));
		} finally {
			syncing = false;
		}
	}

	// -- epics

	const epicOf = (activity: LoggedActivity) =>
		data.epics.find((epic) => epic.id === activity.epic?.id);
	const unfolded = new SvelteSet<string>();
	let selecting = $state(false);
	const selected = new SvelteMap<string, LoggedActivity>();
	let grouping = $state(false);
	function select(on: boolean) {
		selecting = on;
		selected.clear();
	}
	async function addTo(epic: Epic) {
		const activity_ids = [...epic.activities.map((activity) => activity.id), ...selected.keys()];
		if (!(await mountainApi('PATCH', `epics/${epic.id}/`, { activity_ids }))) return;
		addToast('success', $t('epics.added_to', { values: { name: epic.name } }));
		select(false);
		await invalidateAll();
	}

	/** The activity being edited, read whole: the list leaves the track out. */
	let editing = $state.raw<Activity | null>(null);
	let opening = $state<string | null>(null);
	async function edit(id: string) {
		if (opening) return;
		opening = id;
		try {
			const response = await fetch(`/api/activities/${id}/`);
			if (!response.ok) throw new Error(`Activity: ${response.status}`);
			editing = await response.json();
		} catch (error) {
			console.error(error);
			addToast('error', $t('activities.open_failed'));
		} finally {
			opening = null;
		}
	}
	function saved() {
		editing = null;
		void invalidateAll();
	}
</script>

<svelte:head>
	<meta name="description" content={$t('activities.page_description')} />
</svelte:head>

<ListPage
	title={$t('activities.title')}
	icon={sectionIcons.activities}
	subtitle={$t('activities.count', { values: { count: log.totals.count } })}
	{filters}
	{filterCount}
	resultCount={log.count}
	onClearFilters={clearFilters}
>
	{#snippet actions()}
		<a class="btn btn-sm" href="/epics"><EpicIcon class="h-5 w-5" />{$t('epics.title')}</a>
		{#if log.count > 0}
			<button
				type="button"
				class={['btn btn-sm', selecting && 'btn-active']}
				aria-pressed={selecting}
				onclick={() => select(!selecting)}
			>
				<SelectIcon class="h-5 w-5" />{$t('epics.select')}
			</button>
		{/if}
		{#if data.hasGarmin}
			<button type="button" class="btn btn-sm" disabled={syncing} onclick={syncNow}>
				<SyncIcon class={['h-5 w-5', syncing && 'animate-spin motion-reduce:animate-none']} />
				{$t('garmin.sync')}
			</button>
		{/if}
		<button type="button" class="btn btn-primary btn-sm" onclick={() => (importing = true)}>
			<FileUpload class="h-5 w-5" />
			{$t('activities.import_files')}
		</button>
		<Menu label={$t('detail.more')}>
			{#snippet children({ close })}
				<li>
					<button
						type="button"
						onclick={() => {
							close();
							adding = true;
						}}
					>
						<Plus class="h-4 w-4" />{$t('activities.session_add')}
					</button>
				</li>
				<li>
					<a href="/photos"><MapMarkerQuestion class="h-4 w-4" />{$t('geotag.open')}</a>
				</li>
			{/snippet}
		</Menu>
	{/snippet}
	{#snippet controls()}
		<label class="input w-full sm:max-w-md">
			<SearchIcon class="h-4 w-4 text-base-content/70" />
			<input
				type="search"
				placeholder={$t('activities.search_placeholder')}
				aria-label={$t('activities.search_placeholder')}
				bind:this={searchInput}
				bind:value={searchText}
				oninput={search}
			/>
		</label>
	{/snippet}

	{#if log.count === 0 && filterCount === 0}
		<EmptyState
			icon={sectionIcons.activities}
			title={$t('activities.empty_title')}
			text={$t('activities.empty_text')}
		>
			<button type="button" class="btn btn-primary" onclick={() => (importing = true)}>
				{$t('activities.import_files')}
			</button>
		</EmptyState>
	{:else if log.count === 0}
		<EmptyState icon={SearchIcon} title={$t('activities.no_match')}>
			<button type="button" class="btn btn-primary" onclick={clearFilters}>
				{$t('worldtravel.clear_filters')}
			</button>
		</EmptyState>
	{:else}
		<dl class="mb-4 grid grid-cols-2 gap-3 sm:mb-6 lg:grid-cols-4">
			{#each totals as total (total.label)}
				<div class="rounded-box border border-base-300 bg-base-100 px-4 py-3">
					<dt class="text-xs text-base-content/70">{total.label}</dt>
					<dd class="text-xl font-bold">{total.value}</dd>
				</div>
			{/each}
		</dl>

		<ul
			bind:this={results}
			tabindex="-1"
			class="scroll-mt-56 divide-y divide-base-300 rounded-box border border-base-300 bg-base-100 outline-none"
		>
			{#each log.results as activity (activity.id)}
				{@const epic = data.grouped ? epicOf(activity) : undefined}
				{#if epic}{@render epicRow(epic)}
				{:else}{@render row(activity)}{/if}
			{/each}
		</ul>

		{#if data.totalPages > 1}
			<nav class="mt-8 flex items-center justify-center gap-2" aria-label={$t('adventures.pages')}>
				<button
					type="button"
					class="btn"
					disabled={data.page <= 1}
					onclick={() => changePage(data.page - 1)}
				>
					{$t('adventures.previous')}
				</button>
				<span class="px-2 text-sm whitespace-nowrap">
					{$t('adventures.page_n_of_total', { values: { n: data.page, total: data.totalPages } })}
				</span>
				<button
					type="button"
					class="btn"
					disabled={data.page >= data.totalPages}
					onclick={() => changePage(data.page + 1)}
				>
					{$t('adventures.next')}
				</button>
			</nav>
		{/if}
	{/if}
</ListPage>

{#if importing}
	<ActivityImportDialog onClose={closeImport} />
{/if}

{#if adding}
	<ActivitySessionDialog
		onSaved={() => {
			adding = false;
			void invalidateAll();
		}}
		onClose={() => (adding = false)}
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
			onSaved={saved}
			onCancel={() => (editing = null)}
		/>
	</AppDialog>
{/if}

{#if grouping}
	<EpicDialog
		preset={[...selected.values()]}
		onSaved={(epic) => goto(`/epics/${epic.id}`)}
		onClose={(imported) => {
			grouping = false;
			if (imported) void invalidateAll();
		}}
	/>
{/if}

{#if selecting}
	<div
		class="sticky bottom-4 z-30 mx-auto flex w-fit max-w-[calc(100%-2rem)] flex-wrap items-center justify-center gap-2 rounded-box border border-base-300 bg-base-100 p-3 shadow-xl max-sm:bottom-20"
		role="toolbar"
		aria-label={$t('epics.select')}
	>
		<span class="px-2 text-sm font-medium" role="status">
			{$t('epics.selected', { values: { count: selected.size } })}
		</span>
		<button
			type="button"
			class="btn btn-primary btn-sm"
			disabled={selected.size === 0}
			onclick={() => (grouping = true)}
		>
			<EpicIcon class="h-4 w-4" />{$t('epics.group')}
		</button>
		{#if data.epics.length > 0}
			<select
				class="select select-sm w-44"
				aria-label={$t('epics.add_to')}
				disabled={selected.size === 0}
				value=""
				onchange={(event) => {
					const epic = data.epics.find(({ id }) => id === event.currentTarget.value);
					event.currentTarget.value = '';
					if (epic) void addTo(epic);
				}}
			>
				<option value="" disabled>{$t('epics.add_to')}</option>
				{#each data.epics as epic (epic.id)}<option value={epic.id}>{epic.name}</option>{/each}
			</select>
		{/if}
		<button type="button" class="btn btn-ghost btn-sm" onclick={() => select(false)}>
			{$t('adventures.cancel')}
		</button>
	</div>
{/if}

{#snippet epicRow(epic: Epic)}
	{@const open = unfolded.has(epic.id)}
	<li class="border-s-4 border-s-primary">
		<div class="flex items-center hover:bg-base-200/60">
			<a
				href="/epics/{epic.id}"
				class="flex min-w-0 flex-1 items-center gap-3 py-3 ps-2 sm:gap-4 sm:ps-3"
			>
				{#if epic.cover}
					<img
						src={epic.cover.image}
						alt=""
						loading="lazy"
						class="h-14 w-14 shrink-0 rounded-lg object-cover"
					/>
				{:else}
					<span
						class="flex h-14 w-14 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary"
						><EpicIcon class="h-7 w-7" /></span
					>
				{/if}
				<span class="min-w-0 flex-1">
					<span class="flex items-center gap-2">
						<span class="truncate font-bold">{epic.name}</span>
						<span class="badge badge-primary badge-sm shrink-0">{$t('epics.epic')}</span>
					</span>
					<span class="flex flex-wrap items-center gap-x-3 text-sm text-base-content/70">
						{#if epic.days[0]?.date}
							<span>{formatDisplayDate(epic.days[0].date, dateFormat)}</span>
						{/if}
						<span>{$t('epics.day_count', { values: { count: epic.days.length } })}</span>
						<span>
							{#each sportsOf(epic.activities) as sport (sport)}
								<span role="img" aria-label={getActivityLabel(sport)}>{getActivityIcon(sport)}</span
								>
							{/each}
						</span>
					</span>
					<span class="mt-0.5 flex flex-wrap gap-x-3 text-sm font-medium sm:hidden">
						{@render epicFigures(epic)}
					</span>
				</span>
				<span class="hidden shrink-0 gap-6 text-end text-sm font-medium tabular-nums sm:flex">
					{@render epicFigures(epic)}
				</span>
			</a>
			<button
				type="button"
				class="btn btn-square btn-ghost btn-sm mx-1 shrink-0 sm:mx-2"
				aria-expanded={open}
				aria-label="{$t('epics.show_activities')}: {epic.name}"
				title={$t('epics.show_activities')}
				onclick={() => (open ? unfolded.delete(epic.id) : unfolded.add(epic.id))}
			>
				<ChevronDown class={['h-5 w-5 transition-transform', open && 'rotate-180']} />
			</button>
		</div>
		{#if open}
			<ul class="divide-y divide-base-300 border-t border-base-300 bg-base-200/40 ps-4 sm:ps-8">
				{#each epic.activities as activity (activity.id)}{@render row(activity)}{/each}
			</ul>
		{/if}
	</li>
{/snippet}

{#snippet epicFigures(epic: Epic)}
	<span class="sm:w-20">{formatDistance(units, epic.totals.distance)}</span>
	<span class="sm:w-20">↗ {elevation(epic.totals.elevation_gain)}</span>
	<span class="sm:w-16">{formatDuration(epic.totals.moving_seconds)}</span>
{/snippet}

{#snippet row(activity: LoggedActivity)}
	<li class="flex items-center hover:bg-base-200/60">
		{#if selecting}
			<input
				type="checkbox"
				class="checkbox checkbox-sm ms-3 shrink-0"
				aria-label={activity.name}
				disabled={Boolean(activity.epic)}
				title={activity.epic
					? $t('epics.part_of', { values: { name: activity.epic.name } })
					: undefined}
				checked={selected.has(activity.id)}
				onchange={() => {
					if (!selected.delete(activity.id)) selected.set(activity.id, activity);
				}}
			/>
		{/if}
		<a
			href="/activities/{activity.id}"
			onclick={(event) => {
				// While selecting, the whole row does.
				if (!selecting) return;
				event.preventDefault();
				if (!activity.epic && !selected.delete(activity.id)) selected.set(activity.id, activity);
			}}
			class="flex min-w-0 flex-1 items-center gap-3 py-3 ps-3 sm:gap-4 sm:ps-4"
		>
			<span
				class="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-xl"
				style="background-color: {getActivityColor(activity.sport_type)}22"
				role="img"
				aria-label={getActivityLabel(activity.sport_type)}
				title={getActivityLabel(activity.sport_type)}>{getActivityIcon(activity.sport_type)}</span
			>
			<span class="min-w-0 flex-1">
				<span class="flex items-center gap-2">
					<span class="truncate font-semibold">{activity.name}</span>
					<GradeBadge
						grade={activity.grade}
						system={activity.grade_system}
						french={activity.grade_french}
					/>
					{#if activity.epic && !data.grouped}
						<span class="badge badge-ghost badge-sm max-w-40 shrink-0">
							<span class="truncate">{activity.epic.name}</span>
						</span>
					{/if}
				</span>
				<span class="flex flex-wrap items-center gap-x-3 text-sm text-base-content/70">
					<span>
						{activity.start_date
							? formatDateInTimezone(
									activity.start_date,
									activity.timezone || localTimeZone(),
									dateFormat
								)
							: $t('activities.undated')}
					</span>
					{#if activity.location || activity.trip}
						<span class="inline-flex min-w-0 items-center gap-1">
							<MapMarker class="h-3.5 w-3.5 shrink-0" />
							<span class="truncate">{activity.location?.name ?? activity.trip?.name}</span>
						</span>
					{/if}
				</span>
				<span class="mt-0.5 flex flex-wrap gap-x-3 text-sm font-medium sm:hidden">
					{@render figures(activity)}
				</span>
			</span>
			<span class="hidden shrink-0 gap-6 text-end text-sm font-medium tabular-nums sm:flex">
				{@render figures(activity)}
			</span>
		</a>
		<button
			type="button"
			class="btn btn-square btn-ghost btn-sm mx-1 shrink-0 sm:mx-2"
			aria-label="{$t('activities.edit_activity')}: {activity.name}"
			title={$t('activities.edit_activity')}
			disabled={opening !== null}
			onclick={() => edit(activity.id)}
		>
			<Pencil class="h-4 w-4" />
		</button>
	</li>
{/snippet}

{#snippet figures(activity: LoggedActivity)}
	<span class="sm:w-20">
		{#if activity.distance}{formatDistance(units, activity.distance)}{/if}
	</span>
	<span class="sm:w-20">
		{#if activity.elevation_gain}↗ {elevation(activity.elevation_gain)}{/if}
	</span>
	<span class="sm:w-16">
		{#if activity.moving_time}{hours(activity.moving_time)}{/if}
	</span>
{/snippet}

{#snippet filters()}
	<FilterSection title={$t('activities.sport')} icon={sectionIcons.activities}>
		<div class="flex flex-wrap gap-2">
			<FilterChip active={!chosen.sport} onclick={() => void show({ sport: null })}>
				{$t('activities.all_sports')}
			</FilterChip>
			{#each log.sport_types as item (item.sport_type)}
				<FilterChip
					active={chosen.sport === item.sport_type}
					onclick={() =>
						void show({ sport: chosen.sport === item.sport_type ? null : item.sport_type })}
				>
					{getActivityIcon(item.sport_type)}
					{getActivityLabel(item.sport_type)} ({item.count})
				</FilterChip>
			{/each}
		</div>
	</FilterSection>
	{#if log.years.length > 0}
		<FilterSection title={$t('activities.year')} icon={Calendar}>
			<select
				class="select w-full"
				aria-label={$t('activities.year')}
				value={chosen.year}
				onchange={(event) => void show({ year: event.currentTarget.value })}
			>
				<option value="">{$t('activities.all_years')}</option>
				{#each log.years as year (year)}
					<option value={String(year)}>{year}</option>
				{/each}
			</select>
		</FilterSection>
	{/if}
	<FilterSection title={$t('adventures.sort')} icon={Sort}>
		<select
			class="select w-full"
			aria-label={$t('adventures.sort')}
			value={chosen.sort}
			onchange={(event) => void show({ sort: event.currentTarget.value })}
		>
			{#each sorts as sort (sort.value)}
				<option value={sort.value}>{$t(sort.label)}</option>
			{/each}
		</select>
	</FilterSection>
{/snippet}
