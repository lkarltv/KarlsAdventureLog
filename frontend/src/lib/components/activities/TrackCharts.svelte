<!--
	Elevation, heart rate and speed along a track: one small chart each, under one another, with one
	cursor through all of them. The page moves a marker on the map with the same cursor.
-->
<script lang="ts" module>
	export type TrackSeries = {
		latitude: number[];
		longitude: number[];
		distance: number[];
		seconds: (number | null)[];
		elevation: (number | null)[];
		heart_rate: (number | null)[];
		cadence: (number | null)[];
		speed: (number | null)[];
		/** What the heart rate zones are measured against. */
		max_heart_rate?: number | null;
	};

	export type ChartKey = 'elevation' | 'heart_rate' | 'speed';
</script>

<script lang="ts">
	import { t } from 'svelte-i18n';
	import SegmentedControl from '#lib/components/shared/SegmentedControl.svelte';
	import { formatDuration, metersPerSecondToSpeed, metersToElevation } from './activityForm.js';
	import {
		elevationShades,
		heartRateShades,
		niceTicks,
		secondsInZones,
		speedShades,
		speedTop,
		thinned,
		ZONE_COLORS,
		zoneFloors,
		type Shades
	} from './trackChart.js';

	interface Props {
		series: TrackSeries;
		measurementSystem?: 'metric' | 'imperial';
		/** The point under the cursor, shared with the map. */
		cursor?: number | null;
		/** Where there are photos, by position in the series. */
		photoMarks?: number[];
		/** The ones of them to point out. */
		litMarks?: number[];
		/** Where another recording begins, by position in the series. */
		breaks?: number[];
		/** Only these charts, lower and without the choice of axis. */
		only?: ChartKey[];
		/** A click on the charts: where, and whether it was a finger. */
		onPick?: (index: number, touch: boolean) => void;
	}

	let {
		series,
		measurementSystem = 'metric',
		cursor = $bindable(null),
		photoMarks = [],
		litMarks = [],
		breaks = [],
		only,
		onPick
	}: Props = $props();

	const PAD = { top: 18, right: 12, bottom: 8, left: 44 };
	const imperial = $derived(measurementSystem === 'imperial');
	const perUnit = $derived(imperial ? 1609.34 : 1000);
	const distanceUnit = $derived(imperial ? 'mi' : 'km');
	const timed = $derived(series.seconds.length > 0 && series.seconds[0] != null);

	let axis = $state<'distance' | 'time'>('distance');
	let width = $state(0);

	const xs = $derived(axis === 'time' && timed ? (series.seconds as number[]) : series.distance);
	const span = $derived((xs.at(-1) ?? 0) || 1);
	const x = (value: number) => PAD.left + (value / span) * (width - PAD.left - PAD.right);

	type Panel = {
		key: ChartKey;
		label: string;
		unit: string;
		height: number;
		values: (number | null)[];
		digits: number;
	};

	const has = (values: (number | null)[]) => values.filter((value) => value != null).length > 1;

	const panels = $derived(
		[
			{
				key: 'elevation',
				label: $t('activities.chart_elevation'),
				unit: imperial ? 'ft' : 'm',
				height: only ? 130 : 170,
				values: series.elevation.map((value) => metersToElevation(value, measurementSystem)),
				digits: 0
			},
			{
				key: 'heart_rate',
				label: $t('activities.chart_heart_rate'),
				unit: 'bpm',
				height: only ? 90 : 116,
				values: series.heart_rate,
				digits: 0
			},
			{
				key: 'speed',
				label: $t('activities.chart_speed'),
				unit: imperial ? 'mph' : 'km/h',
				height: only ? 90 : 116,
				values: series.speed.map((value) => metersPerSecondToSpeed(value, measurementSystem)),
				digits: 1
			}
		].filter(
			(panel): panel is Panel =>
				has(panel.values) && (!only || only.includes(panel.key as ChartKey))
		)
	);

	const maxHeartRate = $derived(
		series.max_heart_rate ?? Math.max(...series.heart_rate.map((value) => value ?? 0))
	);
	const zoneTimes = $derived(secondsInZones(series.heart_rate, series.seconds, maxHeartRate));
	const id = $props.id();

	function shadesOf(key: ChartKey, low: number, high: number): Shades {
		if (key === 'heart_rate') return heartRateShades(maxHeartRate);
		if (key === 'speed') return speedShades(high);
		return elevationShades(low, high, imperial ? 1000 : 300);
	}

	function draw(panel: Panel) {
		const known = panel.values.filter((value): value is number => value != null);
		const low = panel.key === 'speed' ? 0 : Math.min(...known);
		const highest = Math.max(...known);
		const high = panel.key === 'speed' ? speedTop(known) : highest;
		// A flat stretch still needs a band to sit in.
		const range = Math.max(high - low, panel.key === 'elevation' ? 10 : 1);
		const floor = low - range * 0.06;
		const top = high + range * 0.06;
		const pixels = (panel.height - PAD.top - PAD.bottom) / (top - floor);
		const unbound = (value: number) => PAD.top + (top - value) * pixels;
		const y = (value: number) => unbound(Math.min(value, top));
		const points = thinned(panel.values, (index) => x(xs[index]));
		const line = points
			.map((at, n) => `${n ? 'L' : 'M'}${x(xs[at]).toFixed(1)},${y(panel.values[at]!).toFixed(1)}`)
			.join('');
		const base = panel.height - PAD.bottom;
		const first = points[0];
		const last = points[points.length - 1];
		const peak = panel.values.indexOf(highest);
		// The zones are what a heart rate is read against; anything else gets round numbers.
		const ticks =
			panel.key === 'heart_rate'
				? zoneFloors(maxHeartRate).filter((value) => value > floor && value < top)
				: niceTicks(floor, top, panel.key === 'elevation' ? 4 : 3);
		const shades = shadesOf(panel.key, low, high);
		return {
			y,
			ticks,
			line,
			area: `${line}L${x(xs[last]).toFixed(1)},${base}L${x(xs[first]).toFixed(1)},${base}Z`,
			shades: { ...shades, y1: unbound(shades.from), y2: unbound(shades.to) },
			peak: {
				x: x(xs[peak]),
				y: y(highest),
				label: highest.toFixed(panel.digits),
				anchor: (x(xs[peak]) < PAD.left + 20
					? 'start'
					: x(xs[peak]) > width - PAD.right - 20
						? 'end'
						: 'middle') as 'start' | 'end' | 'middle'
			}
		};
	}

	function nearest(target: number) {
		let low = 0;
		let high = xs.length - 1;
		while (low < high) {
			const middle = (low + high) >> 1;
			if (xs[middle] < target) low = middle + 1;
			else high = middle;
		}
		return low > 0 && target - xs[low - 1] < xs[low] - target ? low - 1 : low;
	}

	let touch = false;
	function move(event: PointerEvent) {
		touch = event.pointerType === 'touch';
		const box = (event.currentTarget as SVGElement).getBoundingClientRect();
		const part = (event.clientX - box.left - PAD.left) / (width - PAD.left - PAD.right);
		cursor = nearest(Math.min(1, Math.max(0, part)) * span);
	}

	function key(event: KeyboardEvent) {
		if (event.key === 'Enter' && onPick && cursor != null) {
			event.preventDefault();
			onPick(cursor, false);
			return;
		}
		const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[event.key];
		if (!step) return;
		event.preventDefault();
		const jump = Math.max(1, Math.round(xs.length / 100));
		cursor = Math.min(xs.length - 1, Math.max(0, (cursor ?? 0) + step * jump));
	}

	const show = (value: number | null, digits: number) =>
		value == null ? '–' : value.toFixed(digits);
	const place = $derived(
		cursor == null
			? ''
			: [
					`${(series.distance[cursor] / perUnit).toFixed(2)} ${distanceUnit}`,
					timed ? formatDuration(series.seconds[cursor]) : ''
				]
					.filter(Boolean)
					.join(' · ')
	);
</script>

{#if panels.length > 0}
	<div>
		<div class="mb-2 flex min-h-8 flex-wrap items-center justify-between gap-2">
			<span class="text-sm tabular-nums text-base-content/70" aria-live="off">
				{place || $t(onPick ? 'activities.chart_hint_photos' : 'activities.chart_hint')}
			</span>
			{#if timed && !only}
				<SegmentedControl
					label={$t('activities.chart_axis')}
					value={axis}
					onChange={(value) => (axis = value)}
					options={[
						{ value: 'distance', label: $t('adventures.distance') },
						{ value: 'time', label: $t('activities.total_time') }
					]}
				/>
			{/if}
		</div>
		<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
		<div
			bind:clientWidth={width}
			class="rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-primary"
			role="slider"
			tabindex="0"
			aria-label={$t('activities.chart_position')}
			aria-valuemin={0}
			aria-valuemax={xs.length - 1}
			aria-valuenow={cursor ?? 0}
			aria-valuetext={cursor == null
				? $t('activities.chart_hint')
				: `${place}, ${panels
						.map(
							(panel) => `${panel.label} ${show(panel.values[cursor!], panel.digits)} ${panel.unit}`
						)
						.join(', ')}`}
			onkeydown={key}
		>
			{#if width > 0}
				{#each panels as panel (panel.key)}
					{@const drawn = draw(panel)}
					<div class="mt-2 flex items-baseline justify-between text-xs first:mt-0">
						<span class="font-semibold text-base-content/80">{panel.label}</span>
						<span class="tabular-nums text-base-content/80">
							{#if cursor != null}
								<strong>{show(panel.values[cursor], panel.digits)}</strong> {panel.unit}
							{:else}
								{$t('activities.chart_highest')}
								<strong>{drawn.peak.label}</strong>
								{panel.unit}
							{/if}
						</span>
					</div>
					<svg
						{width}
						height={panel.height}
						class={['block touch-pan-y', onPick && 'cursor-pointer']}
						aria-hidden="true"
						onpointermove={move}
						onpointerdown={move}
						onclick={() => cursor != null && onPick?.(cursor, touch)}
						onpointerleave={(event) => event.pointerType === 'mouse' && (cursor = null)}
					>
						<linearGradient
							id="{id}-{panel.key}"
							gradientUnits="userSpaceOnUse"
							x1="0"
							x2="0"
							y1={drawn.shades.y1}
							y2={drawn.shades.y2}
						>
							{#each drawn.shades.stops as stop, index (index)}
								<stop offset={stop.offset} stop-color={stop.color} />
							{/each}
						</linearGradient>
						{#each drawn.ticks as tick (tick)}
							<line
								x1={PAD.left}
								x2={width - PAD.right}
								y1={drawn.y(tick)}
								y2={drawn.y(tick)}
								class="stroke-base-content/10"
							/>
							<text
								x={PAD.left - 6}
								y={drawn.y(tick) + 3}
								text-anchor="end"
								class="fill-base-content/70 text-[10px]"
								>{panel.key === 'heart_rate' ? Math.round(tick) : Number(tick.toFixed(1))}</text
							>
						{/each}
						{#each breaks as at (at)}
							<line
								x1={x(xs[at])}
								x2={x(xs[at])}
								y1={PAD.top}
								y2={panel.height - PAD.bottom}
								stroke-dasharray="3 3"
								class="stroke-base-content/40"
							/>
						{/each}
						<path d={drawn.area} fill="url(#{id}-{panel.key})" fill-opacity="0.3" />
						<path
							d={drawn.line}
							fill="none"
							stroke="url(#{id}-{panel.key})"
							stroke-width="2"
							stroke-linejoin="round"
						/>
						<text
							x={drawn.peak.x}
							y={drawn.peak.y - 7}
							text-anchor={drawn.peak.anchor}
							class="pointer-events-none fill-base-content stroke-base-100 text-[11px] font-semibold [paint-order:stroke]"
							stroke-width="3">▲ {drawn.peak.label}</text
						>
						{#if panel.key === 'elevation'}
							{#each photoMarks as mark, index (index)}
								{@const value = panel.values[mark]}
								{@const lit = litMarks.includes(mark)}
								{#if value != null}
									<circle
										cx={x(xs[mark])}
										cy={drawn.y(value)}
										r={lit ? 6 : 4}
										class={['stroke-base-content/80', lit ? 'fill-primary' : 'fill-base-100']}
										stroke-width="2"
									/>
								{/if}
							{/each}
						{/if}
						{#if cursor != null}
							{@const value = panel.values[cursor]}
							<line
								x1={x(xs[cursor])}
								x2={x(xs[cursor])}
								y1={PAD.top}
								y2={panel.height - PAD.bottom}
								class="stroke-base-content/40"
							/>
							{#if value != null}
								<circle
									cx={x(xs[cursor])}
									cy={drawn.y(value)}
									r="4.5"
									class="fill-base-content stroke-base-100"
									stroke-width="2"
								/>
							{/if}
						{/if}
					</svg>
					{#if panel.key === 'heart_rate'}
						<ul
							class="flex flex-wrap gap-x-3 gap-y-0.5 pb-1 text-[11px] text-base-content/80"
							style="padding-inline-start: {PAD.left}px"
							aria-label={$t('activities.zones')}
						>
							{#each ZONE_COLORS as color, zone (zone)}
								<li class="flex items-center gap-1 tabular-nums">
									<span class="h-2 w-2 rounded-full" style:background-color={color}></span>
									{$t('activities.zone', { values: { n: zone + 1 } })}
									{#if zoneTimes}<span class="text-base-content/60"
											>{formatDuration(zoneTimes[zone])}</span
										>{/if}
								</li>
							{/each}
							<li class="text-base-content/60">
								{$t('activities.zones_of', { values: { bpm: maxHeartRate } })}
							</li>
						</ul>
					{/if}
				{/each}
				<div
					class="flex justify-between text-[10px] text-base-content/70"
					style="padding-inline: {PAD.left}px {PAD.right}px"
				>
					<span>0</span>
					<span>
						{axis === 'time' && timed
							? formatDuration(span)
							: `${(span / perUnit).toFixed(1)} ${distanceUnit}`}
					</span>
				</div>
			{/if}
		</div>
	</div>
{/if}
