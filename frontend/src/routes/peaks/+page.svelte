<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import { formatDistance, getElevation, normalizeBasemapType } from '#lib';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import { sectionIcons } from '#lib/icons.js';
	import { mountainApi, type PeakSummary, type Summit } from '#lib/mountains.js';
	import PeakDialog from '#lib/components/peaks/PeakDialog.svelte';
	import SummitDialog from '#lib/components/peaks/SummitDialog.svelte';
	import TraverseDialog from '#lib/components/peaks/TraverseDialog.svelte';
	import DeleteWarning from '#lib/components/DeleteWarning.svelte';
	import DetailMap from '#lib/components/detail/DetailMap.svelte';
	import DetailMapPin from '#lib/components/detail/DetailMapPin.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import PageHeader from '#lib/components/shared/PageHeader.svelte';
	import Tabs from '#lib/components/shared/Tabs.svelte';
	import type { PageData } from './$types';
	import DeleteIcon from '~icons/mdi/delete-outline';
	import FlagIcon from '~icons/mdi/flag-triangle';
	import Pencil from '~icons/mdi/pencil';
	import Plus from '~icons/mdi/plus';
	import RouteIcon from '~icons/mdi/map-marker-path';

	let { data }: { data: PageData } = $props();

	const dateFormat = $derived(dateFormatFromUser(page.data?.user));
	const units = $derived(page.data.user?.measurement_system ?? 'metric');
	const height = (meters: number) =>
		`${getElevation(units, meters)} ${units === 'imperial' ? 'ft' : 'm'}`;

	const tabs = $derived([
		{ id: 'peaks', label: $t('peaks.peaks'), icon: sectionIcons.peaks, count: data.peaks.length },
		{ id: 'log', label: $t('peaks.summit_log'), icon: FlagIcon, count: data.summits.length },
		{
			id: 'traverses',
			label: $t('peaks.traverses'),
			icon: RouteIcon,
			count: data.traverses.length
		}
	]);
	const tab = $derived.by(() => {
		const wanted = page.url.searchParams.get('tab');
		return tabs.some((item) => item.id === wanted) ? wanted! : 'peaks';
	});
	const active = $derived(page.url.searchParams.get('peak'));
	const show = (query: string) => goto(query, { reset: false, replace: true });

	type Dialog =
		| { kind: 'new-peak' | 'new-traverse' }
		| { kind: 'edit-peak' | 'delete-peak' | 'summit'; peak: PeakSummary }
		| { kind: 'edit-summit'; summit: Summit };
	let dialog = $state.raw<Dialog | null>(null);

	async function changed() {
		dialog = null;
		await invalidateAll();
	}

	const points = $derived(
		data.peaks
			.filter((peak) => peak.latitude != null && peak.longitude != null)
			.map((peak) => [peak.longitude, peak.latitude] as [number, number])
	);
	let basemapType = $state('default');
	$effect.pre(() => {
		basemapType = normalizeBasemapType(page.data.user?.map_style);
	});
	const highest = $derived(
		data.peaks.find((peak) => peak.summit_count > 0 && peak.elevation != null)
	);
	const years = $derived.by(() => {
		const found = new Map<string, Summit[]>();
		for (const summit of data.summits) {
			const year = summit.date.slice(0, 4);
			found.set(year, [...(found.get(year) ?? []), summit]);
		}
		return [...found];
	});
</script>

{#snippet summitRow(summit: Summit, named: boolean)}
	<li class="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm">
		<span class="w-28 shrink-0 text-base-content/70">
			{formatDisplayDate(summit.date, dateFormat)}
		</span>
		{#if named}
			<a class="link link-hover font-medium" href="?peak={summit.peak}">{summit.peak_name}</a>
			{#if summit.elevation != null}
				<span class="text-base-content/70">{height(summit.elevation)}</span>
			{/if}
		{/if}
		{#if summit.activity}
			<a class="link link-primary min-w-0 truncate" href="/activities/{summit.activity}">
				{summit.activity_name}
			</a>
		{/if}
		<button
			type="button"
			class="btn btn-ghost btn-xs ms-auto"
			onclick={() => (dialog = { kind: 'edit-summit', summit })}
		>
			{$t('detail.edit')}
		</button>
		{#if summit.notes}<p class="basis-full whitespace-pre-line">{summit.notes}</p>{/if}
	</li>
{/snippet}

<PageHeader
	title={$t('peaks.title')}
	icon={sectionIcons.peaks}
	subtitle={highest
		? $t('peaks.highest', { values: { name: highest.name, elevation: height(highest.elevation!) } })
		: undefined}
>
	{#snippet actions()}
		{#if tab === 'traverses'}
			<button
				type="button"
				class="btn btn-primary btn-sm"
				onclick={() => (dialog = { kind: 'new-traverse' })}
			>
				<Plus class="h-5 w-5" />{$t('peaks.new_traverse')}
			</button>
		{:else}
			<button
				type="button"
				class="btn btn-primary btn-sm"
				onclick={() => (dialog = { kind: 'new-peak' })}
			>
				<Plus class="h-5 w-5" />{$t('peaks.new_peak')}
			</button>
		{/if}
	{/snippet}
	<Tabs {tabs} value={tab} label={$t('peaks.title')} onChange={(id) => show(`?tab=${id}`)} />
</PageHeader>

<div class="mx-auto max-w-7xl px-4 py-4 sm:px-6">
	{#if tab === 'peaks'}
		{#if data.peaks.length === 0}
			<EmptyState
				icon={sectionIcons.peaks}
				title={$t('peaks.no_peaks')}
				text={$t('peaks.no_peaks_text')}
			>
				<button
					type="button"
					class="btn btn-primary"
					onclick={() => (dialog = { kind: 'new-peak' })}
				>
					<Plus class="h-5 w-5" />{$t('peaks.new_peak')}
				</button>
			</EmptyState>
		{:else}
			<div class="grid items-start gap-4 lg:grid-cols-2">
				<ul class="divide-y divide-base-300 rounded-box border border-base-300 bg-base-100">
					{#each data.peaks as peak (peak.id)}
						{@const opened = active === peak.id}
						<li class={['px-4', opened && 'bg-base-200']}>
							<div class="flex items-center gap-3 py-2.5">
								<button
									type="button"
									class="flex min-w-0 flex-1 items-center gap-3 text-start"
									aria-expanded={opened}
									onclick={() => show(opened ? '?' : `?peak=${peak.id}`)}
								>
									<FlagIcon
										class={[
											'h-5 w-5 shrink-0',
											peak.summit_count > 0 ? 'text-success' : 'text-base-content/30'
										]}
									/>
									<span class="min-w-0 flex-1">
										<span class="block truncate font-medium">{peak.name}</span>
										<span class="block text-xs text-base-content/70">
											{peak.summit_count > 0
												? $t('peaks.summit_count', { values: { count: peak.summit_count } })
												: $t('peaks.not_yet')}
											{#if peak.last_summit}· {formatDisplayDate(peak.last_summit, dateFormat)}{/if}
										</span>
									</span>
									{#if peak.elevation != null}
										<span class="shrink-0 tabular-nums">{height(peak.elevation)}</span>
									{/if}
								</button>
							</div>
							{#if opened}
								<div class="pb-3">
									<ul class="divide-y divide-base-300">
										{#each data.summits.filter((summit) => summit.peak === peak.id) as summit (summit.id)}
											{@render summitRow(summit, false)}
										{/each}
									</ul>
									<div class="mt-2 flex flex-wrap gap-2">
										<button
											type="button"
											class="btn btn-xs"
											onclick={() => (dialog = { kind: 'summit', peak })}
										>
											<Plus class="h-3.5 w-3.5" />{$t('peaks.log_summit')}
										</button>
										<button
											type="button"
											class="btn btn-xs"
											onclick={() => (dialog = { kind: 'edit-peak', peak })}
										>
											<Pencil class="h-3.5 w-3.5" />{$t('peaks.edit_peak')}
										</button>
										<button
											type="button"
											class="btn btn-ghost btn-xs text-error"
											onclick={() => (dialog = { kind: 'delete-peak', peak })}
										>
											<DeleteIcon class="h-3.5 w-3.5" />{$t('adventures.delete')}
										</button>
									</div>
								</div>
							{/if}
						</li>
					{/each}
				</ul>
				<div class="lg:sticky lg:top-44">
					<DetailMap
						center={points[0] ?? [11, 46.8]}
						fitPoints={points}
						zoom={11}
						mapClass="h-80 w-full lg:h-[calc(100dvh-13rem)]"
						bind:basemapType
					>
						{#each data.peaks as peak (peak.id)}
							{#if peak.latitude != null && peak.longitude != null}
								<DetailMapPin
									lngLat={[peak.longitude, peak.latitude]}
									icon="⛰️"
									tone={peak.summit_count > 0 ? 'visited' : 'planned'}
									label={peak.name}
								/>
							{/if}
						{/each}
					</DetailMap>
				</div>
			</div>
		{/if}
	{:else if tab === 'log'}
		<div class="space-y-4">
			{#each years as [year, summits] (year)}
				<section class="rounded-box border border-base-300 bg-base-100 px-4 pt-3 pb-1">
					<h2 class="font-bold">
						{year}
						<span class="font-normal text-base-content/70">
							· {$t('peaks.summit_count', { values: { count: summits.length } })}
						</span>
					</h2>
					<ul class="divide-y divide-base-300">
						{#each summits as summit (summit.id)}{@render summitRow(summit, true)}{/each}
					</ul>
				</section>
			{:else}
				<EmptyState
					icon={FlagIcon}
					title={$t('peaks.no_summits')}
					text={$t('peaks.no_summits_text')}
				/>
			{/each}
		</div>
	{:else if data.traverses.length === 0}
		<EmptyState
			icon={RouteIcon}
			title={$t('peaks.no_traverses')}
			text={$t('peaks.no_traverses_text')}
		>
			<button
				type="button"
				class="btn btn-primary"
				onclick={() => (dialog = { kind: 'new-traverse' })}
			>
				<Plus class="h-5 w-5" />{$t('peaks.new_traverse')}
			</button>
		</EmptyState>
	{:else}
		<ul class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
			{#each data.traverses as traverse (traverse.id)}
				<li>
					<a
						href="/peaks/traverses/{traverse.id}"
						class="block h-full rounded-box border border-base-300 bg-base-100 p-4 transition-shadow hover:shadow-lg"
					>
						<span class="block text-lg font-bold">{traverse.name}</span>
						<span class="block text-sm text-base-content/70">
							{[
								traverse.totals.start_date &&
									formatDisplayDate(traverse.totals.start_date.slice(0, 10), dateFormat),
								$t('peaks.recording_count', { values: { count: traverse.totals.count } })
							]
								.filter(Boolean)
								.join(' · ')}
						</span>
						<span class="mt-2 block">
							{formatDistance(units, traverse.totals.distance)} · ↑ {height(
								traverse.totals.elevation_gain
							)}
						</span>
					</a>
				</li>
			{/each}
		</ul>
	{/if}
</div>

{#if dialog?.kind === 'new-peak'}
	<PeakDialog
		onSaved={async (peak) => {
			await changed();
			await show(`?peak=${peak.id}`);
		}}
		onClose={() => (dialog = null)}
	/>
{:else if dialog?.kind === 'edit-peak'}
	<PeakDialog peak={dialog.peak} onSaved={changed} onClose={() => (dialog = null)} />
{:else if dialog?.kind === 'summit'}
	<SummitDialog peak={dialog.peak} onSaved={changed} onClose={() => (dialog = null)} />
{:else if dialog?.kind === 'edit-summit'}
	<SummitDialog
		peak={{ id: dialog.summit.peak, name: dialog.summit.peak_name }}
		summit={dialog.summit}
		onSaved={changed}
		onClose={() => (dialog = null)}
	/>
{:else if dialog?.kind === 'new-traverse'}
	<TraverseDialog
		onSaved={(traverse) => goto(`/peaks/traverses/${traverse.id}`)}
		onClose={() => (dialog = null)}
	/>
{:else if dialog?.kind === 'delete-peak'}
	{@const { peak } = dialog}
	<DeleteWarning
		title={$t('peaks.delete_peak', { values: { name: peak.name } })}
		button_text={$t('adventures.delete')}
		description={$t('peaks.delete_peak_text')}
		is_delete
		on:close={() => (dialog = null)}
		on:confirm={async () => {
			if (await mountainApi('DELETE', `peaks/${peak.id}/`)) await changed();
		}}
	/>
{/if}
