<!-- Many routes at once, from lines of text such as a guidebook's list. -->
<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import {
		climbingApi,
		DISCIPLINES,
		DISCIPLINE_SPORTS,
		readRouteLines,
		type ClimbingRoute,
		type Discipline,
		type Sector
	} from '#lib/climbing.js';
	import { loadGradeSystems, systemsFor, type GradeSystems } from '../activities/grades.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import ListIcon from '~icons/mdi/playlist-plus';

	interface Props {
		crag: string;
		sectors: Sector[];
		onSaved: () => void;
		onClose: () => void;
	}

	let { crag, sectors, onSaved, onClose }: Props = $props();

	let text = $state('');
	let discipline = $state<Discipline>('sport');
	let sector = $state('');
	let saving = $state(false);
	let all = $state.raw<GradeSystems | null>(null);

	const known = $derived.by(() => {
		const keys = all ? systemsFor(all, DISCIPLINE_SPORTS[discipline]) : [];
		return new Set(
			(all?.systems ?? [])
				.filter((system) => keys.includes(system.key))
				.flatMap((system) => system.grades.map((grade) => grade.toLowerCase()))
		);
	});
	const routes = $derived(readRouteLines(text, (word) => known.has(word.toLowerCase())));

	onMount(async () => {
		all = await loadGradeSystems().catch(() => null);
	});

	async function save() {
		saving = true;
		const saved = await climbingApi<ClimbingRoute[]>('POST', 'routes/add-many/', {
			crag,
			routes: routes.map((route) => ({ ...route, discipline, sector: sector || null }))
		});
		saving = false;
		if (saved) onSaved();
	}
</script>

<AppDialog
	title={$t('climbing.paste_routes')}
	subtitle={$t('climbing.paste_hint')}
	icon={ListIcon}
	size="lg"
	busy={saving}
	isDirty={() => text.trim() !== ''}
	{onClose}
>
	<div class="grid gap-4 md:grid-cols-2">
		<div class="space-y-4">
			<div class="grid grid-cols-2 gap-4">
				<div>
					<label class="field-label" for="paste-discipline">{$t('climbing.discipline')}</label>
					<select id="paste-discipline" class="select mt-1 w-full" bind:value={discipline}>
						{#each DISCIPLINES as item (item)}
							<option value={item}>{$t(`climbing.discipline_${item}`)}</option>
						{/each}
					</select>
				</div>
				<div>
					<label class="field-label" for="paste-sector">{$t('climbing.sector')}</label>
					<select
						id="paste-sector"
						class="select mt-1 w-full"
						disabled={sectors.length === 0}
						bind:value={sector}
					>
						<option value="">–</option>
						{#each sectors as item (item.id)}<option value={item.id}>{item.name}</option>{/each}
					</select>
				</div>
			</div>
			<div>
				<label class="field-label" for="paste-text">{$t('climbing.paste_label')}</label>
				<textarea
					id="paste-text"
					class="textarea mt-1 w-full font-mono text-sm"
					rows="14"
					placeholder={'Ciao bella 6a+ 25m 11 bolts\nPillar 6b'}
					bind:value={text}
				></textarea>
			</div>
		</div>
		<div>
			<p class="field-label">
				{$t('climbing.route_count', { values: { count: routes.length } })}
			</p>
			<ul class="mt-1 divide-y divide-base-300 rounded-lg border border-base-300 empty:hidden">
				{#each routes as route, index (index)}
					<li class="flex items-center gap-2 px-3 py-2 text-sm">
						<span class="min-w-0 flex-1 truncate">{route.name}</span>
						<span class="shrink-0 text-base-content/70">
							{[
								route.length && `${route.length} m`,
								route.bolts && $t('climbing.bolt_count', { values: { count: route.bolts } })
							]
								.filter(Boolean)
								.join(' · ')}
						</span>
						{#if route.grade}<span class="badge badge-outline badge-sm font-semibold"
								>{route.grade}</span
							>{:else}<span class="text-xs text-warning">{$t('activities.no_grade')}</span>{/if}
					</li>
				{/each}
			</ul>
		</div>
	</div>

	{#snippet footer({ close })}
		<button type="button" class="btn btn-ghost" onclick={close}>{$t('adventures.cancel')}</button>
		<button
			type="button"
			class="btn btn-primary"
			disabled={saving || routes.length === 0}
			onclick={save}
		>
			{$t('climbing.add_routes', { values: { count: routes.length } })}
		</button>
	{/snippet}
</AppDialog>
