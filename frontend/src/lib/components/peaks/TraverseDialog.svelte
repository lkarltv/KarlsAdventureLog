<!-- Joins recordings into one outing: a new one, or to change. -->
<script lang="ts">
	import { page } from '$app/state';
	import { onDestroy, onMount, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { SvelteMap } from 'svelte/reactivity';
	import { formatDistance, getActivityIcon } from '#lib';
	import { dateFormatFromUser } from '#lib/dateFormat.js';
	import { formatDateInTimezone, localTimeZone } from '#lib/dateUtils.js';
	import { mountainApi, type Traverse } from '#lib/mountains.js';
	import type { ActivityLog, LoggedActivity } from '#lib/types.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import RouteIcon from '~icons/mdi/map-marker-path';

	interface Props {
		traverse?: Traverse;
		onSaved: (traverse: Traverse) => void;
		onClose: () => void;
	}

	let { traverse, onSaved, onClose }: Props = $props();

	const units = $derived(page.data.user?.measurement_system ?? 'metric');
	const dateFormat = $derived(dateFormatFromUser(page.data?.user));
	let name = $state(untrack(() => traverse?.name ?? ''));
	let notes = $state(untrack(() => traverse?.notes ?? ''));
	const chosen = new SvelteMap<string, LoggedActivity>(
		untrack(() =>
			((traverse?.activities ?? []) as unknown as LoggedActivity[]).map((item) => [item.id, item])
		)
	);
	let q = $state('');
	let found = $state.raw<LoggedActivity[]>([]);
	let saving = $state(false);
	let timer: ReturnType<typeof setTimeout> | undefined;
	let latest = 0;

	// The chosen ones stay in sight whatever is searched for.
	const rows = $derived([...chosen.values(), ...found.filter((item) => !chosen.has(item.id))]);

	async function search() {
		const mine = ++latest;
		const params = new URLSearchParams({ page_size: '50', ordering: '-start_date' });
		if (q.trim()) params.set('q', q.trim());
		const log = await mountainApi<ActivityLog>('GET', `activities/log/?${params}`);
		if (mine === latest) found = log?.results ?? [];
	}

	async function save(event: SubmitEvent) {
		event.preventDefault();
		saving = true;
		const saved = await mountainApi<Traverse>(
			traverse ? 'PATCH' : 'POST',
			traverse ? `traverses/${traverse.id}/` : 'traverses/',
			{ name: name.trim(), notes, activity_ids: [...chosen.keys()] }
		);
		saving = false;
		if (saved) onSaved(saved);
	}

	onMount(() => void search());
	onDestroy(() => clearTimeout(timer));
</script>

<AppDialog
	title={traverse ? $t('peaks.edit_traverse') : $t('peaks.new_traverse')}
	subtitle={$t('peaks.traverse_hint')}
	icon={RouteIcon}
	busy={saving}
	{onClose}
>
	<form id="traverse-form" class="space-y-4" onsubmit={save}>
		<div>
			<label class="field-label" for="traverse-name">{$t('adventures.name')}</label>
			<input
				id="traverse-name"
				class="input mt-1 w-full"
				maxlength="200"
				required
				bind:value={name}
			/>
		</div>
		<div>
			<label class="field-label" for="traverse-search">{$t('peaks.recordings')}</label>
			<input
				id="traverse-search"
				type="search"
				class="input input-sm mt-1 w-full"
				placeholder={$t('peaks.search_recordings')}
				bind:value={q}
				oninput={() => {
					clearTimeout(timer);
					timer = setTimeout(() => void search(), 250);
				}}
				onkeydown={(event) => event.key === 'Enter' && event.preventDefault()}
			/>
			<ul
				class="mt-2 max-h-72 divide-y divide-base-300 overflow-y-auto rounded-lg border border-base-300"
			>
				{#each rows as item (item.id)}
					<li>
						<label class="flex cursor-pointer items-center gap-3 px-3 py-2 text-sm">
							<input
								type="checkbox"
								class="checkbox checkbox-sm"
								checked={chosen.has(item.id)}
								onchange={() => {
									if (!chosen.delete(item.id)) chosen.set(item.id, item);
								}}
							/>
							<span aria-hidden="true">{getActivityIcon(item.sport_type)}</span>
							<span class="min-w-0 flex-1">
								<span class="block truncate font-medium">{item.name}</span>
								<span class="block text-xs text-base-content/70">
									{[
										item.start_date &&
											formatDateInTimezone(
												item.start_date,
												item.timezone || localTimeZone(),
												dateFormat
											),
										item.distance && formatDistance(units, item.distance)
									]
										.filter(Boolean)
										.join(' · ')}
								</span>
							</span>
						</label>
					</li>
				{:else}
					<li class="px-3 py-6 text-center text-sm text-base-content/70">
						{$t('peaks.no_recordings')}
					</li>
				{/each}
			</ul>
		</div>
		<div>
			<label class="field-label" for="traverse-notes">{$t('adventures.notes')}</label>
			<textarea id="traverse-notes" class="textarea mt-1 w-full" rows="3" bind:value={notes}
			></textarea>
		</div>
	</form>

	{#snippet footer({ close })}
		<button type="button" class="btn btn-ghost" onclick={close}>{$t('adventures.cancel')}</button>
		<button
			type="submit"
			form="traverse-form"
			class="btn btn-primary"
			disabled={saving || !name.trim() || chosen.size === 0}
		>
			{$t('peaks.save_traverse', { values: { count: chosen.size } })}
		</button>
	{/snippet}
</AppDialog>
