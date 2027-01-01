import type { Schemas } from './api/index.js';

export type GarminIntegration = Schemas['GarminIntegration'];

const POLL_MS = 2500;

/** Ask for a sync and follow it until it is done; `onState` sees every step. */
export async function syncGarmin(
	onState: (state: GarminIntegration) => void,
	signal?: AbortSignal
): Promise<GarminIntegration> {
	const response = await fetch('/api/integrations/garmin/sync/', { method: 'POST', signal });
	if (!response.ok) throw new Error(String(response.status));
	const state = (await response.json()) as GarminIntegration;
	onState(state);
	return followGarmin(state, onState, signal);
}

export async function followGarmin(
	state: GarminIntegration,
	onState: (state: GarminIntegration) => void,
	signal?: AbortSignal
): Promise<GarminIntegration> {
	while (state.syncing && !signal?.aborted) {
		await new Promise((resolve) => setTimeout(resolve, POLL_MS));
		if (signal?.aborted) break;
		const response = await fetch('/api/integrations/garmin/', { signal });
		if (!response.ok) throw new Error(String(response.status));
		state = (await response.json()) as GarminIntegration;
		onState(state);
	}
	return state;
}
