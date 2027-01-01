import { get } from 'svelte/store';
import { t } from 'svelte-i18n';
import { invalidateAll } from '$app/navigation';
import { addToast } from './toasts.js';
import type { ContentImage } from './types.js';

/**
 * Make a photo the cover of its record, or of the location `locationId`, one of whose visits it may
 * be from, and load the page again. Says whether it worked.
 */
export async function makeCover(image: ContentImage, locationId?: string): Promise<boolean> {
	try {
		const response = await fetch(`/api/images/${image.id}/toggle-primary/`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(locationId ? { location: locationId } : {})
		});
		if (!response.ok) throw new Error(String(response.status));
	} catch {
		addToast('error', get(t)('images.cover_failed'));
		return false;
	}
	void invalidateAll();
	return true;
}
