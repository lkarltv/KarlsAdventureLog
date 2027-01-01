<script lang="ts">
	import { untrack, type Snippet } from 'svelte';
	import FullMap from '#lib/components/map/FullMap.svelte';
	import MapFloatingControls from '#lib/components/map/MapFloatingControls.svelte';
	import MapTrackLayerControls from '#lib/components/map/MapTrackLayerControls.svelte';
	import MapImagePinLayer from '#lib/components/map/MapImagePinLayer.svelte';
	import type { EMPTY_IMAGE_PIN_GEOJSON } from '#lib/map/imagePins.js';

	interface Props {
		center: [number, number];
		zoom?: number;
		/** Zoom to the box that holds all of these points, instead of using center and zoom. */
		fitPoints?: [number, number][];
		basemapType?: string;
		/** Photo locations to show as pins. */
		imagePinGeoJson?: typeof EMPTY_IMAGE_PIN_GEOJSON;
		mapClass?: string;
		/** Draw a border and rounded corners. Off when the map sits edge to edge in a panel. */
		bordered?: boolean;
		/** Layer toggles for pages with recorded activities or trails. */
		showActivities?: boolean;
		showTrails?: boolean;
		hasActivities?: boolean;
		hasTrails?: boolean;
		/** Markers and layers, placed inside the map. */
		children?: Snippet;
		/** More buttons in the bar of controls; given their class. */
		extraControls?: Snippet<[string]>;
		/** Something over the map, also when it fills the screen. */
		overlay?: Snippet;
		/** Whether this map fills the screen. */
		fullscreen?: boolean;
		/** The overlay opens something below the bar of controls. */
		busyBelow?: boolean;
	}

	let {
		center,
		zoom = 13,
		fitPoints,
		basemapType = $bindable('default'),
		imagePinGeoJson,
		mapClass = 'w-full h-96',
		bordered = true,
		showActivities = $bindable(true),
		showTrails = $bindable(true),
		hasActivities = false,
		hasTrails = false,
		children,
		extraControls,
		overlay,
		fullscreen = $bindable(false),
		busyBelow = false
	}: Props = $props();

	let map: any = $state(undefined);
	let frame: HTMLDivElement | undefined = $state();
	let showImagePins = $state(true);

	// With points to fit, `center` is only where the map starts: a later one would undo the fit.
	const firstCenter = untrack(() => center);
	const mapCenter = $derived(fitPoints && fitPoints.length > 1 ? firstCenter : center);

	// Fit once the map exists, and again only when the points themselves change.
	let fitKey = $derived(fitPoints && fitPoints.length > 1 ? JSON.stringify(fitPoints) : null);
	// Moving the map runs the effect again, so it has to know what it did.
	const fitted: { map?: unknown; key?: string } = {};
	$effect(() => {
		if (!map || !fitKey || !fitPoints) return;
		if (fitted.map === map && fitted.key === fitKey) return;
		Object.assign(fitted, { map, key: fitKey });
		const points = fitPoints;
		const fit = () => {
			// It misses a change of its own size that comes before its first look at it.
			map.resize?.();
			const lngs = points.map((p) => p[0]);
			const lats = points.map((p) => p[1]);
			try {
				map.fitBounds(
					[
						[Math.min(...lngs), Math.min(...lats)],
						[Math.max(...lngs), Math.max(...lats)]
					],
					{ padding: { top: 80, bottom: 60, left: 60, right: 60 }, maxZoom: 15, duration: 0 }
				);
			} catch {
				// The map can reject camera moves while its style is switching.
			}
		};
		if (map.loaded?.() === false) {
			// Not only on load: a map that is still reading a track may have had that event already.
			requestAnimationFrame(fit);
			map.once('load', fit);
			return;
		}
		fit();
	});
	let hasImagePins = $derived((imagePinGeoJson?.features.length ?? 0) > 0);
</script>

<svelte:document
	onfullscreenchange={() => {
		const filling = document.fullscreenElement;
		fullscreen = Boolean(filling && frame?.contains(filling));
	}}
/>

<!-- The same map frame, controls, and photo pins on every detail page. -->
<div bind:this={frame} class={bordered ? 'overflow-hidden rounded-xl border border-base-300' : ''}>
	<FullMap bind:map bind:basemapType {mapClass} center={mapCenter} {zoom}>
		{#snippet overlayControls({ map, fullscreenTarget })}
			<div class="pointer-events-none absolute inset-0 z-20">
				<MapTrackLayerControls
					bind:showActivities
					bind:showTrails
					bind:showImagePins
					{hasActivities}
					{hasTrails}
					{hasImagePins}
				/>
				{@render overlay?.()}
				<MapFloatingControls
					{map}
					{fullscreenTarget}
					bind:basemapType
					extra={extraControls}
					{busyBelow}
				/>
			</div>
		{/snippet}

		{@render children?.()}

		{#if imagePinGeoJson}
			<MapImagePinLayer geoJson={imagePinGeoJson} visible={showImagePins} />
		{/if}
	</FullMap>
</div>
