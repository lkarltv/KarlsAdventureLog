<script lang="ts">
	import { beforeNavigate, goto, invalidateAll } from '$app/navigation';
	import { onDestroy, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { climbingApi, type ClimbingRoute, type Topo } from '#lib/climbing.js';
	import RouteDialog from '#lib/components/climbing/RouteDialog.svelte';
	import TopoEditor from '#lib/components/climbing/TopoEditor.svelte';
	import { lineColor, type Line } from '#lib/components/climbing/topo.js';
	import GradeBadge from '#lib/components/activities/GradeBadge.svelte';
	import DeleteWarning from '#lib/components/DeleteWarning.svelte';
	import PageHeader from '#lib/components/shared/PageHeader.svelte';
	import type { PageData } from './$types';
	import DeleteIcon from '~icons/mdi/delete-outline';
	import DrawIcon from '~icons/mdi/draw';
	import Plus from '~icons/mdi/plus';

	let { data }: { data: PageData } = $props();

	const crag = $derived(data.crag);
	const topo = $derived(data.topo);
	/** The same numbers as on the crag's page: by sector, those without one last. */
	const routes = $derived([
		...crag.sectors.flatMap((sector) => crag.routes.filter((route) => route.sector === sector.id)),
		...crag.routes.filter((route) => !route.sector)
	]);
	const numbers = $derived(new Map(routes.map((route, index) => [route.id, index])));

	let lines = $state.raw<Line[]>(untrack(() => topo.lines as Line[]));
	const drawn = $derived(new Set(lines.map((line) => line.route)));
	let active = $state<string | null>(
		untrack(() => routes.find((route) => !drawn.has(route.id))?.id ?? routes[0]?.id ?? null)
	);
	let adding = $state(false);
	let deleting = $state(false);

	// -- saving: a moment after the last change, one request at a time

	let status = $state<'saved' | 'waiting' | 'saving' | 'failed'>('saved');
	let timer: ReturnType<typeof setTimeout> | undefined;
	let running: Promise<void> | null = null;

	function change(next: Line[]) {
		lines = next;
		status = 'waiting';
		clearTimeout(timer);
		timer = setTimeout(() => void save(), 700);
	}

	async function save(): Promise<void> {
		clearTimeout(timer);
		if (running) await running;
		if (status === 'saved') return;
		const sending = lines;
		status = 'saving';
		running = climbingApi<Topo>('PUT', `topos/${topo.id}/lines/`, { lines: sending }).then(
			(answer) => {
				running = null;
				if (!answer) status = 'failed';
				else if (lines === sending) status = 'saved';
			}
		);
		await running;
	}

	let leaving = false;
	beforeNavigate(({ cancel, to, willUnload }) => {
		if (leaving || deleting || status === 'saved') return;
		cancel();
		if (willUnload || !to) return;
		void save().then(() => {
			if (status !== 'saved') return;
			leaving = true;
			void goto(to.url);
		});
	});
	onDestroy(() => clearTimeout(timer));

	async function added(route: ClimbingRoute, again: boolean) {
		if (!again) adding = false;
		await invalidateAll();
		active = route.id;
	}

	async function remove() {
		if (await climbingApi('DELETE', `topos/${topo.id}/`)) await goto(`/climbing/${crag.id}`);
	}
</script>

<PageHeader
	title={topo.name || $t('climbing.topo')}
	icon={DrawIcon}
	trail={[
		{ label: $t('climbing.title'), href: '/climbing' },
		{ label: crag.location.name, href: `/climbing/${crag.id}` }
	]}
>
	{#snippet actions()}
		<span class="text-sm text-base-content/70" role="status">
			{#if status === 'failed'}
				<button type="button" class="btn btn-warning btn-sm" onclick={() => save()}>
					{$t('climbing.save_again')}
				</button>
			{:else}
				{status === 'saved' ? $t('climbing.saved') : $t('climbing.saving')}
			{/if}
		</span>
		<button
			type="button"
			class="btn btn-square btn-ghost btn-sm text-error"
			aria-label={$t('climbing.delete_topo')}
			title={$t('climbing.delete_topo')}
			onclick={() => (deleting = true)}
		>
			<DeleteIcon class="h-5 w-5" />
		</button>
		<a class="btn btn-primary btn-sm" href="/climbing/{crag.id}">{$t('climbing.done')}</a>
	{/snippet}
</PageHeader>

<div
	class="mx-auto grid max-w-screen-2xl items-start gap-4 px-4 py-4 sm:px-6 lg:grid-cols-[1fr_20rem]"
>
	{#if topo.photo}
		<TopoEditor
			src={topo.photo.image ?? ''}
			{lines}
			{active}
			{numbers}
			onChange={change}
			onPick={(route) => (active = route)}
		/>
	{:else}
		<p class="py-12 text-center text-base-content/70">{$t('climbing.photo_gone')}</p>
	{/if}

	<section class="rounded-box border border-base-300 bg-base-100 p-3 max-lg:order-first">
		<div class="mb-2 flex items-center justify-between gap-2">
			<h2 class="font-bold">{$t('climbing.routes')}</h2>
			<button type="button" class="btn btn-sm" onclick={() => (adding = true)}>
				<Plus class="h-4 w-4" />{$t('climbing.new_route')}
			</button>
		</div>
		<ul class="max-lg:max-h-48 max-lg:overflow-y-auto">
			{#each routes as route, index (route.id)}
				<li>
					<button
						type="button"
						aria-pressed={active === route.id}
						class={[
							'flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-start text-sm',
							active === route.id ? 'bg-primary/15 font-semibold' : 'hover:bg-base-200'
						]}
						onclick={() => (active = route.id)}
					>
						<span
							class={[
								'flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-xs font-bold',
								drawn.has(route.id) ? 'border-black/40 text-black' : 'border-base-content/40'
							]}
							style:background-color={drawn.has(route.id) ? lineColor(index) : undefined}
							>{index + 1}</span
						>
						<span class="min-w-0 flex-1 truncate">{route.name}</span>
						<GradeBadge grade={route.grade} system={route.grade_system} />
					</button>
				</li>
			{:else}
				<li class="py-6 text-center text-sm text-base-content/70">{$t('climbing.no_routes')}</li>
			{/each}
		</ul>
	</section>
</div>

{#if adding}
	<RouteDialog
		crag={crag.id}
		sectors={crag.sectors}
		start={{ sector: topo.sector }}
		onSaved={added}
		onClose={() => (adding = false)}
	/>
{/if}

{#if deleting}
	<DeleteWarning
		title={$t('climbing.delete_topo')}
		button_text={$t('adventures.delete')}
		description={$t('climbing.delete_topo_text')}
		is_delete
		on:close={() => (deleting = false)}
		on:confirm={remove}
	/>
{/if}
