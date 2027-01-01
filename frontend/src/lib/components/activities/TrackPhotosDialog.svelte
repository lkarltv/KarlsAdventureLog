<!-- Immich photos and videos taken on an activity: choose which to keep with it. -->
<script lang="ts" module>
	export type TrackPhoto = {
		id: string;
		file_name: string;
		is_video: boolean;
		taken: string;
		latitude: number;
		longitude: number;
		distance: number;
		off_track: number;
		position_from: 'photo' | 'track';
		added: boolean;
		image_url: string;
	};
</script>

<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { SvelteSet } from 'svelte/reactivity';
	import { formatDistance } from '#lib';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { pick } from '#lib/selection.js';
	import { addToast } from '#lib/toasts.js';
	import SelectPhotos from '#lib/components/shared/SelectPhotos.svelte';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import VideoMark from '#lib/components/VideoMark.svelte';
	import CheckIcon from '~icons/mdi/check-circle';
	import ImagePlus from '~icons/mdi/image-plus';

	interface Props {
		activityId: string;
		units: 'metric' | 'imperial';
		onAdded: () => void;
		onClose: () => void;
	}

	let { activityId, units, onAdded, onClose }: Props = $props();

	let photos = $state.raw<TrackPhoto[]>([]);
	let loading = $state(true);
	let saving = $state(false);
	let error = $state('');
	let offset = $state(0);
	const chosen = new SvelteSet<string>();
	let lastClicked: string | null = null;

	// How far a photo's own position may be off. Everything is asked for, so changing it costs no search
	// and the ones it hides can be counted.
	const ANYWHERE = 21_000_000;
	const REACHES = [100, 300, 1000, 5000, ANYWHERE];
	const REACH_KEY = 'track-photos-reach';
	let reach = $state(300);
	const shown = $derived(photos.filter((photo) => photo.added || photo.off_track <= reach));
	const open = $derived(shown.filter((photo) => !photo.added));
	const picked = $derived(open.filter((photo) => chosen.has(photo.id)));
	const hidden = $derived(photos.length - shown.length);

	function setReach(next: number) {
		reach = next;
		try {
			localStorage.setItem(REACH_KEY, String(next));
		} catch {
			// Only a convenience: without storage it starts at the default next time.
		}
	}
	let latest = 0;

	async function load() {
		const mine = ++latest;
		loading = true;
		error = '';
		const params = new URLSearchParams({
			activity: activityId,
			max_off_track: String(ANYWHERE),
			clock_offset_minutes: String(Math.round(offset) || 0)
		});
		const response = await fetch(`/api/integrations/immich/track-photos/?${params}`).catch(
			() => null
		);
		const data = await response?.json().catch(() => null);
		if (mine !== latest) return;
		loading = false;
		chosen.clear();
		if (!response?.ok) {
			photos = [];
			error = apiErrorMessage(data, $t('track_photos.failed'));
			return;
		}
		photos = data;
		// The far ones too, so they come chosen when they are let in.
		for (const photo of photos) if (!photo.added) chosen.add(photo.id);
	}

	async function add() {
		saving = true;
		const response = await fetch('/api/integrations/immich/track-photos/', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({
				activity: activityId,
				asset_ids: picked.map((photo) => photo.id),
				max_off_track: ANYWHERE,
				clock_offset_minutes: Math.round(offset) || 0
			})
		}).catch(() => null);
		const data = await response?.json().catch(() => null);
		saving = false;
		if (!response?.ok) {
			error = apiErrorMessage(data, $t('track_photos.failed'));
			return;
		}
		addToast('success', $t('track_photos.added', { values: { count: data.added } }));
		onAdded();
	}

	function toggle(id: string, shift: boolean) {
		pick(
			chosen,
			open.map((photo) => photo.id),
			id,
			lastClicked,
			shift
		);
		lastClicked = id;
	}

	onMount(() => {
		try {
			const saved = Number(localStorage.getItem(REACH_KEY));
			if (REACHES.includes(saved)) reach = saved;
		} catch {
			// As above.
		}
		void load();
	});
</script>

<AppDialog
	title={$t('track_photos.title')}
	subtitle={$t('track_photos.subtitle')}
	icon={ImagePlus}
	size="lg"
	busy={saving}
	{onClose}
>
	<form
		class="mb-4 flex flex-wrap items-end gap-2"
		onsubmit={(event) => {
			event.preventDefault();
			void load();
		}}
	>
		<div>
			<label class="field-label" for="clock-offset">{$t('track_photos.clock')}</label>
			<input
				id="clock-offset"
				type="number"
				min="-1440"
				max="1440"
				class="input input-sm mt-1 w-28"
				bind:value={offset}
			/>
		</div>
		<button type="submit" class="btn btn-sm" disabled={loading}>{$t('track_photos.search')}</button>
		<div class="sm:ms-auto">
			<label class="field-label" for="photo-reach">{$t('track_photos.reach')}</label>
			<select
				id="photo-reach"
				class="select select-sm mt-1 w-44"
				value={reach}
				onchange={(event) => setReach(Number(event.currentTarget.value))}
			>
				{#each REACHES as meters (meters)}
					<option value={meters}>
						{meters === ANYWHERE
							? $t('track_photos.reach_any')
							: $t('track_photos.reach_within', {
									values: { distance: formatDistance(units, meters) }
								})}
					</option>
				{/each}
			</select>
		</div>
		<p class="basis-full text-xs text-base-content/70">{$t('track_photos.clock_hint')}</p>
	</form>

	{#if error}<p class="alert alert-error text-sm" role="alert">{error}</p>{/if}
	{#if loading}
		<div class="flex justify-center py-12"><span class="loading loading-spinner"></span></div>
	{:else if photos.length === 0 && !error}
		<p class="py-12 text-center text-base-content/70">{$t('track_photos.none')}</p>
	{:else if photos.length > 0}
		<div class="mb-3 flex flex-wrap items-center justify-between gap-2">
			<SelectPhotos
				photos={open}
				{chosen}
				label={$t('track_photos.picked', { values: { count: picked.length, total: open.length } })}
			/>
			{#if hidden > 0}
				<p class="text-sm text-base-content/70">
					{$t('track_photos.hidden', { values: { count: hidden } })}
					<button type="button" class="link link-primary" onclick={() => setReach(ANYWHERE)}>
						{$t('track_photos.show_hidden')}
					</button>
				</p>
			{/if}
		</div>
		<div class="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-5">
			{#each shown as photo (photo.id)}
				<button
					type="button"
					aria-pressed={photo.added || chosen.has(photo.id)}
					aria-label={photo.file_name}
					disabled={photo.added}
					class={[
						'relative overflow-hidden rounded-lg border-2 text-start transition',
						photo.added || chosen.has(photo.id)
							? 'border-primary'
							: 'border-base-300 opacity-60 hover:opacity-100'
					]}
					onclick={(event) => toggle(photo.id, event.shiftKey)}
				>
					<span class="relative block aspect-square bg-base-200">
						<img src={photo.image_url} alt="" loading="lazy" class="h-full w-full object-cover" />
						{#if photo.is_video}<VideoMark />{/if}
						{#if photo.added || chosen.has(photo.id)}
							<CheckIcon
								class="absolute end-1.5 top-1.5 h-6 w-6 rounded-full bg-base-100 text-primary"
							/>
						{/if}
					</span>
					<span class="block px-2 py-1.5 text-xs">
						<span class="block font-medium">{formatDistance(units, photo.distance)}</span>
						<span class="block text-base-content/70">
							{photo.added
								? $t('track_photos.already')
								: photo.position_from === 'track'
									? photo.off_track > 0
										? $t('track_photos.gps_off', {
												values: { distance: formatDistance(units, photo.off_track) }
											})
										: $t('track_photos.by_time')
									: $t('track_photos.by_gps')}
						</span>
					</span>
				</button>
			{/each}
		</div>
	{/if}

	{#snippet footer({ close })}
		<button type="button" class="btn btn-ghost" onclick={close}>{$t('adventures.cancel')}</button>
		<button
			type="button"
			class="btn btn-primary"
			disabled={saving || picked.length === 0}
			onclick={add}
		>
			{$t('track_photos.add', { values: { count: picked.length } })}
		</button>
	{/snippet}
</AppDialog>
