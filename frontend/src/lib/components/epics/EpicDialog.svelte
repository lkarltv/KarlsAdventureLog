<!-- A new epic, or one to change: its name, and its activities from files or from the log. -->
<script lang="ts">
	import { page } from '$app/state';
	import { onDestroy, onMount, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { SvelteMap } from 'svelte/reactivity';
	import { formatDistance, getActivityIcon } from '#lib';
	import { dateFormatFromUser } from '#lib/dateFormat.js';
	import { formatDateInTimezone, localTimeZone } from '#lib/dateUtils.js';
	import type { Epic } from '#lib/epics.js';
	import { mountainApi } from '#lib/mountains.js';
	import type { Activity, ActivityLog, LoggedActivity } from '#lib/types.js';
	import ActivityFiles from '#lib/components/activities/ActivityFiles.svelte';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import Tabs from '#lib/components/shared/Tabs.svelte';
	import Close from '~icons/mdi/close';
	import EpicIcon from '~icons/mdi/flag-variant';
	import FileUploadIcon from '~icons/mdi/file-upload-outline';
	import ListIcon from '~icons/mdi/format-list-checks';
	import Plus from '~icons/mdi/plus';

	interface Props {
		epic?: Epic;
		/** Activities to start with. */
		preset?: LoggedActivity[];
		onSaved: (epic: Epic) => void;
		/** Whether files were imported on the way. */
		onClose: (imported: boolean) => void;
	}

	let { epic, preset = [], onSaved, onClose }: Props = $props();

	const DAYS_AROUND = 3;
	const units = $derived(page.data.user?.measurement_system ?? 'metric');
	const dateFormat = $derived(dateFormatFromUser(page.data?.user));
	let name = $state(untrack(() => epic?.name ?? ''));
	let notes = $state(untrack(() => epic?.notes ?? ''));
	const chosen = new SvelteMap<string, LoggedActivity>(
		untrack(() => (epic?.activities ?? preset).map((item) => [item.id, item]))
	);
	const before = untrack(() => JSON.stringify([name, notes, [...chosen.keys()].sort()]));
	const isDirty = () => JSON.stringify([name, notes, [...chosen.keys()].sort()]) !== before;

	let source = $state('log');
	let q = $state('');
	let around = $state.raw<LoggedActivity[]>([]);
	let found = $state.raw<LoggedActivity[]>([]);
	let saving = $state(false);
	let importing = $state(false);
	let imported = false;
	let timer: ReturnType<typeof setTimeout> | undefined;

	const inOrder = $derived(
		[...chosen.values()].sort((a, b) => (a.start_date ?? '9').localeCompare(b.start_date ?? '9'))
	);
	const open = (item: LoggedActivity) => !chosen.has(item.id);
	const nearby = $derived(q.trim() ? [] : around.filter(open));
	const others = $derived(
		found.filter((item) => open(item) && !nearby.some((other) => other.id === item.id))
	);

	async function log(query: Record<string, string>) {
		const params = new URLSearchParams({ page_size: '50', ordering: '-start_date', ...query });
		return (await mountainApi<ActivityLog>('GET', `activities/log/?${params}`))?.results ?? [];
	}

	let latest = 0;
	async function search() {
		const mine = ++latest;
		const results = await log(q.trim() ? { q: q.trim() } : {});
		if (mine === latest) found = results;
	}

	/** The days around what is chosen: what else belongs to an adventure is most likely there. */
	const span = $derived.by(() => {
		const days = inOrder.flatMap((item) => (item.start_date ? [Date.parse(item.start_date)] : []));
		if (days.length === 0) return null;
		const day = (time: number, by: number) =>
			new Date(time + by * 86_400_000).toISOString().slice(0, 10);
		return `${day(days[0], -DAYS_AROUND)}/${day(days[days.length - 1], DAYS_AROUND)}`;
	});
	$effect(() => {
		const wanted = span;
		if (!wanted) {
			around = [];
			return;
		}
		const [since, until] = wanted.split('/');
		void log({ since, until }).then((results) => {
			if (wanted === span) around = results;
		});
	});

	/** A file of a recording that is here already: that one is meant. */
	async function addById(id: string) {
		if (chosen.has(id)) return;
		const activity = await mountainApi<Activity>('GET', `activities/${id}/`);
		if (activity) chosen.set(id, activity as unknown as LoggedActivity);
	}

	async function save(event: SubmitEvent) {
		event.preventDefault();
		saving = true;
		const saved = await mountainApi<Epic>(
			epic ? 'PATCH' : 'POST',
			epic ? `epics/${epic.id}/` : 'epics/',
			{ name: name.trim(), notes, activity_ids: [...chosen.keys()] }
		);
		saving = false;
		if (saved) onSaved(saved);
	}

	onMount(() => void search());
	onDestroy(() => clearTimeout(timer));
</script>

{#snippet about(item: LoggedActivity)}
	<span aria-hidden="true">{getActivityIcon(item.sport_type)}</span>
	<span class="min-w-0 flex-1 text-start">
		<span class="block truncate font-medium">{item.name}</span>
		<span class="block text-xs text-base-content/70">
			{[
				item.start_date &&
					formatDateInTimezone(item.start_date, item.timezone || localTimeZone(), dateFormat),
				item.distance && formatDistance(units, item.distance)
			]
				.filter(Boolean)
				.join(' · ')}
		</span>
	</span>
{/snippet}

{#snippet offered(item: LoggedActivity)}
	{@const taken = item.epic && item.epic.id !== epic?.id ? item.epic : null}
	<li>
		<button
			type="button"
			class="flex w-full cursor-pointer items-center gap-3 px-3 py-2 text-sm hover:bg-base-200 disabled:cursor-not-allowed disabled:opacity-60"
			disabled={Boolean(taken)}
			onclick={() => chosen.set(item.id, item)}
		>
			{@render about(item)}
			{#if taken}
				<span class="badge badge-ghost badge-sm max-w-40 shrink-0">
					<span class="truncate">{$t('epics.part_of', { values: { name: taken.name } })}</span>
				</span>
			{:else}<Plus class="h-5 w-5 shrink-0 text-primary" aria-label={$t('epics.add')} />{/if}
		</button>
	</li>
{/snippet}

<AppDialog
	title={epic ? $t('epics.edit') : $t('epics.new')}
	subtitle={$t('epics.hint')}
	icon={EpicIcon}
	busy={saving || importing}
	{isDirty}
	onClose={() => onClose(imported)}
>
	<div class="space-y-4">
		<form id="epic-form" onsubmit={save}>
			<label class="field-label" for="epic-name">{$t('adventures.name')}</label>
			<input
				id="epic-name"
				class="input mt-1 w-full"
				maxlength="200"
				required
				placeholder={$t('epics.name_example')}
				bind:value={name}
			/>
		</form>

		{#if inOrder.length > 0}
			<section aria-labelledby="epic-chosen">
				<h3 id="epic-chosen" class="field-label">
					{$t('epics.activity_count', { values: { count: inOrder.length } })}
				</h3>
				<ul
					class="mt-1 max-h-56 divide-y divide-base-300 overflow-y-auto rounded-lg border border-base-300"
				>
					{#each inOrder as item (item.id)}
						<li class="flex items-center gap-3 px-3 py-2 text-sm">
							{@render about(item)}
							<button
								type="button"
								class="btn btn-square btn-ghost btn-xs"
								aria-label="{$t('epics.take_out')}: {item.name}"
								title={$t('epics.take_out')}
								onclick={() => chosen.delete(item.id)}
							>
								<Close class="h-4 w-4" />
							</button>
						</li>
					{/each}
				</ul>
			</section>
		{/if}

		<section>
			<h3 class="field-label mb-1">{$t('epics.add_activities')}</h3>
			<Tabs
				tabs={[
					{ id: 'log', label: $t('epics.from_log'), icon: ListIcon },
					{ id: 'files', label: $t('epics.from_files'), icon: FileUploadIcon }
				]}
				value={source}
				label={$t('epics.add_activities')}
				onChange={(id) => (source = id)}
			/>
			<!-- Both stay: files go on being sent while the log is open. -->
			<div class="mt-3" hidden={source !== 'files'}>
				<ActivityFiles
					compact
					bind:running={importing}
					onImported={(activity) => {
						imported = true;
						chosen.set(activity.id, activity);
					}}
					onDuplicate={addById}
				/>
			</div>
			<div class="mt-3" hidden={source !== 'log'}>
				<input
					type="search"
					class="input input-sm w-full"
					aria-label={$t('epics.search')}
					placeholder={$t('epics.search')}
					bind:value={q}
					oninput={() => {
						clearTimeout(timer);
						timer = setTimeout(() => void search(), 250);
					}}
				/>
				<div class="mt-2 max-h-72 overflow-y-auto rounded-lg border border-base-300">
					{#if nearby.length > 0}
						<h4 class="bg-base-200 px-3 py-1 text-xs font-semibold">{$t('epics.around')}</h4>
						<ul class="divide-y divide-base-300">
							{#each nearby as item (item.id)}{@render offered(item)}{/each}
						</ul>
						{#if others.length > 0}
							<h4 class="bg-base-200 px-3 py-1 text-xs font-semibold">{$t('epics.others')}</h4>
						{/if}
					{/if}
					<ul class="divide-y divide-base-300">
						{#each others as item (item.id)}{@render offered(item)}{/each}
					</ul>
					{#if nearby.length + others.length === 0}
						<p class="px-3 py-6 text-center text-sm text-base-content/70">
							{$t('epics.nothing_found')}
						</p>
					{/if}
				</div>
			</div>
		</section>

		<div>
			<label class="field-label" for="epic-notes">{$t('adventures.notes')}</label>
			<textarea id="epic-notes" class="textarea mt-1 w-full" rows="3" bind:value={notes}></textarea>
		</div>
	</div>

	{#snippet footer({ close })}
		<button type="button" class="btn btn-ghost" disabled={importing} onclick={close}>
			{$t('adventures.cancel')}
		</button>
		<button
			type="submit"
			form="epic-form"
			class="btn btn-primary"
			disabled={saving || importing || !name.trim() || chosen.size === 0}
		>
			{epic ? $t('activities.save_changes') : $t('epics.create')}
		</button>
	{/snippet}
</AppDialog>
