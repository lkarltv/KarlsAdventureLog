<!-- Chooses many photos at once: all, none, or only one kind. -->
<script lang="ts">
	import { t } from 'svelte-i18n';

	interface Props {
		/** The ones on screen that can be chosen. */
		photos: { id: string; is_video: boolean }[];
		chosen: Set<string>;
		label: string;
	}

	let { photos, chosen, label }: Props = $props();

	const videos = $derived(photos.filter((photo) => photo.is_video).length);
	const kinds = $derived([
		{ key: 'all', wanted: () => true },
		{ key: 'none', wanted: () => false },
		// With one kind only, these would say the same as "all".
		...(videos > 0 && videos < photos.length
			? [
					{ key: 'photos', wanted: (photo: { is_video: boolean }) => !photo.is_video },
					{ key: 'videos', wanted: (photo: { is_video: boolean }) => photo.is_video }
				]
			: [])
	]);

	function choose(wanted: (photo: { is_video: boolean }) => boolean) {
		for (const photo of photos) {
			if (wanted(photo)) chosen.add(photo.id);
			else chosen.delete(photo.id);
		}
	}
</script>

<div class="flex flex-wrap items-center gap-2">
	<span class="text-sm" role="status">{label}</span>
	<div class="join" role="group" aria-label={$t('select_photos.title')}>
		{#each kinds as kind (kind.key)}
			<button type="button" class="btn join-item btn-sm" onclick={() => choose(kind.wanted)}>
				{$t(`select_photos.${kind.key}`)}
			</button>
		{/each}
	</div>
</div>
