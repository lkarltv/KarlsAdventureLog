import { describe, expect, it } from 'vitest';
import { inPhoto, simplify, smoothPath, type Position } from './topo.js';

const size = { width: 100, height: 200 };

describe('topo geometry', () => {
	it('draws through every point', () => {
		const path = smoothPath(
			[
				[0, 1],
				[0.5, 0.5],
				[1, 0]
			],
			size
		);
		expect(path.startsWith('M0 200')).toBe(true);
		expect(path.match(/C/g)).toHaveLength(2);
		expect(path.endsWith('100 0')).toBe(true);
		expect(smoothPath([], size)).toBe('');
	});

	it('keeps the corners of a stroke and drops the rest', () => {
		const up = Array.from({ length: 20 }, (_, i): Position => [0.1, 0.9 - i * 0.02]);
		const right = Array.from({ length: 20 }, (_, i): Position => [0.1 + i * 0.04, 0.52]);
		expect(simplify([...up, ...right], size)).toEqual([up[0], [0.1, 0.52], right[19]]);
	});

	it('stays on the photo', () => expect(inPhoto(-0.2, 1.4)).toEqual([0, 1]));
});
