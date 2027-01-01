import type { Schemas } from './api/index.js';
import type { TrackSeries } from './components/activities/TrackCharts.svelte';
import type { ContentImage, LoggedActivity } from './types.js';

export type Epic = Omit<Schemas['Epic'], 'activities' | 'cover'> & {
	activities: LoggedActivity[];
	cover: ContentImage | null;
};
export type EpicDay = Epic['days'][number];
export type EpicPhoto = ContentImage & { activities: string[] };
export type EpicPart = { activity: string; name: string; start: number };
export type EpicSeries = TrackSeries & { parts: EpicPart[] };

/** One color per day, each far from the one before. The number beside it says which day it is. */
const DAY_COLORS = ['#e4572e', '#2e6fe4', '#16a34a', '#a855f7', '#d97706', '#0891b2', '#db2777'];
export const dayColor = (index: number) => DAY_COLORS[index % DAY_COLORS.length];

/** The different sports of some activities, in the order they come. */
export const sportsOf = (activities: { sport_type?: string | null }[]) => [
	...new Set(activities.map((activity) => activity.sport_type ?? 'General'))
];

const COLUMNS = [
	'latitude',
	'longitude',
	'distance',
	'seconds',
	'elevation',
	'heart_rate',
	'cadence',
	'speed'
] as const;

/** Only the tracks of some activities, with distance and time starting at zero and running on. */
export function seriesOf(series: EpicSeries, activities: Set<string>): EpicSeries {
	const result = {
		...Object.fromEntries(COLUMNS.map((column) => [column, [] as (number | null)[]])),
		parts: [] as EpicPart[],
		max_heart_rate: series.max_heart_rate
	} as unknown as EpicSeries;
	let distance = 0;
	let seconds = 0;
	series.parts.forEach((part, index) => {
		if (!activities.has(part.activity)) return;
		const end = series.parts[index + 1]?.start ?? series.distance.length;
		result.parts.push({ ...part, start: result.distance.length });
		const distanceFrom = distance - series.distance[part.start];
		const secondsFrom = seconds - (series.seconds[part.start] ?? 0);
		for (const column of COLUMNS) {
			const target = result[column] as (number | null)[];
			for (const value of series[column].slice(part.start, end)) {
				if (value == null) target.push(null);
				else if (column === 'distance') target.push(value + distanceFrom);
				else if (column === 'seconds') target.push(value + secondsFrom);
				else target.push(value);
			}
		}
		distance = result.distance.at(-1) ?? distance;
		seconds = result.seconds.at(-1) ?? seconds;
	});
	return result;
}

/** Where in the columns the tracks of some activities are, each from its first to past its last position. */
export const spansOf = (series: EpicSeries, activities: string[]): [number, number][] =>
	series.parts.flatMap((part, index) =>
		activities.includes(part.activity)
			? [[part.start, series.parts[index + 1]?.start ?? series.distance.length] as [number, number]]
			: []
	);
