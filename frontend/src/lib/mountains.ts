/** Peaks, summits and traverses: shapes and requests. Climbing (`climbing.ts`) sends its requests here too. */

import { get } from 'svelte/store';
import { t } from 'svelte-i18n';
import { apiErrorMessage, type Schemas } from '#lib/api/index.js';
import { addToast } from '#lib/toasts.js';

export type PeakSummary = Schemas['PeakList'];
export type Peak = Schemas['Peak'];
export type PeakOnTrack = Schemas['PeakOnTrack'];
export type Summit = Schemas['Summit'];
export type Traverse = Schemas['Traverse'];
export type TraverseSeries = Schemas['TraverseSeries'];

/**
 * Sends JSON to `/api/<path>`. Returns the answer, or null after showing what went wrong.
 * A deletion answers with true.
 */
export async function mountainApi<T = true>(
	method: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE',
	path: string,
	body?: unknown
): Promise<T | null> {
	const response = await fetch(`/api/${path}`, {
		method,
		...(body === undefined
			? {}
			: { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
	}).catch(() => null);
	if (response?.status === 204) return true as T;
	const data = await response?.json().catch(() => null);
	if (response?.ok) return data as T;
	addToast('error', apiErrorMessage(data, get(t)('climbing.failed')));
	return null;
}
