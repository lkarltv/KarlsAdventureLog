<!-- On a place's menu: its crag page, or a way to make the place a crag. -->
<script lang="ts">
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { climbingApi, type Crag, type CragSummary } from '#lib/climbing.js';
	import { sectionIcons } from '#lib/icons.js';

	interface Props {
		location: string;
		close: () => void;
	}

	let { location, close }: Props = $props();

	let crag = $state<CragSummary | null | undefined>(undefined);
	let making = $state(false);

	onMount(async () => {
		crag = (await climbingApi<CragSummary[]>('GET', `crags/?location=${location}`))?.[0] ?? null;
	});

	async function make() {
		making = true;
		const made = await climbingApi<Crag>('POST', 'crags/', { location });
		making = false;
		close();
		if (made) await goto(`/climbing/${made.id}`);
	}
</script>

<li>
	{#if crag}
		<a href="/climbing/{crag.id}">
			<sectionIcons.climbing class="h-4 w-4" />{$t('climbing.open_crag')}
		</a>
	{:else}
		<button type="button" disabled={crag === undefined || making} onclick={make}>
			<sectionIcons.climbing class="h-4 w-4" />{$t('climbing.make_crag')}
		</button>
	{/if}
</li>
