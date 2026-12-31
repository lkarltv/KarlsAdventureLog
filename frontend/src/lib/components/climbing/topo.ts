/** The geometry of a topo. Positions are parts (0 to 1) of the photo's width and height. */

export type Position = [number, number];
export type Marker = {
	type: 'bolt' | 'anchor' | 'start' | 'top' | 'crux';
	x: number;
	y: number;
};
export type Line = { route: string; points: Position[]; markers: Marker[] };
type Size = { width: number; height: number };

export const MARKER_TYPES: Marker['type'][] = ['bolt', 'anchor', 'start', 'top', 'crux'];

/** Told apart on rock, in every kind of color vision; a number on each line says which is which too. */
export const LINE_COLORS = [
	'#ffd400',
	'#ff5a36',
	'#38b6ff',
	'#ff8ad8',
	'#7ee081',
	'#ffffff',
	'#c59bff',
	'#ff9f1a'
];
export const lineColor = (index: number) => LINE_COLORS[index % LINE_COLORS.length];

const clamp = (value: number) => Math.min(1, Math.max(0, value));
export const inPhoto = (x: number, y: number): Position => [clamp(x), clamp(y)];

/** An SVG path through every point, rounded between them (Catmull-Rom). */
export function smoothPath(points: Position[], { width, height }: Size): string {
	const at = points.map(([x, y]) => [x * width, y * height]);
	if (at.length === 0) return '';
	const round = (value: number) => Math.round(value * 10) / 10;
	let path = `M${round(at[0][0])} ${round(at[0][1])}`;
	for (let i = 0; i < at.length - 1; i++) {
		const [before, from, to, after] = [
			at[i - 1] ?? at[i],
			at[i],
			at[i + 1],
			at[i + 2] ?? at[i + 1]
		];
		const controls = [
			from[0] + (to[0] - before[0]) / 6,
			from[1] + (to[1] - before[1]) / 6,
			to[0] - (after[0] - from[0]) / 6,
			to[1] - (after[1] - from[1]) / 6,
			to[0],
			to[1]
		].map(round);
		path += `C${controls.join(' ')}`;
	}
	return path;
}

/** A hand-drawn stroke with only the points that shape it (Ramer-Douglas-Peucker). `tolerance` is in pixels. */
export function simplify(points: Position[], size: Size, tolerance = 3): Position[] {
	if (points.length < 3) return points;
	const px = ([x, y]: Position) => [x * size.width, y * size.height];
	const [ax, ay] = px(points[0]);
	const [bx, by] = px(points[points.length - 1]);
	const length = Math.hypot(bx - ax, by - ay);
	let farthest = 0;
	let at = 0;
	for (let i = 1; i < points.length - 1; i++) {
		const [x, y] = px(points[i]);
		const off = length
			? Math.abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / length
			: Math.hypot(x - ax, y - ay);
		if (off > farthest) [farthest, at] = [off, i];
	}
	if (farthest <= tolerance) return [points[0], points[points.length - 1]];
	return [
		...simplify(points.slice(0, at + 1), size, tolerance).slice(0, -1),
		...simplify(points.slice(at), size, tolerance)
	];
}
