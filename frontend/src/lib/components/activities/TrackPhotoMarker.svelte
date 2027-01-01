<!--
	A photo on a track: a small round one that grows under the cursor. Only the small one takes the
	pointer, so that the grown one never covers its neighbors.
-->
<script lang="ts">
	import { Marker } from 'svelte-maplibre';
	import type { ContentImage } from '#lib/types.js';
	import VideoMark from '#lib/components/VideoMark.svelte';

	interface Props {
		image: ContentImage;
		label: string;
		/** The longest side of the grown photo, in pixels. */
		size: number;
		grown: boolean;
		/** Shown in the floating window. */
		marked?: boolean;
		onEnter: () => void;
		onLeave: () => void;
		onPick: (touch: boolean) => void;
	}

	let { image, label, size, grown, marked = false, onEnter, onLeave, onPick }: Props = $props();

	const SMALL = 32;
	/** From this size on it is the whole photo, not a round piece of it. */
	const WHOLE = 128;

	let button: HTMLButtonElement | undefined = $state();
	let aspect = $state(1);
	let touch = false;

	const shape = $derived.by(() => {
		if (!grown) return { width: SMALL, height: SMALL, radius: SMALL };
		if (size < WHOLE) return { width: size, height: size, radius: size };
		return {
			width: aspect >= 1 ? size : size * aspect,
			height: aspect >= 1 ? size / aspect : size,
			radius: 12
		};
	});

	/** How far the grown photo moves from its spot to stay on the map. */
	const shift = $derived.by(() => {
		const map = grown && button?.closest('.maplibregl-map')?.getBoundingClientRect();
		if (!map || !button) return { x: 0, y: 0 };
		const spot = button.getBoundingClientRect();
		const inside = (middle: number, length: number, from: number, to: number) => {
			const half = length / 2 + 4;
			return to - from < 2 * half ? 0 : Math.min(to - half, Math.max(from + half, middle)) - middle;
		};
		return {
			x: inside(spot.left + spot.width / 2, shape.width, map.left, map.right),
			y: inside(spot.top + spot.height / 2, shape.height, map.top, map.bottom)
		};
	});
</script>

<!-- Every marker of a map lies on one level but the one with this class. -->
<Marker
	lngLat={[Number(image.longitude), Number(image.latitude)]}
	class={grown ? 'map-pin-active' : ''}
>
	<button
		bind:this={button}
		type="button"
		class="relative block h-8 w-8 rounded-full"
		aria-label={label}
		onpointerenter={onEnter}
		onpointerleave={onLeave}
		onfocus={onEnter}
		onblur={onLeave}
		onpointerdown={(event) => (touch = event.pointerType === 'touch')}
		onclick={() => {
			onPick(touch);
			touch = false;
		}}
	>
		<span
			class={[
				'pointer-events-none absolute left-1/2 top-1/2 block overflow-hidden border-2 border-base-100 bg-base-200 shadow-md transition-all duration-150 motion-reduce:transition-none',
				(grown || marked) && 'ring-2 ring-primary'
			]}
			style:width="{shape.width}px"
			style:height="{shape.height}px"
			style:border-radius="{shape.radius}px"
			style:transform="translate(calc(-50% + {shift.x}px), calc(-50% + {shift.y}px))"
		>
			<img
				src={image.image}
				alt=""
				class="h-full w-full max-w-none object-cover"
				loading="lazy"
				onload={(event) => {
					const { naturalWidth, naturalHeight } = event.currentTarget as HTMLImageElement;
					if (naturalHeight) aspect = naturalWidth / naturalHeight;
				}}
			/>
			{#if grown && image.video}<VideoMark small={size < WHOLE} />{/if}
		</span>
	</button>
</Marker>
