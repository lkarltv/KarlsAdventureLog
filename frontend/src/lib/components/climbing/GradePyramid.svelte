<!-- How many routes of each grade, hardest on top, each counted once at its best style. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { ClimbingStats } from '#lib/climbing.js';

	let { pyramid }: { pyramid: ClimbingStats['pyramids'][number] } = $props();

	// One color from dark to light, best style first: they are steps of one thing.
	const styles = [
		{ key: 'onsight', class: 'bg-primary' },
		{ key: 'flash', class: 'bg-primary/70' },
		{ key: 'redpoint', class: 'bg-primary/45' },
		{ key: 'top_rope', class: 'bg-base-content/30' },
		{ key: 'hung', class: 'bg-base-content/15' }
	] as const;
	const shown = $derived(
		styles.filter(({ key }) => pyramid.grades.some((grade) => grade[key] > 0))
	);
	const total = (grade: (typeof pyramid.grades)[number]) =>
		styles.reduce((sum, { key }) => sum + grade[key], 0);
	const most = $derived(Math.max(...pyramid.grades.map(total)));
	const describe = (grade: (typeof pyramid.grades)[number]) =>
		shown
			.filter(({ key }) => grade[key] > 0)
			.map(({ key }) => `${$t(`climbing.style_${key}`)}: ${grade[key]}`)
			.join(', ');
</script>

<ul class="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-base-content/70">
	{#each shown as style (style.key)}
		<li class="flex items-center gap-1.5">
			<span class="h-2.5 w-2.5 rounded-sm {style.class}"></span>{$t(`climbing.style_${style.key}`)}
		</li>
	{/each}
</ul>
<ol class="space-y-1.5">
	{#each pyramid.grades as grade (grade.grade)}
		<li class="flex items-center gap-3 text-sm" title={describe(grade)}>
			<span class="w-10 shrink-0 text-end font-semibold tabular-nums">{grade.grade}</span>
			<span class="flex h-5 flex-1 gap-0.5" role="img" aria-label={describe(grade)}>
				{#each shown as style (style.key)}
					{#if grade[style.key] > 0}
						<span
							class="h-full first:rounded-s last:rounded-e {style.class}"
							style:width="{(grade[style.key] / most) * 100}%"
						></span>
					{/if}
				{/each}
			</span>
			<span class="w-6 shrink-0 text-base-content/70 tabular-nums">{total(grade)}</span>
		</li>
	{/each}
</ol>
