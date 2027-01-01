import { expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import TrackCharts from './TrackCharts.svelte';

vi.mock('$app/env/public', () => ({}));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const steps = Array.from({ length: 101 }, (_, index) => index);
const series = {
	latitude: steps,
	longitude: steps,
	distance: steps.map((step) => step * 10),
	seconds: steps.map((step) => step * 60),
	elevation: steps.map((step) => (step === 60 ? 2391 : 1710 + step)),
	heart_rate: steps.map((step) => (step < 50 ? 100 : 190)),
	cadence: [],
	speed: steps.map(() => 1),
	max_heart_rate: 200
};

it('colors the heart rate by zone and names the highest point', async () => {
	await render(TrackCharts, { series });
	await expect.element(page.getByText('▲ 2391', { exact: true })).toBeInTheDocument();
	await expect.element(page.getByText('Maximum 200 bpm', { exact: true })).toBeInTheDocument();
	expect(document.querySelectorAll('linearGradient')).toHaveLength(3);
});

it('shows only the chosen charts and says where it was clicked', async () => {
	const onPick = vi.fn();
	await render(TrackCharts, { series, only: ['elevation'], onPick });
	await expect.element(page.getByText('Elevation', { exact: true })).toBeInTheDocument();
	expect(page.getByText('Speed', { exact: true }).elements()).toHaveLength(0);
	const chart = document.querySelector('svg')!;
	const box = chart.getBoundingClientRect();
	const clientX = box.left + 44 + (box.width - 56) / 4;
	chart.dispatchEvent(new PointerEvent('pointermove', { clientX, bubbles: true }));
	chart.dispatchEvent(new MouseEvent('click', { clientX, bubbles: true }));
	expect(onPick).toHaveBeenCalledWith(25, false);
});
