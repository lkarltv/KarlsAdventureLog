<!-- On a recording at a crag: the routes climbed during it. -->
<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import type { Paginated } from '#lib/api/index.js';
	import { climbingApi, type Ascent, type CragSummary } from '#lib/climbing.js';
	import DetailCard from '#lib/components/detail/DetailCard.svelte';
	import { sectionIcons } from '#lib/icons.js';
	import AscentList from './AscentList.svelte';
	import Plus from '~icons/mdi/plus';

	interface Props {
		activity: string;
		location: string;
		/** The sport is climbing: offer to log routes even when the place is no crag yet. */
		climbing: boolean;
	}

	let { activity, location, climbing }: Props = $props();

	let ascents = $state.raw<Ascent[]>([]);
	let crag = $state.raw<CragSummary | null>(null);
	let ready = $state(false);

	onMount(async () => {
		const [found, crags] = await Promise.all([
			climbingApi<Paginated<Ascent>>('GET', `ascents/?activity=${activity}&page_size=200`),
			climbingApi<CragSummary[]>('GET', `crags/?location=${location}`)
		]);
		ascents = found?.results ?? [];
		crag = crags?.[0] ?? null;
		ready = true;
	});
</script>

{#if ready && (ascents.length > 0 || (climbing && crag))}
	<DetailCard title={$t('climbing.session_climbs')} icon={sectionIcons.climbing}>
		{#snippet actions()}
			{#if crag}
				<a class="btn btn-sm" href="/climbing/{crag.id}?activity={activity}">
					<Plus class="h-4 w-4" />{$t('climbing.log_climbs')}
				</a>
			{/if}
		{/snippet}
		<AscentList {ascents} />
	</DetailCard>
{/if}
