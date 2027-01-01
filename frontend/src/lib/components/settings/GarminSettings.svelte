<!-- Garmin Connect: the key, what to bring in, and how the last sync went. -->
<script lang="ts">
	import { onDestroy, onMount, untrack } from 'svelte';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import { apiErrorMessage, type Schemas } from '#lib/api/index.js';
	import WatchLogo from '#lib/assets/watch.svg';
	import { dateFormatFromUser } from '#lib/dateFormat.js';
	import { formatDateInTimezone, localTimeZone } from '#lib/dateUtils.js';
	import { followGarmin, syncGarmin, type GarminIntegration } from '#lib/garmin.js';
	import { addToast } from '#lib/toasts.js';
	import IntegrationRow from './IntegrationRow.svelte';
	import SyncIcon from '~icons/mdi/sync';

	const URL = '/api/integrations/garmin/';
	const SPORTS = [
		'walking_hiking',
		'climbing_adventure',
		'running',
		'cycling',
		'winter_sports',
		'water_sports',
		'fitness_gym',
		'racket_sports',
		'team_sports',
		'other_sports'
	] as const;

	let { initial = null }: { initial?: GarminIntegration | null } = $props();

	let garmin = $state.raw<GarminIntegration | null>(untrack(() => initial));
	let editing = $state(false);
	let saving = $state(false);
	let key = $state('');
	let from = $state('');
	let auto = $state(true);
	let sports = $state<string[]>([]);
	let leftOut = $state.raw<Schemas['GarminLeftOut'][]>([]);
	const leaving = new AbortController();
	onDestroy(() => leaving.abort());

	const dateFormat = $derived(dateFormatFromUser(page.data?.user));
	const day = (value: string) => formatDateInTimezone(value, localTimeZone(), dateFormat);
	const detail = $derived(
		!garmin
			? undefined
			: garmin.syncing
				? garmin.waiting
					? $t('garmin.syncing_left', { values: { count: garmin.waiting } })
					: $t('garmin.syncing')
				: garmin.last_synced_at
					? $t('garmin.last_sync', {
							values: {
								when: new Date(garmin.last_synced_at).toLocaleString(),
								count: garmin.last_imported
							}
						})
					: undefined
	);

	function edit() {
		key = '';
		const monthAgo = new Date();
		monthAgo.setDate(monthAgo.getDate() - 30);
		from = garmin?.sync_from ?? monthAgo.toISOString().slice(0, 10);
		auto = garmin?.auto_sync ?? true;
		sports = garmin
			? [...(garmin.sports ?? [])]
			: SPORTS.filter((s) => !['fitness_gym', 'racket_sports', 'team_sports'].includes(s));
		editing = true;
	}

	async function readLeftOut() {
		const response = await fetch(`${URL}left-out/`).catch(() => null);
		if (response?.ok) leftOut = await response.json();
	}

	async function follow(run: () => Promise<GarminIntegration>) {
		try {
			const done = await run();
			if (leaving.signal.aborted) return;
			if (!done.last_error)
				addToast('success', $t('garmin.done', { values: { count: done.last_imported } }));
			await readLeftOut();
		} catch {
			if (!leaving.signal.aborted) addToast('error', $t('garmin.sync_failed'));
		}
	}
	const see = (state: GarminIntegration) => (garmin = state);
	const sync = () => follow(() => syncGarmin(see, leaving.signal));

	async function save(event: SubmitEvent) {
		event.preventDefault();
		saving = true;
		const isNew = !garmin;
		try {
			const response = await fetch(URL, {
				method: isNew ? 'POST' : 'PATCH',
				headers: { 'Content-Type': 'application/json' },
				// The saved key is not shown. A blank field means leave it alone.
				body: JSON.stringify({
					sync_from: from,
					auto_sync: auto,
					sports,
					...((isNew || key.trim()) && { api_key: key.trim() })
				})
			});
			const body = await response.json();
			if (!response.ok) {
				addToast('error', apiErrorMessage(body, $t('garmin.connection_error')));
				return;
			}
			garmin = body as GarminIntegration;
			editing = false;
			if (isNew) void follow(() => followGarmin(garmin!, see, leaving.signal));
			else void sync();
		} catch {
			addToast('error', $t('garmin.connection_error'));
		} finally {
			saving = false;
		}
	}

	async function disconnect() {
		const response = await fetch(URL, { method: 'DELETE' }).catch(() => null);
		if (!response?.ok) return addToast('error', $t('garmin.connection_error'));
		garmin = null;
		leftOut = [];
		editing = false;
		addToast('success', $t('garmin.disconnected'));
	}

	onMount(() => {
		if (!garmin) return;
		if (garmin.syncing) void follow(() => followGarmin(garmin!, see, leaving.signal));
		else void readLeftOut();
	});
</script>

{#snippet form()}
	<form class="space-y-4" onsubmit={save}>
		<div>
			<label class="field-label" for="garmin-key">{$t('garmin.api_key')}</label>
			<input
				id="garmin-key"
				type="password"
				class="input w-full"
				autocomplete="off"
				required={!garmin}
				aria-describedby="garmin-key-hint"
				bind:value={key}
			/>
			<p id="garmin-key-hint" class="field-hint">
				{$t(garmin ? 'immich.api_key_keep' : 'garmin.api_key_hint')}
				<a
					class="link link-primary"
					href="https://connect.garmin.com/app/settings/personalApiToken"
					target="_blank"
					rel="noopener noreferrer">{$t('garmin.open_key_page')}</a
				>
			</p>
		</div>
		<div>
			<label class="field-label" for="garmin-from">{$t('garmin.from')}</label>
			<input
				id="garmin-from"
				type="date"
				class="input w-full"
				required
				aria-describedby="garmin-from-hint"
				bind:value={from}
			/>
			<p id="garmin-from-hint" class="field-hint">{$t('garmin.from_hint')}</p>
		</div>
		<fieldset>
			<legend class="field-label">{$t('garmin.sports')}</legend>
			<div class="mt-1 grid gap-2 sm:grid-cols-2">
				{#each SPORTS as sport (sport)}
					<label class="flex cursor-pointer items-center gap-2 text-sm">
						<input type="checkbox" class="checkbox checkbox-sm" value={sport} bind:group={sports} />
						{$t(`profile.cat_${sport}`)}
					</label>
				{/each}
			</div>
		</fieldset>
		<label class="field-toggle">
			<input type="checkbox" class="toggle toggle-primary" bind:checked={auto} />
			<span>
				<span class="font-semibold">{$t('garmin.auto')}</span>
				<span class="block text-sm text-base-content/70">{$t('garmin.auto_hint')}</span>
			</span>
		</label>
		<div class="flex flex-wrap justify-end gap-2">
			<button
				type="button"
				class="btn btn-outline"
				disabled={saving}
				onclick={() => (editing = false)}>{$t('settings.integrations_hub.cancel')}</button
			>
			<button type="submit" class="btn btn-primary" disabled={saving || sports.length === 0}>
				{#if saving}<span class="loading loading-sm loading-spinner"></span>{/if}
				{$t(garmin ? 'settings.integrations_hub.update' : 'settings.integrations_hub.connect')}
			</button>
		</div>
	</form>
{/snippet}

{#snippet report()}
	{#if garmin?.last_error}
		<p class="text-sm text-error" role="alert">{garmin.last_error}</p>
	{/if}
	{#if leftOut.length > 0}
		<details class="text-sm">
			<summary class="cursor-pointer font-medium">
				{$t('garmin.left_out', { values: { count: leftOut.length } })}
			</summary>
			<ul class="mt-2 max-h-64 space-y-1 overflow-y-auto">
				{#each leftOut as item (item.garmin_id)}
					<li>
						<a
							class="link"
							href="https://connect.garmin.com/modern/activity/{item.garmin_id}"
							target="_blank"
							rel="noopener noreferrer">{item.name || item.garmin_id}</a
						>{#if item.start_date}{' · '}{day(item.start_date)}{/if}
						<span class="text-base-content/70">
							– {item.outcome === 'no_gps' ? $t('garmin.no_gps') : item.message}
						</span>
					</li>
				{/each}
			</ul>
		</details>
	{/if}
{/snippet}

<IntegrationRow
	name="Garmin Connect"
	logo={WatchLogo}
	description={$t('garmin.description')}
	docs="https://developer.garmin.com/gc-developer-program/personal/personal-faq/"
	on={Boolean(garmin)}
	{detail}
	children={editing ? form : garmin?.last_error || leftOut.length > 0 ? report : undefined}
>
	{#snippet actions()}
		{#if garmin}
			<button type="button" class="btn btn-primary btn-sm" disabled={garmin.syncing} onclick={sync}>
				<SyncIcon
					class={['h-4 w-4', garmin.syncing && 'animate-spin motion-reduce:animate-none']}
				/>
				{$t('garmin.sync_now')}
			</button>
			<button type="button" class="btn btn-outline btn-sm" disabled={editing} onclick={edit}>
				{$t('settings.integrations_hub.edit')}
			</button>
			<button type="button" class="btn btn-outline btn-error btn-sm" onclick={disconnect}>
				{$t('settings.integrations_hub.disconnect')}
			</button>
		{:else if !editing}
			<button type="button" class="btn btn-primary btn-sm" onclick={edit}>
				{$t('settings.integrations_hub.connect')}
			</button>
		{/if}
	{/snippet}
</IntegrationRow>
