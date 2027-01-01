import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import TrackPhotosDialog from './TrackPhotosDialog.svelte';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: {} } }));

const photo = (id: string, extra = {}) => ({
	id,
	file_name: `${id}.jpg`,
	is_video: false,
	taken: '2026-08-01T08:00:00Z',
	latitude: 47.5,
	longitude: 10.4,
	distance: 1200,
	off_track: 0,
	position_from: 'track',
	added: false,
	image_url: '',
	...extra
});
const sent: { asset_ids: string[]; clock_offset_minutes: number }[] = [];
const asked: string[] = [];
let more: ReturnType<typeof photo>[] = [];

beforeEach(() => {
	addMessages('en', en);
	init({ fallbackLocale: 'en', initialLocale: 'en' });
	sent.length = asked.length = 0;
	more = [];
	localStorage.clear();
	vi.stubGlobal('fetch', async (url: string, options?: RequestInit) => {
		if (options?.method === 'POST') {
			sent.push(JSON.parse(String(options.body)));
			return Response.json({ added: 1 });
		}
		asked.push(url);
		return Response.json([photo('summit'), photo('hut'), photo('kept', { added: true }), ...more]);
	});
});
afterEach(() => vi.unstubAllGlobals());

it('offers every photo that is not there yet, and adds the ones left chosen', async () => {
	const onAdded = vi.fn();
	render(TrackPhotosDialog, { activityId: 'a', units: 'metric', onAdded, onClose: () => {} });

	await expect.element(page.getByRole('button', { name: 'kept.jpg' })).toBeDisabled();
	await expect.element(page.getByRole('button', { name: 'Add 2 photos' })).toBeVisible();
	await page.getByRole('button', { name: 'hut.jpg' }).click();
	await page.getByRole('button', { name: 'Add 1 photo' }).click();

	await vi.waitFor(() => expect(onAdded).toHaveBeenCalled());
	expect(sent).toEqual([
		{ activity: 'a', asset_ids: ['summit'], clock_offset_minutes: 0, max_off_track: 21_000_000 }
	]);
});

it('looks again with a corrected camera clock', async () => {
	render(TrackPhotosDialog, {
		activityId: 'a',
		units: 'metric',
		onAdded: () => {},
		onClose: () => {}
	});
	await page.getByRole('spinbutton').fill('60');
	await page.getByRole('button', { name: 'Search again' }).click();
	await vi.waitFor(() => expect(asked.at(-1)).toContain('clock_offset_minutes=60'));
});

it('chooses by kind, and lets photos with a bad position in', async () => {
	more = [photo('clip', { is_video: true }), photo('wack', { off_track: 1400 })];
	const onAdded = vi.fn();
	render(TrackPhotosDialog, { activityId: 'a', units: 'metric', onAdded, onClose: () => {} });

	await expect.element(page.getByText('3 of 3 chosen')).toBeVisible();
	await page.getByRole('button', { name: 'None', exact: true }).click();
	await expect.element(page.getByRole('button', { name: 'Add photos' })).toBeDisabled();
	await page.getByRole('button', { name: 'Only videos' }).click();
	await expect.element(page.getByText('1 of 3 chosen')).toBeVisible();

	await page.getByRole('combobox').selectOptions('Any distance');
	await expect.element(page.getByText('GPS 1.4 km off, placed by time')).toBeVisible();
	await page.getByRole('button', { name: 'Only photos' }).click();
	await page.getByRole('button', { name: 'Add 3 photos' }).click();
	await vi.waitFor(() => expect(onAdded).toHaveBeenCalled());
	expect(sent[0].asset_ids).toEqual(['summit', 'hut', 'wack']);
});
