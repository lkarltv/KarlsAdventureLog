import { expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../locales/en.json';
import ImageDisplayModal from './ImageDisplayModal.svelte';
import { withCover } from '#lib/images.js';
import type { ContentImage } from '#lib/types.js';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const PIXEL = 'data:image/gif;base64,R0lGODlhAQABAAAAACwAAAAAAQABAAA=';
const images = ['a', 'b', 'c'].map(
	(id) => ({ id, image: PIXEL, is_primary: id === 'a', source: 'upload' }) as ContentImage
);

it('makes the shown photo the cover, and goes on showing it', async () => {
	const onMakeCover = vi.fn(async () => true);
	const screen = await render(ImageDisplayModal, { images, initialIndex: 2, onMakeCover });

	await page.getByRole('button', { name: 'Use as cover' }).click();
	expect(onMakeCover).toHaveBeenCalledWith(images[2]);

	await expect.element(page.getByRole('button', { name: 'Cover', exact: true })).toBeDisabled();

	// The page loads again with the cover in front.
	await screen.rerender({ images: withCover(images, images[2]) });
	await expect.element(page.getByText('1 of 3', { exact: true })).toBeInTheDocument();
	await expect.element(page.getByRole('button', { name: 'Cover' })).toBeDisabled();
});

it('offers no cover to a reader', async () => {
	await render(ImageDisplayModal, { images });
	await expect.element(page.getByText('1 of 3', { exact: true })).toBeInTheDocument();
	expect(page.getByRole('button', { name: /cover/i }).elements()).toHaveLength(0);
});
