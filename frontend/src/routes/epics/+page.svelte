<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import { formatDistance, getActivityIcon, getActivityLabel, getElevation } from '#lib';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import { sportsOf } from '#lib/epics.js';
	import EpicDialog from '#lib/components/epics/EpicDialog.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import PageHeader from '#lib/components/shared/PageHeader.svelte';
	import type { PageData } from './$types';
	import EpicIcon from '~icons/mdi/flag-variant';
	import Plus from '~icons/mdi/plus';

	let { data }: { data: PageData } = $props();

	const units = $derived(page.data.user?.measurement_system ?? 'metric');
	const dateFormat = $derived(dateFormatFromUser(page.data?.user));
	const height = (meters: number) =>
		`${getElevation(units, meters)} ${units === 'imperial' ? 'ft' : 'm'}`;
	let adding = $state(false);
</script>

<PageHeader
	title={$t('epics.title')}
	icon={EpicIcon}
	trail={[{ label: $t('activities.title'), href: '/activities' }]}
>
	{#snippet actions()}
		<button type="button" class="btn btn-primary btn-sm" onclick={() => (adding = true)}>
			<Plus class="h-5 w-5" />{$t('epics.new')}
		</button>
	{/snippet}
</PageHeader>

<div class="mx-auto max-w-7xl px-4 py-4 sm:px-6">
	{#if data.epics.length === 0}
		<EmptyState icon={EpicIcon} title={$t('epics.empty')} text={$t('epics.empty_text')}>
			<button type="button" class="btn btn-primary" onclick={() => (adding = true)}>
				<Plus class="h-5 w-5" />{$t('epics.new')}
			</button>
		</EmptyState>
	{:else}
		<ul class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
			{#each data.epics as epic (epic.id)}
				{@const first = epic.days.find((day) => day.date)}
				<li>
					<a
						href="/epics/{epic.id}"
						class="flex h-full flex-col overflow-hidden rounded-box border border-base-300 bg-base-100 transition-shadow hover:shadow-lg"
					>
						<div class="flex h-40 items-center justify-center bg-primary/10">
							{#if epic.cover}
								<img
									src={epic.cover.image}
									alt=""
									loading="lazy"
									class="h-full w-full object-cover"
								/>
							{:else}<EpicIcon class="h-12 w-12 text-primary/60" />{/if}
						</div>
						<div class="flex-1 p-4">
							<h2 class="text-lg font-bold">{epic.name}</h2>
							<p class="text-sm text-base-content/70">
								{[
									first?.date && formatDisplayDate(first.date, dateFormat),
									$t('epics.day_count', { values: { count: epic.days.length } }),
									$t('epics.activity_count', { values: { count: epic.totals.count } })
								]
									.filter(Boolean)
									.join(' · ')}
							</p>
							<p class="mt-2 flex flex-wrap items-center gap-x-3 font-medium">
								<span>{formatDistance(units, epic.totals.distance)}</span>
								<span>↑ {height(epic.totals.elevation_gain)}</span>
								<span class="ms-auto text-lg">
									{#each sportsOf(epic.activities) as sport (sport)}
										<span role="img" aria-label={getActivityLabel(sport)}
											>{getActivityIcon(sport)}</span
										>
									{/each}
								</span>
							</p>
						</div>
					</a>
				</li>
			{/each}
		</ul>
	{/if}
</div>

{#if adding}
	<EpicDialog
		onSaved={(epic) => goto(`/epics/${epic.id}`)}
		onClose={() => {
			adding = false;
			void invalidateAll();
		}}
	/>
{/if}
