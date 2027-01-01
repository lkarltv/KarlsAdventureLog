import { error } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import type { TrackSeries } from '#lib/components/activities/TrackCharts.svelte';
import { parseImmichIntegration, type IntegrationsResponse } from '#lib/integrations.js';
import { coverFirst } from '#lib/images.js';
import { requireUser } from '#lib/index.server.js';
import { djangoSessionJson } from '#lib/server/django-auth.js';
import type { Activity, ContentImage } from '#lib/types.js';

export const load = (async (event) => {
	requireUser(event);
	const base = `/api/activities/${event.params.id}/`;
	const activity = await djangoSessionJson<Activity>(event, base);
	if (!activity) error(404, 'Activity not found');

	const [series, visit, integrations] = await Promise.all([
		activity.gpx_file ? djangoSessionJson<TrackSeries>(event, `${base}series/`) : null,
		activity.visit
			? djangoSessionJson<{ images: ContentImage[] }>(event, `/api/visits/${activity.visit}/`)
			: null,
		djangoSessionJson<IntegrationsResponse>(event, '/api/integrations/')
	]);
	// The page draws the series; the whole track again as GeoJSON would only weigh it down.
	return {
		activity: { ...activity, geojson: undefined },
		series,
		images: coverFirst(visit?.images ?? []),
		hasImmich: parseImmichIntegration(integrations?.immich).enabled
	};
}) satisfies PageServerLoad;
