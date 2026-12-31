import { afterEach, describe, expect, it, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import ActivityImportDialog from './ActivityImportDialog.svelte';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: {} } }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const json = (body: unknown, status: number) =>
	new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

afterEach(() => vi.unstubAllGlobals());

describe('ActivityImportDialog', () => {
	it('sends every file by itself, and one that fails does not stop the rest', async () => {
		const names: string[] = [];
		vi.stubGlobal(
			'fetch',
			vi.fn(async (_url: string, init: RequestInit) => {
				const { name } = (init.body as FormData).get('file') as File;
				names.push(name);
				if (name === 'bad.gpx') return json({ detail: 'Broken file.', code: 'x' }, 400);
				if (name === 'again.gpx')
					return json({ detail: 'Have it.', code: 'activity.already_imported' }, 409);
				return json({ activity: { name: 'Ridge' }, created_location: true }, 201);
			})
		);
		const onClose = vi.fn();
		render(ActivityImportDialog, { onClose });

		const input = document.querySelector<HTMLInputElement>('input[type=file]')!;
		await userEvent.upload(
			input,
			['bad.gpx', 'notes.txt', 'again.gpx', 'ridge.fit'].map((name) => new File(['x'], name))
		);

		await expect.element(page.getByText('4 of 4 done')).toBeVisible();
		await expect.element(page.getByText('Broken file.')).toBeVisible();
		await expect.element(page.getByText('Not an activity file')).toBeVisible();
		await expect.element(page.getByText('Already in your log')).toBeVisible();
		await expect.element(page.getByText('Imported, with a new place')).toBeVisible();
		expect(names).toEqual(['bad.gpx', 'again.gpx', 'ridge.fit']);

		await page.getByRole('button', { name: 'Close' }).last().click();
		expect(onClose).toHaveBeenCalledWith(true);
	});
});
