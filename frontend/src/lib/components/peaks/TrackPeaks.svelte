<!-- On a recording: the peaks it went over, from the summit log and from OpenStreetMap. -->
<script lang="ts">
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { getElevation } from '#lib';
	import { mountainApi, type PeakOnTrack, type Summit } from '#lib/mountains.js';
	import DetailCard from '#lib/components/detail/DetailCard.svelte';
	import { sectionIcons } from '#lib/icons.js';
	import CheckIcon from '~icons/mdi/check-circle';
	import Plus from '~icons/mdi/plus';

	interface Props {
		activity: string;
		timezone: string;
		/** Look on OpenStreetMap straight away: this is a mountain sport. */
		look: boolean;
	}

	let { activity, timezone, look }: Props = $props();

	const units = $derived(page.data.user?.measurement_system ?? 'metric');
	let summits = $state.raw<Summit[]>([]);
	let peaks = $state.raw<PeakOnTrack[]>([]);
	let searching = $state(false);
	let searched = $state(false);
	let failed = $state(false);
	let saving = $state(false);

	/** A peak just logged was not yours when it was looked up, so it is known by its name and moment. */
	const isSame = (summit: Summit, peak: PeakOnTrack) =>
		summit.peak === peak.peak ||
		(summit.peak_name === peak.name &&
			Date.parse(summit.time ?? '') === Date.parse(peak.time ?? ''));

	type Row = {
		key: string;
		name: string;
		elevation?: number | null;
		time?: string | null;
		osm?: number;
		logged: boolean;
	};
	const rows = $derived<Row[]>(
		[
			...summits.map((summit) => ({
				key: summit.peak,
				name: summit.peak_name,
				elevation: summit.elevation,
				time: summit.time,
				logged: true
			})),
			...peaks
				.filter((peak) => !summits.some((summit) => isSame(summit, peak)))
				.map((peak) => ({
					key: String(peak.osm_id),
					name: peak.name,
					elevation: peak.elevation,
					time: peak.time,
					osm: peak.osm_id,
					logged: false
				}))
		].sort((a, b) => (a.time ?? '').localeCompare(b.time ?? ''))
	);
	const open = $derived(rows.filter((row) => !row.logged));

	async function load() {
		const found = await mountainApi<{ results: Summit[] }>(
			'GET',
			`summits/?activity=${activity}&page_size=200`
		);
		summits = found?.results ?? [];
	}

	async function search() {
		searching = true;
		failed = false;
		// Asked quietly: the map server is often busy, and nobody pressed anything.
		const response = await fetch(`/api/peaks/on-track/?activity=${activity}`).catch(() => null);
		searching = false;
		if (response?.ok) {
			peaks = await response.json();
			searched = true;
		} else failed = true;
	}

	async function log(osm: number[]) {
		saving = true;
		const done = await mountainApi<Summit[]>('POST', 'peaks/on-track/', { activity, osm_ids: osm });
		if (done) await load();
		saving = false;
	}

	onMount(() => {
		void load();
		if (look) void search();
	});

	const clock = (time: string) =>
		new Date(time).toLocaleTimeString(undefined, {
			timeZone: timezone,
			hour: '2-digit',
			minute: '2-digit'
		});
</script>

<DetailCard title={$t('peaks.on_track')} icon={sectionIcons.peaks}>
	{#snippet actions()}
		{#if searching}<span class="loading loading-spinner loading-sm"></span>
		{:else if !searched}
			<button type="button" class="btn btn-sm" onclick={search}>
				{failed ? $t('peaks.look_again') : $t('peaks.look')}
			</button>
		{:else if open.length > 1}
			<button
				type="button"
				class="btn btn-sm"
				disabled={saving}
				onclick={() => log(open.flatMap((row) => (row.osm ? [row.osm] : [])))}
			>
				<Plus class="h-4 w-4" />{$t('peaks.log_all')}
			</button>
		{/if}
	{/snippet}
	{#if rows.length > 0}
		<ul class="divide-y divide-base-300">
			{#each rows as row (row.key)}
				<li class="flex items-center gap-3 py-2">
					<span class="min-w-0 flex-1">
						<span class="font-medium">{row.name}</span>
						<span class="text-sm text-base-content/70">
							{[
								row.elevation != null &&
									`${getElevation(units, row.elevation)} ${units === 'imperial' ? 'ft' : 'm'}`,
								row.time && clock(row.time)
							]
								.filter(Boolean)
								.join(' · ')}
						</span>
					</span>
					{#if row.logged}
						<a
							href="/peaks?peak={row.key}"
							class="flex items-center gap-1 text-sm text-success hover:underline"
						>
							<CheckIcon class="h-4 w-4" />{$t('peaks.logged')}
						</a>
					{:else}
						<button
							type="button"
							class="btn btn-xs"
							disabled={saving}
							aria-label={$t('peaks.log_this', { values: { name: row.name } })}
							onclick={() => log([row.osm!])}
						>
							<Plus class="h-3.5 w-3.5" />{$t('peaks.log')}
						</button>
					{/if}
				</li>
			{/each}
		</ul>
	{:else if !searching}
		<p class="text-sm text-base-content/70">
			{failed
				? $t('peaks.osm_failed')
				: searched
					? $t('peaks.none_on_track')
					: $t('peaks.look_hint')}
		</p>
	{/if}
</DetailCard>
