<!-- Ascents, newest first: the logbook, or the climbs of one recording. -->
<script lang="ts">
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import type { Ascent } from '#lib/climbing.js';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import GradeBadge from '#lib/components/activities/GradeBadge.svelte';
	import StyleBadge from './StyleBadge.svelte';

	interface Props {
		ascents: Ascent[];
		/** On a page about one route or crag, its name again is noise. */
		showRoute?: boolean;
		onEdit?: (ascent: Ascent) => void;
	}

	let { ascents, showRoute = true, onEdit }: Props = $props();

	const dateFormat = $derived(dateFormatFromUser(page.data?.user));
</script>

<ul class="divide-y divide-base-300">
	{#each ascents as ascent (ascent.id)}
		<li class="flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5 text-sm">
			<span class="w-28 shrink-0 text-base-content/70">
				{formatDisplayDate(ascent.date, dateFormat)}
			</span>
			{#if showRoute}
				<span class="min-w-0 flex-1">
					<a
						class="link link-hover font-medium"
						href="/climbing/{ascent.crag}?route={ascent.route}"
					>
						{ascent.route_name}
					</a>
					<span class="text-base-content/70">· {ascent.crag_name}</span>
				</span>
				<GradeBadge grade={ascent.route_grade} system={ascent.grade_system} />
			{/if}
			<StyleBadge style={ascent.style} />
			<span class={['text-base-content/70', !showRoute && 'min-w-0 flex-1']}>
				{[
					ascent.tries && $t('climbing.try_count', { values: { count: ascent.tries } }),
					ascent.partner && $t('climbing.with_partner', { values: { name: ascent.partner } }),
					ascent.felt_grade && $t('climbing.felt_like', { values: { grade: ascent.felt_grade } })
				]
					.filter(Boolean)
					.join(' · ')}
			</span>
			{#if onEdit}
				<button type="button" class="btn btn-ghost btn-xs" onclick={() => onEdit(ascent)}>
					{$t('detail.edit')}
				</button>
			{/if}
			{#if ascent.notes}<p class="basis-full whitespace-pre-line">{ascent.notes}</p>{/if}
		</li>
	{/each}
</ul>
