import { expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { createRawSnippet } from 'svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import FloatingWindow from './FloatingWindow.svelte';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

it('steps with the arrow keys and the wheel, only under the pointer', async () => {
	const onStep = vi.fn();
	await render(FloatingWindow, {
		title: '1 of 3',
		remember: 'test-window',
		onClose: () => {},
		onStep,
		children: createRawSnippet(() => ({ render: () => '<p>Photo</p>' }))
	});
	const frame = page.getByLabelText('1 of 3', { exact: true });
	await expect.element(frame).toBeInTheDocument();
	const key = (name: string, more = {}) =>
		document.body.dispatchEvent(
			new KeyboardEvent('keydown', { key: name, bubbles: true, cancelable: true, ...more })
		);

	key('ArrowRight');
	expect(onStep).not.toHaveBeenCalled();

	frame.element().dispatchEvent(new PointerEvent('pointerenter'));
	key('ArrowRight');
	key('ArrowUp');
	// The browser's own "back".
	key('ArrowLeft', { altKey: true });
	expect(onStep.mock.calls).toEqual([[1], [-1]]);

	frame.element().dispatchEvent(new WheelEvent('wheel', { deltaY: 100, bubbles: true }));
	expect(onStep).toHaveBeenLastCalledWith(1);
	expect(onStep).toHaveBeenCalledTimes(3);

	frame.element().dispatchEvent(new PointerEvent('pointerleave'));
	key('ArrowRight');
	expect(onStep).toHaveBeenCalledTimes(3);
});
