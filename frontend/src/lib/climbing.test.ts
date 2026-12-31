import { describe, expect, it } from 'vitest';
import { readRouteLines } from './climbing.js';

const isGrade = (word: string) => /^([4-9][abc]?\+?|5\.\d+[a-d]?|V\d+)$/i.test(word);
const read = (text: string) => readRouteLines(text, isGrade);

describe('readRouteLines', () => {
	it('reads lines the way people type them', () => {
		expect(read('Ciao bella 6a+ 25m 11 bolts\n\n2. 6b Pillar of the sun\nNo grade here')).toEqual([
			{ name: 'Ciao bella', grade: '6a+', length: 25, bolts: 11 },
			{ name: 'Pillar of the sun', grade: '6b' },
			{ name: 'No grade here' }
		]);
	});

	it('takes the grade from the end when the name has a number too', () => {
		expect(read('Route 66 (7a)')).toEqual([{ name: 'Route 66', grade: '7a' }]);
		expect(read('7 Up 6c')).toEqual([{ name: '7 Up', grade: '6c' }]);
		expect(read('6a')).toEqual([{ name: '6a' }]);
	});

	it('reads columns', () => {
		expect(read('Mars; 7a; 30; 14\nVenus\t6c')).toEqual([
			{ name: 'Mars', grade: '7a', length: 30, bolts: 14 },
			{ name: 'Venus', grade: '6c' }
		]);
	});
});
