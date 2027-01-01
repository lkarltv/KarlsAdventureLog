/** Pure helpers behind the track charts: colors, scales, and which photo belongs to which spot. */

type Values = (number | null)[];

/** Heart rate zones as a Garmin watch has them: tenths of the maximum from 50 percent on. */
export const ZONE_COLORS = ['#9ca3af', '#3b82f6', '#22c55e', '#f97316', '#ef4444'];

export const zoneFloors = (max: number) => [0.5, 0.6, 0.7, 0.8, 0.9].map((part) => part * max);

/** 0 to 4. What is below the first zone counts as the first. */
export const zoneOf = (bpm: number, max: number) =>
	Math.max(
		0,
		zoneFloors(max).findLastIndex((floor) => bpm >= floor)
	);

/** Seconds in each of the five zones; null without times. */
export function secondsInZones(heartRate: Values, seconds: Values, max: number): number[] | null {
	if (seconds[0] == null) return null;
	const spent = [0, 0, 0, 0, 0];
	for (let i = 1; i < heartRate.length; i++) {
		const bpm = heartRate[i];
		if (bpm != null) spent[zoneOf(bpm, max)] += seconds[i]! - seconds[i - 1]!;
	}
	return spent;
}

/** Colors between two values of a chart; `offset` runs from 0 at `from` to 1 at `to`. */
export type Shades = { from: number; to: number; stops: { offset: number; color: string }[] };

const evenly = (colors: string[]) =>
	colors.map((color, index) => ({ offset: index / (colors.length - 1), color }));

export const heartRateShades = (max: number): Shades => ({
	from: max / 2,
	to: max,
	stops: ZONE_COLORS.flatMap((color, zone) => [
		{ offset: zone / 5, color },
		{ offset: (zone + 1) / 5, color }
	])
});

/** Green at the lowest point to red at the highest. `least` keeps a flat walk from looking alpine. */
export const elevationShades = (low: number, high: number, least: number): Shades => ({
	from: low,
	to: Math.max(high, low + least),
	stops: evenly(['#22c55e', '#eab308', '#f97316', '#dc2626'])
});

export const speedShades = (top: number): Shades => ({
	from: 0,
	to: top,
	stops: evenly(['#3b82f6', '#8b5cf6', '#ec4899'])
});

/**
 * The top of a speed chart: the highest, unless that is a jump of the GPS far above the rest, which
 * would press everything else flat.
 */
export function speedTop(values: number[]): number {
	const sorted = [...values].sort((a, b) => a - b);
	const usual = sorted[Math.floor((sorted.length - 1) * 0.98)];
	const highest = sorted[sorted.length - 1];
	return usual > 0 && highest > usual * 2 ? usual * 1.5 : highest;
}

/** Round values inside a range, about `count` of them. */
export function niceTicks(low: number, high: number, count: number): number[] {
	const rough = (high - low) / count;
	const power = 10 ** Math.floor(Math.log10(rough));
	const step = power * ([1, 2, 5].find((factor) => factor * power >= rough) ?? 10);
	const ticks = [];
	for (let n = Math.ceil(low / step); n * step <= high; n++) ticks.push(n * step);
	return ticks;
}

/**
 * The points worth drawing when several share one column of pixels: its lowest and its highest, so
 * that no peak is lost. `column` is where a point falls.
 */
export function thinned(values: Values, column: (index: number) => number): number[] {
	const kept: number[] = [];
	let at: number | null = null;
	let low = -1;
	let high = -1;
	const flush = () => {
		if (low < 0) return;
		kept.push(Math.min(low, high));
		if (low !== high) kept.push(Math.max(low, high));
	};
	values.forEach((value, index) => {
		if (value == null) return;
		const here = Math.round(column(index));
		if (here !== at) {
			flush();
			at = here;
			low = high = index;
		} else {
			if (value < values[low]!) low = index;
			if (value > values[high]!) high = index;
		}
	});
	flush();
	return kept;
}

/** The point of a line closest to a position, by its index. With `spans`, only looks there. */
export function closestPoint(
	line: [number, number][],
	lon: number,
	lat: number,
	spans: [number, number][] = [[0, line.length]]
): number {
	const shrink = Math.cos((lat * Math.PI) / 180);
	let best = 0;
	let closest = Infinity;
	for (const [from, to] of spans) {
		for (let i = from; i < to; i++) {
			const gap = (line[i][1] - lat) ** 2 + ((line[i][0] - lon) * shrink) ** 2;
			if (gap < closest) [best, closest] = [i, gap];
		}
	}
	return best;
}

/** The spot, of those at most `reach` meters away along the track, that is closest to `here`. */
export function closestSpot<T extends { at: number }>(
	spots: T[],
	distance: number[],
	here: number,
	reach = Infinity
): T | null {
	let best: T | null = null;
	let closest = Infinity;
	for (const spot of spots) {
		const gap = Math.abs(distance[spot.at] - distance[here]);
		if (gap <= reach && gap < closest) [best, closest] = [spot, gap];
	}
	return best;
}

/** The floating photo window of the presentation: closed while `shown` is null. */
export type PhotoWindow = { shown: string | null; pinned: boolean; picked: string | null };

export const CLOSED: PhotoWindow = { shown: null, pinned: false, picked: null };

/** An open window follows the cursor until it is pinned. */
export const followed = (window: PhotoWindow, photo: string | null): PhotoWindow =>
	window.shown && !window.pinned && photo ? { ...window, shown: photo } : window;

/**
 * A click on a photo or its spot: opens the window, pins the photo it shows already, and lets go of
 * a pinned one for another. A finger does not hover, so its first tap only shows the photo.
 */
export function picked(window: PhotoWindow, photo: string, touch = false): PhotoWindow {
	if (window.pinned && window.shown === photo) return window;
	const again = window.shown === photo && (!touch || window.picked === photo);
	return { shown: photo, pinned: again && !window.pinned, picked: photo };
}
