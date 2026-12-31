<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import type { Ascent, Crag } from '#lib/climbing.js';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import { sectionIcons } from '#lib/icons.js';
	import AscentList from '#lib/components/climbing/AscentList.svelte';
	import CragDialog from '#lib/components/climbing/CragDialog.svelte';
	import GradePyramid from '#lib/components/climbing/GradePyramid.svelte';
	import GradeBadge from '#lib/components/activities/GradeBadge.svelte';
	import DetailCard from '#lib/components/detail/DetailCard.svelte';
	import DetailStat from '#lib/components/detail/DetailStat.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import PageHeader from '#lib/components/shared/PageHeader.svelte';
	import Tabs from '#lib/components/shared/Tabs.svelte';
	import type { PageData } from './$types';
	import BookIcon from '~icons/mdi/notebook-outline';
	import ChartIcon from '~icons/mdi/chart-bar';
	import Plus from '~icons/mdi/plus';
	import ProjectIcon from '~icons/mdi/target';

	let { data }: { data: PageData } = $props();

	const dateFormat = $derived(dateFormatFromUser(page.data?.user));
	const crags = $derived(data.crags ?? []);
	const stats = $derived(data.stats);
	let adding = $state(false);

	const tabs = $derived([
		{
			id: 'crags',
			label: $t('climbing.crags'),
			icon: sectionIcons.climbing,
			count: crags.length
		},
		{
			id: 'projects',
			label: $t('climbing.projects'),
			icon: ProjectIcon,
			count: data.projects.length
		},
		{ id: 'logbook', label: $t('climbing.logbook'), icon: BookIcon },
		{ id: 'stats', label: $t('climbing.statistics'), icon: ChartIcon }
	]);
	const tab = $derived.by(() => {
		const wanted = page.url.searchParams.get('tab');
		return tabs.some((item) => item.id === wanted) ? wanted! : 'crags';
	});

	function show(changes: Record<string, string>) {
		const params = new URLSearchParams([...page.url.searchParams]);
		for (const [key, value] of Object.entries(changes)) {
			if (value) params.set(key, value);
			else params.delete(key);
		}
		void goto(`?${params}`, { reset: false, replace: true });
	}

	/** The logbook by month. */
	const months = $derived.by(() => {
		const found = new Map<string, Ascent[]>();
		for (const ascent of data.ascents?.results ?? []) {
			const month = ascent.date.slice(0, 7);
			found.set(month, [...(found.get(month) ?? []), ascent]);
		}
		return [...found];
	});
	const monthName = (month: string) =>
		new Date(`${month}-15T12:00:00`).toLocaleDateString(undefined, {
			month: 'long',
			year: 'numeric'
		});
</script>

{#snippet yearPicker()}
	{#if stats && stats.years.length > 0}
		<select
			class="select select-sm w-36"
			aria-label={$t('climbing.year')}
			value={data.year}
			onchange={(event) => show({ year: event.currentTarget.value })}
		>
			<option value="">{$t('climbing.all_years')}</option>
			{#each stats.years as year (year.year)}<option value={String(year.year)}>{year.year}</option
				>{/each}
		</select>
	{/if}
{/snippet}

<PageHeader title={$t('climbing.title')} icon={sectionIcons.climbing}>
	{#snippet actions()}
		<button type="button" class="btn btn-primary btn-sm" onclick={() => (adding = true)}>
			<Plus class="h-5 w-5" />{$t('climbing.new_crag')}
		</button>
	{/snippet}
	<Tabs {tabs} value={tab} label={$t('climbing.title')} onChange={(id) => show({ tab: id })} />
</PageHeader>

<div class="mx-auto max-w-7xl space-y-4 px-4 py-4 sm:px-6">
	{#if tab === 'crags'}
		{#if crags.length === 0}
			<EmptyState
				icon={sectionIcons.climbing}
				title={$t('climbing.no_crags')}
				text={$t('climbing.no_crags_text')}
			>
				<button type="button" class="btn btn-primary" onclick={() => (adding = true)}>
					<Plus class="h-5 w-5" />{$t('climbing.new_crag')}
				</button>
			</EmptyState>
		{:else}
			<ul class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
				{#each crags as crag (crag.id)}
					<li>
						<a
							href="/climbing/{crag.id}"
							class="card h-full overflow-hidden border border-base-300 bg-base-100 transition-shadow hover:shadow-lg"
						>
							<span class="block aspect-2/1 bg-base-200">
								{#if crag.photo}
									<img
										src={crag.photo.image}
										alt=""
										loading="lazy"
										class="h-full w-full object-cover"
									/>
								{:else}
									<span class="flex h-full items-center justify-center text-base-content/30">
										<sectionIcons.climbing class="h-12 w-12" />
									</span>
								{/if}
							</span>
							<span class="block space-y-1 p-4">
								<span class="block text-lg font-bold">{crag.location.name}</span>
								<span class="block text-sm text-base-content/70">
									{[
										$t('climbing.route_count', { values: { count: crag.route_count } }),
										crag.sent_count > 0 &&
											$t('climbing.done_count', { values: { count: crag.sent_count } }),
										crag.project_count > 0 &&
											$t('climbing.project_count', { values: { count: crag.project_count } })
									]
										.filter(Boolean)
										.join(' · ')}
								</span>
								{#if crag.last_climbed}
									<span class="block text-sm text-base-content/70">
										{$t('climbing.last_climbed', {
											values: { date: formatDisplayDate(crag.last_climbed, dateFormat) }
										})}
									</span>
								{/if}
							</span>
						</a>
					</li>
				{/each}
			</ul>
		{/if}
	{:else if tab === 'projects'}
		{#if data.projects.length === 0}
			<EmptyState
				icon={ProjectIcon}
				title={$t('climbing.no_projects')}
				text={$t('climbing.no_projects_text')}
			/>
		{:else}
			<ul class="divide-y divide-base-300 rounded-box border border-base-300 bg-base-100 px-4">
				{#each data.projects as route (route.id)}
					<li class="flex flex-wrap items-center gap-3 py-3">
						<a
							class="link link-hover min-w-0 flex-1 font-medium"
							href="/climbing/{route.crag}?route={route.id}"
						>
							{route.name} <span class="font-normal text-base-content/70">· {route.crag_name}</span>
						</a>
						<GradeBadge
							grade={route.grade}
							system={route.grade_system}
							french={route.grade_french}
						/>
						<span class="text-sm text-base-content/70">
							{$t('climbing.attempt_count', { values: { count: route.ascents.length } })}
						</span>
					</li>
				{/each}
			</ul>
		{/if}
	{:else if tab === 'logbook'}
		<div class="flex justify-end">{@render yearPicker()}</div>
		{#each months as [month, ascents] (month)}
			<section class="rounded-box border border-base-300 bg-base-100 px-4 pt-3 pb-1">
				<h2 class="font-bold">{monthName(month)}</h2>
				<AscentList {ascents} />
			</section>
		{:else}
			<EmptyState
				icon={BookIcon}
				title={$t('climbing.no_ascents')}
				text={$t('climbing.no_ascents_text')}
			/>
		{/each}
		{#if data.ascents?.next}
			<p class="text-center text-sm text-base-content/70">
				{$t('climbing.newest_only', { values: { count: data.ascents.results.length } })}
			</p>
		{/if}
	{:else if stats}
		<div class="flex justify-end">{@render yearPicker()}</div>
		<div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
			<DetailStat label={$t('climbing.days')} value={String(stats.days)} />
			<DetailStat label={$t('climbing.routes_sent')} value={String(stats.routes_sent)} />
			<DetailStat label={$t('climbing.ascents')} value={String(stats.ascents)} />
			<DetailStat label={$t('climbing.meters')} value={stats.meters.toLocaleString()} unit="m" />
		</div>
		<div class="grid gap-4 lg:grid-cols-2">
			{#each stats.pyramids as pyramid (pyramid.system)}
				<DetailCard
					title={$t(`activities.system_${pyramid.system}`)}
					hint={pyramid.hardest
						? $t('climbing.hardest', {
								values: {
									grade: pyramid.hardest.grade,
									name: pyramid.hardest.name,
									crag: pyramid.hardest.crag_name
								}
							})
						: ''}
					icon={ChartIcon}
				>
					<div><GradePyramid {pyramid} /></div>
				</DetailCard>
			{/each}
		</div>
		{#if stats.years.length > 0}
			<div class="overflow-x-auto rounded-box border border-base-300 bg-base-100">
				<table class="table">
					<thead>
						<tr>
							<th>{$t('climbing.year')}</th>
							<th class="text-end">{$t('climbing.days')}</th>
							<th class="text-end">{$t('climbing.routes_sent')}</th>
							<th class="text-end">{$t('climbing.ascents')}</th>
							<th class="text-end">{$t('climbing.meters')}</th>
						</tr>
					</thead>
					<tbody>
						{#each stats.years as year (year.year)}
							<tr>
								<th>{year.year}</th>
								<td class="text-end tabular-nums">{year.days}</td>
								<td class="text-end tabular-nums">{year.routes_sent}</td>
								<td class="text-end tabular-nums">{year.ascents}</td>
								<td class="text-end tabular-nums">{year.meters.toLocaleString()} m</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{:else}
			<EmptyState
				icon={ChartIcon}
				title={$t('climbing.no_ascents')}
				text={$t('climbing.no_ascents_text')}
			/>
		{/if}
	{/if}
</div>

{#if adding}
	<CragDialog
		onSaved={(crag: Crag) => goto(`/climbing/${crag.id}`)}
		onClose={() => (adding = false)}
	/>
{/if}
