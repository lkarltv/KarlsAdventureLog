<!-- One of your own places by name, or the name of a new one. -->
<script lang="ts">
	import { onDestroy } from 'svelte';
	import { t } from 'svelte-i18n';

	type Place = { id: string; name: string };

	interface Props {
		id: string;
		label: string;
		name: string;
		/** The place of exactly that name; null for a new one. */
		place?: Place | null;
		/** Say below the field that a new name makes a new place. */
		hint?: boolean;
		required?: boolean;
	}

	let {
		id,
		label,
		name = $bindable(),
		place = $bindable(null),
		hint = true,
		required = false
	}: Props = $props();

	let found = $state.raw<Place[]>([]);
	let timer: ReturnType<typeof setTimeout> | undefined;
	let latest = 0;

	const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

	async function search() {
		const mine = ++latest;
		const params = new URLSearchParams({ ordering: '-updated_at', page_size: '20' });
		if (name.trim()) params.set('q', name.trim());
		const response = await fetch(`/api/locations/?${params}`).catch(() => null);
		const data = response?.ok ? await response.json().catch(() => null) : null;
		if (mine !== latest) return;
		found = ((data?.results ?? []) as Place[]).map(({ id, name }) => ({ id, name }));
		place = found.find((item) => same(item.name, name)) ?? null;
	}

	function typed() {
		place = found.find((item) => same(item.name, name)) ?? null;
		clearTimeout(timer);
		timer = setTimeout(() => void search(), 250);
	}

	onDestroy(() => clearTimeout(timer));
</script>

<div>
	<label class="field-label" for={id}>{label}</label>
	<input
		{id}
		class="input mt-1 w-full"
		list="{id}-places"
		maxlength="200"
		autocomplete="off"
		{required}
		bind:value={name}
		oninput={typed}
		onfocus={() => found.length === 0 && void search()}
	/>
	<datalist id="{id}-places">
		{#each found as item (item.id)}<option value={item.name}></option>{/each}
	</datalist>
	{#if hint && name.trim() && !place}
		<p class="mt-1 text-xs text-base-content/70">{$t('activities.new_place_hint')}</p>
	{/if}
</div>
