import { describe, expect, it } from 'vitest';
import { seriesOf, spansOf, sportsOf, type EpicSeries } from './epics.js';

const series = {
	latitude: [1, 2, 3, 4, 5],
	longitude: [1, 2, 3, 4, 5],
	distance: [0, 100, 100, 250, 300],
	seconds: [0, 60, 60, 120, 180],
	elevation: [10, 20, null, 40, 50],
	heart_rate: [100, 110, 120, 130, 140],
	cadence: [null, null, null, null, null],
	speed: [1, 1, 1, 1, 1],
	max_heart_rate: 190,
	parts: [
		{ activity: 'a', name: 'A', start: 0 },
		{ activity: 'b', name: 'B', start: 2 }
	]
} as EpicSeries;

describe('one day of an epic', () => {
	it('starts at zero', () => {
		const day = seriesOf(series, new Set(['b']));
		expect(day.distance).toEqual([0, 150, 200]);
		expect(day.seconds).toEqual([0, 60, 120]);
		expect(day.elevation).toEqual([null, 40, 50]);
		expect(day.parts).toEqual([{ activity: 'b', name: 'B', start: 0 }]);
		expect(day.max_heart_rate).toBe(190);
	});
	it('is the whole with all of them', () => {
		expect(seriesOf(series, new Set(['a', 'b']))).toEqual(series);
	});
	it('knows where its tracks are', () => {
		expect(spansOf(series, ['b'])).toEqual([[2, 5]]);
		expect(spansOf(series, ['c'])).toEqual([]);
	});
});

it('names every sport once', () => {
	expect(
		sportsOf([{ sport_type: 'Hike' }, { sport_type: 'ViaFerrata' }, { sport_type: 'Hike' }])
	).toEqual(['Hike', 'ViaFerrata']);
});
