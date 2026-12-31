import { expect, it, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import TopoEditor from './TopoEditor.svelte';
import type { Line } from './topo.js';

const PHOTO =
	'data:image/svg+xml,%3Csvg xmlns="http://www.w3.org/2000/svg" width="400" height="300"/%3E';

// These tests run without the app's stylesheet, and the drawing has to lie over the photo.
const style = document.createElement('style');
style.textContent = `.relative { position: relative } .absolute { position: absolute; inset: 0 }
	.h-full { height: 100% } .w-full { width: 100% } .block { display: block }
	button svg { width: 1em; height: 1em }`;
document.head.append(style);

async function setUp(lines: Line[] = []) {
	addMessages('en', en);
	init({ fallbackLocale: 'en', initialLocale: 'en' });
	const onChange = vi.fn((next: Line[]) => void screen.rerender({ lines: next }));
	const screen = await render(TopoEditor, {
		src: PHOTO,
		lines,
		active: 'a',
		numbers: new Map([['a', 0]]),
		onChange,
		onPick: () => {}
	});
	const drawn = () => onChange.mock.calls.at(-1)![0];
	return { onChange, drawn };
}
const photo = page.getByRole('img', { name: 'The photo with the routes drawn on it' });
const click = async (part: number, down: number) => {
	const box = photo.element().getBoundingClientRect();
	await userEvent.click(photo, { position: { x: box.width * part, y: box.height * down } });
};

it('draws a line point by point, marks a bolt, and undoes one step at a time', async () => {
	const { drawn } = await setUp();
	await vi.waitFor(() =>
		expect(photo.element().getBoundingClientRect().height).toBeGreaterThan(50)
	);
	await click(0.5, 0.9);
	await click(0.25, 0.2);
	expect(drawn()[0].points).toHaveLength(2);
	expect(drawn()[0].points[1][0]).toBeCloseTo(0.25, 1);

	await page.getByRole('button', { name: 'Bolt', exact: true }).click();
	await click(0.4, 0.5);
	expect(drawn()[0].markers).toMatchObject([{ type: 'bolt' }]);
	await page.getByRole('button', { name: 'Undo' }).click();
	expect(drawn()[0].markers).toEqual([]);
	expect(drawn()[0].points).toHaveLength(2);
});

it('erases a point, and a line with nothing left goes', async () => {
	const { drawn } = await setUp([{ route: 'a', points: [[0.5, 0.5]], markers: [] }]);
	await vi.waitFor(() =>
		expect(photo.element().getBoundingClientRect().height).toBeGreaterThan(50)
	);
	await page.getByRole('button', { name: 'Erase' }).click();
	await click(0.5, 0.5);
	expect(drawn()).toEqual([]);
});
