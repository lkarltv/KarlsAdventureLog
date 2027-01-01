/** What a notch of a wheel scrolls is about 100 pixels; finer wheels and trackpads send it in pieces. */
const NOTCH = 60;
/** A swipe on a trackpad rolls on by itself: no faster than this, in ms. */
const PAUSE = 70;
/** After this long without a turn, in ms, pieces of a notch are forgotten. */
const REST = 250;

/** Turns wheel events into single steps: 1 down or right, -1 up or left, 0 while there is not enough. */
export function wheelSteps() {
	let sum = 0;
	let lastEvent = -Infinity;
	let lastStep = -Infinity;
	return (event: Pick<WheelEvent, 'deltaX' | 'deltaY' | 'deltaMode' | 'timeStamp'>): 1 | -1 | 0 => {
		const delta = Math.abs(event.deltaX) > Math.abs(event.deltaY) ? event.deltaX : event.deltaY;
		// Firefox can count in lines, or even in pages.
		const turn = delta * [1, 34, 400][event.deltaMode];
		if (event.timeStamp - lastEvent > REST || turn * sum < 0) sum = 0;
		lastEvent = event.timeStamp;
		sum += turn;
		if (Math.abs(sum) < NOTCH || event.timeStamp - lastStep < PAUSE) return 0;
		const by = sum > 0 ? 1 : -1;
		sum = 0;
		lastStep = event.timeStamp;
		return by;
	};
}
