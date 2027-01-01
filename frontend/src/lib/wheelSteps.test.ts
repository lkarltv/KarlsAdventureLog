import { expect, it } from 'vitest';
import { wheelSteps } from './wheelSteps.js';

const turn = (deltaY: number, timeStamp: number, deltaMode = 0, deltaX = 0) => ({
	deltaX,
	deltaY,
	deltaMode,
	timeStamp
});

it('makes one step of a notch, in pixels or lines', () => {
	const steps = wheelSteps();
	expect([steps(turn(100, 0)), steps(turn(-100, 200)), steps(turn(3, 400, 1))]).toEqual([1, -1, 1]);
});

it('adds up the pieces of a fine wheel, and forgets old ones', () => {
	const steps = wheelSteps();
	expect([0, 20, 40, 60].map((time) => steps(turn(15, time)))).toEqual([0, 0, 0, 1]);
	expect([steps(turn(40, 1000)), steps(turn(40, 2000))]).toEqual([0, 0]);
});

it('does not race through everything on a swipe', () => {
	const steps = wheelSteps();
	const taken = Array.from({ length: 50 }, (_, n) => steps(turn(90, n * 10))).filter(Boolean);
	expect(taken.length).toBeLessThanOrEqual(8);
});

it('goes sideways too', () => {
	expect(wheelSteps()(turn(5, 0, 0, -100))).toBe(-1);
});
