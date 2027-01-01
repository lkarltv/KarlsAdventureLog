<script lang="ts">
	import { goto, invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { tick, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import {
		climbingApi,
		isSend,
		type Ascent,
		type ClimbingRoute,
		type Discipline
	} from '#lib/climbing.js';
	import AscentDialog from '#lib/components/climbing/AscentDialog.svelte';
	import AscentList from '#lib/components/climbing/AscentList.svelte';
	import CragDialog from '#lib/components/climbing/CragDialog.svelte';
	import NewTopoDialog from '#lib/components/climbing/NewTopoDialog.svelte';
	import RouteDialog from '#lib/components/climbing/RouteDialog.svelte';
	import RoutesPasteDialog from '#lib/components/climbing/RoutesPasteDialog.svelte';
	import SectorsDialog from '#lib/components/climbing/SectorsDialog.svelte';
	import StyleBadge from '#lib/components/climbing/StyleBadge.svelte';
	import TopoView from '#lib/components/climbing/TopoView.svelte';
	import { lineColor, type Line } from '#lib/components/climbing/topo.js';
	import GradeBadge from '#lib/components/activities/GradeBadge.svelte';
	import DeleteWarning from '#lib/components/DeleteWarning.svelte';
	import DetailCard from '#lib/components/detail/DetailCard.svelte';
	import DetailHeader from '#lib/components/detail/DetailHeader.svelte';
	import DetailMap from '#lib/components/detail/DetailMap.svelte';
	import DetailMapPin from '#lib/components/detail/DetailMapPin.svelte';
	import ImageDisplayModal from '#lib/components/ImageDisplayModal.svelte';
	import { makeCover } from '#lib/cover.js';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import Menu from '#lib/components/shared/Menu.svelte';
	import { normalizeBasemapType } from '#lib';
	import type { PageData } from './$types';
	import CheckIcon from '~icons/mdi/check-bold';
	import DeleteIcon from '~icons/mdi/delete-outline';
	import DrawIcon from '~icons/mdi/draw';
	import InfoIcon from '~icons/mdi/information-outline';
	import MapMarker from '~icons/mdi/map-marker';
	import PasteIcon from '~icons/mdi/playlist-plus';
	import Pencil from '~icons/mdi/pencil';
	import Plus from '~icons/mdi/plus';
	import ProjectIcon from '~icons/mdi/target';
	import RouteIcon from '~icons/mdi/chart-line-variant';
	import SectorIcon from '~icons/mdi/view-split-vertical';
	import Star from '~icons/mdi/star';

	let { data }: { data: PageData } = $props();

	const crag = $derived(data.crag);
	const session = $derived(data.session);
	/** By sector, in the order of the wall; those without a sector last. A route keeps one number everywhere. */
	const groups = $derived.by(() => {
		const known = new Set(crag.sectors.map((sector) => sector.id));
		const found = [
			...crag.sectors.map((sector) => ({
				id: sector.id,
				name: sector.name,
				routes: crag.routes.filter((route) => route.sector === sector.id)
			})),
			{
				id: '',
				name: '',
				routes: crag.routes.filter((route) => !route.sector || !known.has(route.sector))
			}
		];
		return found.filter((group) => group.id || group.routes.length > 0);
	});
	const numbers = $derived(
		new Map(groups.flatMap((group) => group.routes).map((route, index) => [route.id, index]))
	);
	const names = $derived(new Map(crag.routes.map((route) => [route.id, route.name])));

	let active = $state<string | null>(untrack(() => page.url.searchParams.get('route')));
	let topoAt = $state(0);
	const topo = $derived(crag.topos[Math.min(topoAt, crag.topos.length - 1)]);

	type Dialog =
		| { kind: 'crag' | 'route' | 'paste' | 'sectors' | 'topo' | 'delete-crag' }
		| { kind: 'edit-route' | 'delete-route'; route: ClimbingRoute }
		| { kind: 'ascent'; route: ClimbingRoute; ascent?: Ascent }
		| { kind: 'delete-ascent'; ascent: Ascent };
	let dialog = $state.raw<Dialog | null>(null);
	let last = $state<{ discipline?: Discipline; sector?: string | null }>({});
	let partner = $state('');
	let openAt = $state<number | null>(null);
	let basemapType = $state('default');
	$effect.pre(() => {
		basemapType = normalizeBasemapType(page.data.user?.map_style);
	});

	/** Opens a route in the list and shows it on a topo it is drawn on. */
	async function pick(id: string | null, scroll = false) {
		active = id;
		if (!id) return;
		const drawn = crag.topos.findIndex((item) => item.lines.some((line) => line.route === id));
		if (drawn >= 0 && !topo?.lines.some((line) => line.route === id)) topoAt = drawn;
		if (!scroll) return;
		await tick();
		document.getElementById(`route-${id}`)?.scrollIntoView({ block: 'center', behavior: 'smooth' });
	}
	$effect(() => {
		untrack(() => void pick(active, true));
	});

	async function changed(close = true) {
		if (close) dialog = null;
		await invalidateAll();
	}

	async function remove(path: string, after?: () => void) {
		if (!(await climbingApi('DELETE', path))) return;
		dialog = null;
		if (after) after();
		else await invalidateAll();
	}

	const facts = $derived(
		[
			crag.aspect && {
				label: $t('climbing.aspect'),
				value: $t(`climbing.aspect_${crag.aspect}`)
			},
			crag.rock && { label: $t('climbing.rock'), value: crag.rock },
			crag.approach_minutes != null && {
				label: $t('climbing.approach_time'),
				value: `${crag.approach_minutes} min`
			}
		].filter((fact): fact is { label: string; value: string } => Boolean(fact))
	);
	const sent = $derived(crag.routes.filter((route) => isSend(route.best_style)).length);
</script>

<svelte:head>
	<title>{crag.location.name} · AdventureLog</title>
</svelte:head>

<DetailHeader
	title={crag.location.name}
	emoji="🧗"
	images={data.images}
	onOpenImage={(index) => (openAt = index)}
>
	{#snippet chips()}
		<a class="link link-primary text-sm" href="/climbing">{$t('climbing.title')}</a>
		<span class="text-sm text-base-content/70">
			{$t('climbing.route_count', { values: { count: crag.routes.length } })}
			{#if sent > 0}· {$t('climbing.done_count', { values: { count: sent } })}{/if}
		</span>
		<a
			class="link link-primary inline-flex items-center gap-1 text-sm"
			href="/locations/{crag.location.id}"
		>
			<MapMarker class="h-4 w-4" />{$t('activities.open_place')}
		</a>
	{/snippet}
	{#snippet actions()}
		<button
			type="button"
			class="btn btn-primary btn-sm"
			onclick={() => (dialog = { kind: 'route' })}
		>
			<Plus class="h-5 w-5" />{$t('climbing.new_route')}
		</button>
		<Menu label={$t('detail.more')}>
			{#snippet children({ close })}
				{#each [{ kind: 'paste', icon: PasteIcon, label: $t('climbing.paste_routes') }, { kind: 'topo', icon: DrawIcon, label: $t('climbing.new_topo') }, { kind: 'sectors', icon: SectorIcon, label: $t('climbing.sectors') }, { kind: 'crag', icon: Pencil, label: $t('climbing.edit_crag') }, { kind: 'delete-crag', icon: DeleteIcon, label: $t('climbing.delete_crag') }] as item (item.kind)}
					<li>
						<button
							type="button"
							class={item.kind === 'delete-crag' ? 'text-error' : undefined}
							onclick={() => {
								close();
								dialog = { kind: item.kind } as Dialog;
							}}
						>
							<item.icon class="h-4 w-4" />{item.label}
						</button>
					</li>
				{/each}
			{/snippet}
		</Menu>
	{/snippet}
</DetailHeader>

<div class="mx-auto max-w-7xl space-y-4 px-4 py-4 sm:px-6">
	{#if session}
		<p class="alert alert-info text-sm">
			{$t('climbing.logging_for', { values: { name: session.name } })}
			<a class="link" href="/activities/{session.id}">{$t('climbing.back_to_activity')}</a>
		</p>
	{/if}
	<div class="grid items-start gap-4 lg:grid-cols-[1.15fr_1fr]">
		<div class="space-y-4 lg:sticky lg:top-20">
			{#if topo}
				<DetailCard title={topo.name || $t('climbing.topo')} icon={DrawIcon}>
					{#snippet actions()}
						<a class="btn btn-sm" href="/climbing/{crag.id}/topos/{topo.id}">
							<Pencil class="h-4 w-4" />{$t('climbing.draw')}
						</a>
					{/snippet}
					{#if topo.photo}
						<TopoView
							src={topo.photo.image ?? ''}
							lines={topo.lines as Line[]}
							{numbers}
							{names}
							{active}
							onPick={(id) => pick(active === id ? null : id, true)}
						/>
					{:else}
						<p class="py-8 text-center text-base-content/70">{$t('climbing.photo_gone')}</p>
					{/if}
					{#if crag.topos.length > 1}
						<div class="flex gap-2 overflow-x-auto">
							{#each crag.topos as item, index (item.id)}
								<button
									type="button"
									aria-pressed={item.id === topo.id}
									aria-label={item.name || $t('climbing.topo_number', { values: { n: index + 1 } })}
									title={item.name}
									class={[
										'h-14 w-20 shrink-0 overflow-hidden rounded-md border-2 bg-base-200',
										item.id === topo.id ? 'border-primary' : 'border-transparent'
									]}
									onclick={() => (topoAt = index)}
								>
									{#if item.photo}<img
											src={item.photo.image}
											alt=""
											class="h-full w-full object-cover"
										/>{/if}
								</button>
							{/each}
						</div>
					{/if}
				</DetailCard>
			{:else}
				<section class="rounded-box border border-dashed border-base-300 bg-base-100">
					<EmptyState icon={DrawIcon} title={$t('climbing.no_topo')} compact>
						<button type="button" class="btn btn-sm" onclick={() => (dialog = { kind: 'topo' })}>
							<Plus class="h-4 w-4" />{$t('climbing.new_topo')}
						</button>
					</EmptyState>
				</section>
			{/if}
		</div>

		<div class="space-y-4">
			<DetailCard title={$t('climbing.routes')} icon={RouteIcon}>
				{#each groups as group (group.id)}
					<section>
						{#if group.name}<h3 class="mb-1 text-sm font-bold text-base-content/70">
								{group.name}
							</h3>{:else if groups.length > 1}<h3
								class="mb-1 text-sm font-bold text-base-content/70"
							>
								{$t('climbing.no_sector')}
							</h3>{/if}
						<ul class="divide-y divide-base-300">
							{#each group.routes as route (route.id)}
								{@const number = numbers.get(route.id) ?? 0}
								<li
									id="route-{route.id}"
									class={['-mx-2 rounded-lg px-2', active === route.id && 'bg-base-200']}
								>
									<div class="flex items-center gap-2 py-2">
										<button
											type="button"
											class="flex min-w-0 flex-1 items-center gap-2 text-start"
											aria-expanded={active === route.id}
											onclick={() => pick(active === route.id ? null : route.id)}
										>
											<span
												class="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-black/40 text-xs font-bold text-black"
												style:background-color={lineColor(number)}>{number + 1}</span
											>
											<span class="min-w-0">
												<span class="block truncate font-medium">
													{route.name}
													{#if route.is_project}<ProjectIcon
															class="ms-1 inline h-4 w-4 text-warning"
															aria-label={$t('climbing.is_project')}
														/>{/if}
												</span>
												<span class="block text-xs text-base-content/70">
													{[
														$t(`climbing.discipline_${route.discipline}`),
														route.length && `${route.length} m`,
														route.pitches &&
															$t('climbing.pitch_count', { values: { count: route.pitches } }),
														route.bolts &&
															$t('climbing.bolt_count', { values: { count: route.bolts } })
													]
														.filter(Boolean)
														.join(' · ')}
													{#if route.stars}<span class="text-warning" title="{route.stars}/5"
															>· {#each { length: route.stars } as _, star (star)}<Star
																	class="inline h-3 w-3"
																/>{/each}</span
														>{/if}
												</span>
											</span>
										</button>
										<StyleBadge style={route.best_style} />
										<GradeBadge
											grade={route.grade}
											system={route.grade_system}
											french={route.grade_french}
										/>
										<button
											type="button"
											class="btn btn-square btn-sm"
											aria-label={$t('climbing.log_route', { values: { name: route.name } })}
											title={$t('climbing.log_ascent')}
											onclick={() => (dialog = { kind: 'ascent', route })}
										>
											<CheckIcon class="h-4 w-4" />
										</button>
									</div>
									{#if active === route.id}
										<div class="space-y-2 pb-3">
											{#if route.notes}<p class="text-sm whitespace-pre-line">{route.notes}</p>{/if}
											{#if route.ascents.length > 0}
												<AscentList
													ascents={route.ascents}
													showRoute={false}
													onEdit={(ascent) => (dialog = { kind: 'ascent', route, ascent })}
												/>
											{:else}
												<p class="text-sm text-base-content/70">{$t('climbing.not_tried')}</p>
											{/if}
											<div class="flex gap-2">
												<button
													type="button"
													class="btn btn-xs"
													onclick={() => (dialog = { kind: 'edit-route', route })}
												>
													<Pencil class="h-3.5 w-3.5" />{$t('climbing.edit_route')}
												</button>
												<button
													type="button"
													class="btn btn-ghost btn-xs text-error"
													onclick={() => (dialog = { kind: 'delete-route', route })}
												>
													<DeleteIcon class="h-3.5 w-3.5" />{$t('adventures.delete')}
												</button>
											</div>
										</div>
									{/if}
								</li>
							{/each}
						</ul>
					</section>
				{:else}
					<EmptyState
						icon={RouteIcon}
						title={$t('climbing.no_routes')}
						text={$t('climbing.no_routes_text')}
						compact
					>
						<button type="button" class="btn btn-sm" onclick={() => (dialog = { kind: 'paste' })}>
							<PasteIcon class="h-4 w-4" />{$t('climbing.paste_routes')}
						</button>
					</EmptyState>
				{/each}
			</DetailCard>

			{#if facts.length > 0 || crag.approach || crag.descent || crag.location.latitude != null}
				<DetailCard title={$t('climbing.about')} icon={InfoIcon}>
					{#if facts.length > 0}
						<dl class="flex flex-wrap gap-x-8 gap-y-2">
							{#each facts as fact (fact.label)}
								<div>
									<dt class="text-xs text-base-content/70">{fact.label}</dt>
									<dd class="font-medium">{fact.value}</dd>
								</div>
							{/each}
						</dl>
					{/if}
					{#each [{ label: $t('climbing.approach'), text: crag.approach }, { label: $t('climbing.descent'), text: crag.descent }].filter((item) => item.text) as item (item.label)}
						<div>
							<h3 class="text-xs text-base-content/70">{item.label}</h3>
							<p class="whitespace-pre-line">{item.text}</p>
						</div>
					{/each}
					{#if crag.location.latitude != null && crag.location.longitude != null}
						<DetailMap
							center={[crag.location.longitude, crag.location.latitude]}
							zoom={13}
							mapClass="h-56 w-full"
							bind:basemapType
						>
							<DetailMapPin lngLat={[crag.location.longitude, crag.location.latitude]} icon="🧗" />
						</DetailMap>
					{/if}
				</DetailCard>
			{/if}
		</div>
	</div>
</div>

{#if openAt !== null}
	<ImageDisplayModal
		images={data.images}
		initialIndex={openAt}
		name={crag.location.name}
		onMakeCover={data.ownsPlace ? (image) => makeCover(image, crag.location.id) : undefined}
		on:close={() => (openAt = null)}
	/>
{/if}

{#if dialog?.kind === 'crag'}
	<CragDialog {crag} onSaved={() => changed()} onClose={() => (dialog = null)} />
{:else if dialog?.kind === 'route'}
	<RouteDialog
		crag={crag.id}
		sectors={crag.sectors}
		start={last}
		onSaved={(route, again) => {
			last = { discipline: route.discipline, sector: route.sector };
			void changed(!again);
		}}
		onClose={() => (dialog = null)}
	/>
{:else if dialog?.kind === 'edit-route'}
	<RouteDialog
		crag={crag.id}
		sectors={crag.sectors}
		route={dialog.route}
		onSaved={() => changed()}
		onClose={() => (dialog = null)}
	/>
{:else if dialog?.kind === 'paste'}
	<RoutesPasteDialog
		crag={crag.id}
		sectors={crag.sectors}
		onSaved={() => changed()}
		onClose={() => (dialog = null)}
	/>
{:else if dialog?.kind === 'sectors'}
	<SectorsDialog
		crag={crag.id}
		sectors={crag.sectors}
		onChanged={() => changed(false)}
		onClose={() => (dialog = null)}
	/>
{:else if dialog?.kind === 'topo'}
	<NewTopoDialog
		{crag}
		onCreated={(created) => goto(`/climbing/${crag.id}/topos/${created.id}`)}
		onClose={() => (dialog = null)}
	/>
{:else if dialog?.kind === 'ascent'}
	{@const current = dialog}
	<AscentDialog
		route={current.route}
		ascent={current.ascent}
		triedBefore={current.route.ascents.length > 0}
		date={session?.date || undefined}
		activity={session?.id}
		{partner}
		onSaved={(ascent) => {
			partner = ascent.partner ?? '';
			void changed();
		}}
		onClose={() => (dialog = null)}
		onDelete={current.ascent
			? () => (dialog = { kind: 'delete-ascent', ascent: current.ascent! })
			: undefined}
	/>
{:else if dialog?.kind === 'delete-ascent'}
	{@const { ascent } = dialog}
	<DeleteWarning
		title={$t('climbing.delete_ascent')}
		button_text={$t('adventures.delete')}
		description={$t('climbing.delete_ascent_text')}
		is_delete
		on:close={() => (dialog = null)}
		on:confirm={() => remove(`ascents/${ascent.id}/`)}
	/>
{:else if dialog?.kind === 'delete-route'}
	{@const { route } = dialog}
	<DeleteWarning
		title={$t('climbing.delete_route', { values: { name: route.name } })}
		button_text={$t('adventures.delete')}
		description={$t('climbing.delete_route_text')}
		is_delete
		on:close={() => (dialog = null)}
		on:confirm={() => remove(`routes/${route.id}/`)}
	/>
{:else if dialog?.kind === 'delete-crag'}
	<DeleteWarning
		title={$t('climbing.delete_crag')}
		button_text={$t('adventures.delete')}
		description={$t('climbing.delete_crag_text')}
		is_delete
		on:close={() => (dialog = null)}
		on:confirm={() => remove(`crags/${crag.id}/`, () => goto('/climbing'))}
	/>
{/if}
