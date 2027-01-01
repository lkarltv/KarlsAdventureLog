<script lang="ts">
	import { isRightToLeft } from '#lib/i18n-locales.js';
	import { createEventDispatcher, onMount, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import type { ContentImage } from '#lib/types.js';
	import { defaultImageSource } from '#lib/images.js';
	import ImageSourceBadge from './ImageSourceBadge.svelte';
	import VideoMark from './VideoMark.svelte';
	import ChevronLeft from '~icons/mdi/chevron-left';
	import ChevronRight from '~icons/mdi/chevron-right';
	import Close from '~icons/mdi/close';
	import Star from '~icons/mdi/star';
	import StarOutline from '~icons/mdi/star-outline';

	interface Props {
		images?: ContentImage[];
		initialIndex?: number;
		name?: string;
		location?: string;
		/** Given to whoever may choose the cover: makes the shown photo the cover, and says whether it worked. */
		onMakeCover?: (image: ContentImage) => Promise<boolean>;
	}

	let { images = [], initialIndex = 0, name = '', location = '', onMakeCover }: Props = $props();

	const dispatch = createEventDispatcher();

	let dialog: HTMLDialogElement | null = $state(null);
	let thumbs: HTMLDivElement | null = $state(null);
	let picked = $state(untrack(() => initialIndex));
	let pickedId = $state(untrack(() => images[initialIndex]?.id));
	// The photo stays the shown one when a new cover moves to the front. One deleted while this is
	// open must not leave it pointing past the end.
	const index = $derived.by(() => {
		const at = images.findIndex((image) => image.id === pickedId);
		return at >= 0 ? at : Math.min(picked, Math.max(0, images.length - 1));
	});
	const image = $derived(images[index]);
	const several = $derived(images.length > 1);

	onMount(() => dialog?.showModal());

	$effect(() => {
		thumbs?.children[index]?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
	});

	const close = () => dialog?.close();
	function show(at: number) {
		picked = at;
		pickedId = images[at]?.id;
	}
	const step = (by: number) => show((index + by + images.length) % images.length);

	let saving = $state(false);
	/** The cover chosen here, until and after the page has loaded again. */
	let coverId = $state<string | null>(null);
	const isCover = $derived(coverId ? image?.id === coverId : Boolean(image?.is_primary));
	async function makeCover() {
		if (!image || saving) return;
		saving = true;
		if (await onMakeCover?.(image)) coverId = image.id;
		saving = false;
	}

	function handleKeydown(event: KeyboardEvent) {
		// In a video, the arrows wind it.
		if (!several || event.target instanceof HTMLVideoElement) return;
		if (event.key === 'ArrowLeft') step(isRightToLeft() ? 1 : -1);
		else if (event.key === 'ArrowRight') step(isRightToLeft() ? -1 : 1);
	}

	// A sideways swipe turns the page; anything steeper or shorter is not one.
	let touchStart: { x: number; y: number } | null = null;
	function endSwipe(event: TouchEvent) {
		if (!touchStart || !several) return;
		const x = event.changedTouches[0].clientX - touchStart.x;
		const y = event.changedTouches[0].clientY - touchStart.y;
		touchStart = null;
		if (Math.abs(x) > 50 && Math.abs(x) > Math.abs(y) * 2) step(x < 0 ? 1 : -1);
	}
</script>

{#snippet arrow(by: number, label: string, side: string)}
	{@const Icon = by < 0 ? ChevronLeft : ChevronRight}
	<button
		type="button"
		class="btn btn-circle absolute top-1/2 z-10 -translate-y-1/2 border-none bg-base-100/85 text-base-content shadow-md hover:bg-base-100 {side}"
		aria-label={label}
		onclick={() => step(by)}
	>
		<Icon class="h-6 w-6" />
	</button>
{/snippet}

<dialog
	bind:this={dialog}
	class="modal"
	aria-label={name || $t('adventures.images')}
	onclose={() => dispatch('close')}
	onkeydown={handleKeydown}
>
	<div
		class="modal-box flex h-dvh max-h-none w-full max-w-none flex-col overflow-hidden rounded-none p-0 sm:h-[90dvh] sm:w-11/12 sm:max-w-6xl sm:rounded-box"
	>
		<header class="flex shrink-0 items-center gap-3 px-4 py-3">
			<div class="min-w-0 flex-1">
				{#if name}<h2 class="truncate text-lg font-bold">{name}</h2>{/if}
				{#if location || several}
					<p class="truncate text-sm text-base-content/70">
						{#if several}{$t('images.position', {
								values: { n: index + 1, total: images.length }
							})}{/if}{#if several && location}{' · '}{/if}{location}
					</p>
				{/if}
			</div>
			{#if onMakeCover && image}
				<button
					type="button"
					class="btn btn-sm btn-ghost"
					aria-pressed={isCover}
					disabled={saving || isCover}
					onclick={makeCover}
				>
					{#if isCover}
						<Star class="h-4 w-4 text-warning" />{$t('images.cover')}
					{:else}
						<StarOutline class="h-4 w-4" />{$t('images.use_as_cover')}
					{/if}
				</button>
			{/if}
			<button
				type="button"
				class="btn btn-square btn-ghost"
				aria-label={$t('about.close')}
				title={$t('about.close')}
				onclick={close}
			>
				<Close class="h-5 w-5" />
			</button>
		</header>

		<div
			class="relative flex min-h-0 flex-1 items-center justify-center bg-base-200"
			role="presentation"
			ontouchstart={(event) =>
				(touchStart =
					event.touches.length === 1
						? { x: event.touches[0].clientX, y: event.touches[0].clientY }
						: null)}
			ontouchend={endSwipe}
		>
			{#if image}
				{#if image.video}
					<!-- svelte-ignore a11y_media_has_caption -->
					{#key image.id}
						<video
							src={image.video}
							poster={image.image}
							controls
							playsinline
							preload="metadata"
							aria-label={name || $t('images.video')}
							class="max-h-full max-w-full"
						></video>
					{/key}
				{:else}
					<img src={image.image} alt={name} class="max-h-full max-w-full object-contain" />
				{/if}
				<ImageSourceBadge source={defaultImageSource(image.source)} />
			{/if}
			{#if several}
				{@render arrow(-1, $t('images.previous'), 'start-3')}
				{@render arrow(1, $t('images.next'), 'end-3')}
			{/if}
		</div>

		{#if several}
			<div bind:this={thumbs} class="flex shrink-0 gap-2 overflow-x-auto p-3">
				{#each images as thumb, at (thumb.id)}
					<button
						type="button"
						class={[
							'relative h-14 w-14 shrink-0 overflow-hidden rounded-lg border-2 transition',
							at === index ? 'border-primary' : 'border-transparent opacity-60 hover:opacity-100'
						]}
						aria-label={$t('images.position', { values: { n: at + 1, total: images.length } })}
						aria-current={at === index ? 'true' : undefined}
						onclick={() => show(at)}
					>
						<img src={thumb.image} alt="" class="h-full w-full object-cover" />
						{#if thumb.video}<VideoMark small />{/if}
					</button>
				{/each}
			</div>
		{/if}
	</div>
	<form method="dialog" class="modal-backdrop">
		<button tabindex="-1">{$t('about.close')}</button>
	</form>
</dialog>
