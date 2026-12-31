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
	import { addToast } from '#lib/toasts.js';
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
	const open = $derived(photos.filter((photo) => !photo.added));
	let latest = 0;

	async function load() {
		const mine = ++latest;
		loading = true;
		error = '';
		const params = new URLSearchParams({
			activity: activityId,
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
		for (const photo of open) chosen.add(photo.id);
	}

	async function add() {
		saving = true;
		const response = await fetch('/api/integrations/immich/track-photos/', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({
				activity: activityId,
				asset_ids: [...chosen],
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

	function toggle(id: string) {
		if (!chosen.delete(id)) chosen.add(id);
	}

	onMount(() => void load());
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
		<p class="basis-full text-xs text-base-content/70">{$t('track_photos.clock_hint')}</p>
	</form>

	{#if error}<p class="alert alert-error text-sm" role="alert">{error}</p>{/if}
	{#if loading}
		<div class="flex justify-center py-12"><span class="loading loading-spinner"></span></div>
	{:else if photos.length === 0 && !error}
		<p class="py-12 text-center text-base-content/70">{$t('track_photos.none')}</p>
	{:else}
		<div class="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-5">
			{#each photos as photo (photo.id)}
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
					onclick={() => toggle(photo.id)}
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
									? $t('track_photos.by_time')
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
			disabled={saving || chosen.size === 0}
			onclick={add}
		>
			{$t('track_photos.add', { values: { count: chosen.size } })}
		</button>
	{/snippet}
</AppDialog>
