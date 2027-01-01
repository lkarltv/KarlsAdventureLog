import { describe, expect, it } from 'vitest';
import {
	CLOSED,
	closestSpot,
	followed,
	niceTicks,
	picked,
	secondsInZones,
	speedTop,
	thinned,
	zoneOf
} from './trackChart.js';

describe('heart rate zones', () => {
	it('are tenths of the maximum from half of it on', () => {
		expect([60, 99, 100, 120, 140, 160, 180, 205].map((bpm) => zoneOf(bpm, 200))).toEqual([
			0, 0, 0, 1, 2, 3, 4, 4
		]);
	});
	it('add up the time', () => {
		expect(secondsInZones([100, 100, 150, null, 190], [0, 10, 30, 40, 45], 200)).toEqual([
			10, 0, 20, 0, 5
		]);
		expect(secondsInZones([100, 100], [null, null], 200)).toBeNull();
	});
});

describe('scales', () => {
	it('keep a GPS jump from flattening the speed', () => {
		const walk = Array.from({ length: 200 }, (_, i) => 3 + (i % 3));
		expect(speedTop(walk)).toBe(5);
		expect(speedTop([...walk, 35.6])).toBe(7.5);
	});
	it('have round ticks', () => {
		expect(niceTicks(1710, 2391, 3)).toEqual([2000]);
		expect(niceTicks(1710, 2391, 4)).toEqual([1800, 2000, 2200]);
	});
	it('keep a peak between two pixels', () => {
		const values = [1, 1, 9, 1, 0, 1, null, 2];
		expect(thinned(values, (i) => (i < 6 ? 0 : 1))).toEqual([2, 4, 7]);
	});
});

it('finds the closest photo along the track, within reach', () => {
	const spots = [{ at: 0 }, { at: 3 }];
	expect(closestSpot(spots, [0, 100, 200, 300], 2)).toBe(spots[1]);
	expect(closestSpot(spots, [0, 100, 200, 300], 2, 50)).toBeNull();
});

describe('the photo window', () => {
	it('opens, follows, pins and lets go', () => {
		expect(followed(CLOSED, 'a')).toBe(CLOSED);
		let window = picked(CLOSED, 'a');
		expect(window).toMatchObject({ shown: 'a', pinned: false });
		window = followed(window, 'b');
		expect(window).toMatchObject({ shown: 'b', pinned: false });
		expect(followed(window, null)).toBe(window);
		window = picked(window, 'b');
		expect(window).toMatchObject({ shown: 'b', pinned: true });
		// Pinned: the cursor and another click on it change nothing.
		expect(followed(window, 'c')).toBe(window);
		expect(picked(window, 'b')).toBe(window);
		window = picked(window, 'c');
		expect(window).toMatchObject({ shown: 'c', pinned: false });
		expect(picked(window, 'c').pinned).toBe(true);
	});
	it('takes a second tap of a finger to pin', () => {
		// The tap itself moves the cursor there before it counts as a click.
		const window = picked(followed(picked(CLOSED, 'a', true), 'b'), 'b', true);
		expect(window).toMatchObject({ shown: 'b', pinned: false });
		expect(picked(window, 'b', true).pinned).toBe(true);
	});
});
