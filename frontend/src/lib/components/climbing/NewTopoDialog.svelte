<!-- Chooses the photo a new topo is drawn on: one the crag has, or one added here. -->
<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { climbingApi, type Crag, type Topo } from '#lib/climbing.js';
	import { parseImmichIntegration } from '#lib/integrations.js';
	import type { ContentImage } from '#lib/types.js';
	import ImageManagement from '#lib/components/ImageManagement.svelte';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import CheckIcon from '~icons/mdi/check-circle';
	import DrawIcon from '~icons/mdi/draw';

	interface Props {
		crag: Crag;
		onCreated: (topo: Topo) => void;
		onClose: () => void;
	}

	let { crag, onCreated, onClose }: Props = $props();

	let images = $state<ContentImage[]>([]);
	let chosen = $state<string | null>(null);
	let sector = $state('');
	let name = $state('');
	let immich = $state({ enabled: false, copyLocally: false });
	let loading = $state(true);
	let saving = $state(false);
	let known = new Set<string>();

	const used = $derived(new Set(crag.topos.map((topo) => topo.image)));
	const free = $derived(images.filter((image) => !image.video && !used.has(image.id)));

	onMount(async () => {
		const [place, integrations] = await Promise.all(
			[`/api/locations/${crag.location.id}/`, '/api/integrations/'].map((path) =>
				fetch(path)
					.then((response) => (response.ok ? response.json() : null))
					.catch(() => null)
			)
		);
		images = place?.images ?? [];
		known = new Set(images.map((image) => image.id));
		immich = parseImmichIntegration(integrations?.immich);
		loading = false;
	});

	// A photo just added is the one meant.
	function added(all: ContentImage[]) {
		const fresh = all.find((image) => !known.has(image.id));
		known = new Set(all.map((image) => image.id));
		if (fresh) chosen = fresh.id;
	}

	async function create() {
		if (!chosen) return;
		saving = true;
		const topo = await climbingApi<Topo>('POST', 'topos/', {
			crag: crag.id,
			image: chosen,
			name: name.trim(),
			sector: sector || null
		});
		saving = false;
		if (topo) onCreated(topo);
	}
</script>

<AppDialog
	title={$t('climbing.new_topo')}
	subtitle={$t('climbing.new_topo_hint')}
	icon={DrawIcon}
	size="lg"
	busy={saving}
	{onClose}
>
	{#if loading}
		<div class="flex justify-center py-12"><span class="loading loading-spinner"></span></div>
	{:else}
		{#if free.length > 0}
			<div class="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
				{#each free as image (image.id)}
					<button
						type="button"
						aria-pressed={chosen === image.id}
						aria-label={$t('climbing.choose_photo')}
						class={[
							'relative aspect-4/3 overflow-hidden rounded-lg border-2',
							chosen === image.id ? 'border-primary' : 'border-base-300'
						]}
						onclick={() => (chosen = image.id)}
					>
						<img src={image.image} alt="" class="h-full w-full object-cover" />
						{#if chosen === image.id}
							<CheckIcon
								class="absolute end-1.5 top-1.5 h-6 w-6 rounded-full bg-base-100 text-primary"
							/>
						{/if}
					</button>
				{/each}
			</div>
		{/if}
		<div class="mb-6 grid gap-4 sm:grid-cols-2">
			<div>
				<label class="field-label" for="topo-name">{$t('climbing.topo_name')}</label>
				<input id="topo-name" class="input mt-1 w-full" maxlength="200" bind:value={name} />
			</div>
			{#if crag.sectors.length > 0}
				<div>
					<label class="field-label" for="topo-sector">{$t('climbing.sector')}</label>
					<select id="topo-sector" class="select mt-1 w-full" bind:value={sector}>
						<option value="">–</option>
						{#each crag.sectors as item (item.id)}<option value={item.id}>{item.name}</option
							>{/each}
					</select>
				</div>
			{/if}
		</div>
		<ImageManagement
			bind:images
			objectId={crag.location.id}
			contentType="location"
			defaultSearchTerm={crag.location.name}
			immichIntegration={immich.enabled}
			copyImmichLocally={immich.copyLocally}
			on:imagesUpdated={(event) => added(event.detail)}
		/>
	{/if}

	{#snippet footer({ close })}
		<button type="button" class="btn btn-ghost" onclick={close}>{$t('adventures.cancel')}</button>
		<button type="button" class="btn btn-primary" disabled={saving || !chosen} onclick={create}>
			{$t('climbing.draw_routes')}
		</button>
	{/snippet}
</AppDialog>
