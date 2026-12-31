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
	};
</script>

<script lang="ts">
	import { t } from 'svelte-i18n';
	import SegmentedControl from '#lib/components/shared/SegmentedControl.svelte';
	import { formatDuration, metersPerSecondToSpeed, metersToElevation } from './activityForm.js';

	interface Props {
		series: TrackSeries;
		measurementSystem?: 'metric' | 'imperial';
		/** The point under the cursor, shared with the map. */
		cursor?: number | null;
		/** Where along the track there are photos, in meters. */
		photoMarks?: number[];
		/** Where another recording begins, by position in the series. */
		breaks?: number[];
	}

	let {
		series,
		measurementSystem = 'metric',
		cursor = $bindable(null),
		photoMarks = [],
		breaks = []
	}: Props = $props();

	const PAD = { top: 8, right: 12, bottom: 8, left: 44 };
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
		key: string;
		label: string;
		unit: string;
		height: number;
		values: (number | null)[];
		digits: number;
		filled: boolean;
	};

	const has = (values: (number | null)[]) => values.filter((value) => value != null).length > 1;

	const panels = $derived(
		[
			{
				key: 'elevation',
				label: $t('activities.chart_elevation'),
				unit: imperial ? 'ft' : 'm',
				height: 150,
				values: series.elevation.map((value) => metersToElevation(value, measurementSystem)),
				digits: 0,
				filled: true
			},
			{
				key: 'heart_rate',
				label: $t('activities.chart_heart_rate'),
				unit: 'bpm',
				height: 96,
				values: series.heart_rate,
				digits: 0,
				filled: false
			},
			{
				key: 'speed',
				label: $t('activities.chart_speed'),
				unit: imperial ? 'mph' : 'km/h',
				height: 96,
				values: series.speed.map((value) => metersPerSecondToSpeed(value, measurementSystem)),
				digits: 1,
				filled: false
			}
		].filter((panel): panel is Panel => has(panel.values))
	);

	function draw(panel: Panel) {
		const known = panel.values.filter((value): value is number => value != null);
		const low = Math.min(...known);
		const high = Math.max(...known);
		// A flat stretch still needs a band to sit in.
		const range = Math.max(high - low, panel.key === 'elevation' ? 10 : 1);
		const floor = low - range * 0.06;
		const top = high + range * 0.06;
		const y = (value: number) =>
			PAD.top + (1 - (value - floor) / (top - floor)) * (panel.height - PAD.top - PAD.bottom);
		// About one point per pixel is all a screen can show.
		const every = Math.max(1, Math.floor(panel.values.length / Math.max(width, 1)));
		let line = '';
		let first: number | null = null;
		let last = 0;
		panel.values.forEach((value, index) => {
			if (value == null || (index % every && index !== panel.values.length - 1)) return;
			line += `${line ? 'L' : 'M'}${x(xs[index]).toFixed(1)},${y(value).toFixed(1)}`;
			first ??= index;
			last = index;
		});
		const base = panel.height - PAD.bottom;
		return {
			y,
			ticks: [low, high],
			line,
			area:
				panel.filled && first != null
					? `${line}L${x(xs[last]).toFixed(1)},${base}L${x(xs[first]).toFixed(1)},${base}Z`
					: ''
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

	function move(event: PointerEvent) {
		const box = (event.currentTarget as SVGElement).getBoundingClientRect();
		const part = (event.clientX - box.left - PAD.left) / (width - PAD.left - PAD.right);
		cursor = nearest(Math.min(1, Math.max(0, part)) * span);
	}

	function key(event: KeyboardEvent) {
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
				{place || $t('activities.chart_hint')}
			</span>
			{#if timed}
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
							{:else}{panel.unit}{/if}
						</span>
					</div>
					<svg
						{width}
						height={panel.height}
						class="block touch-pan-y text-primary"
						aria-hidden="true"
						onpointermove={move}
						onpointerdown={move}
						onpointerleave={(event) => event.pointerType === 'mouse' && (cursor = null)}
					>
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
								class="fill-base-content/70 text-[10px]">{tick.toFixed(panel.digits)}</text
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
						{#if drawn.area}<path d={drawn.area} fill="currentColor" fill-opacity="0.15" />{/if}
						<path
							d={drawn.line}
							fill="none"
							stroke="currentColor"
							stroke-width="2"
							stroke-linejoin="round"
						/>
						{#if panel.key === 'elevation'}
							{#each photoMarks as mark, index (index)}
								{@const at = nearest(
									axis === 'time' ? (xs[series.distance.findIndex((d) => d >= mark)] ?? 0) : mark
								)}
								{@const value = panel.values[at]}
								{#if value != null}
									<circle
										cx={x(xs[at])}
										cy={drawn.y(value)}
										r="4"
										class="fill-base-100"
										stroke="currentColor"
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
									fill="currentColor"
									class="stroke-base-100"
									stroke-width="2"
								/>
							{/if}
						{/if}
					</svg>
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
