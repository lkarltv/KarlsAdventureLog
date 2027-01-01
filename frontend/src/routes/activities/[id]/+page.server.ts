import { error } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import type { TrackSeries } from '#lib/components/activities/TrackCharts.svelte';
import { parseImmichIntegration, type IntegrationsResponse } from '#lib/integrations.js';
import type { Epic } from '#lib/epics.js';
import { coverFirst } from '#lib/images.js';
import { requireUser } from '#lib/index.server.js';
import { djangoSessionJson } from '#lib/server/django-auth.js';
import type { Activity, ContentImage } from '#lib/types.js';

export const load = (async (event) => {
	requireUser(event);
	const base = `/api/activities/${event.params.id}/`;
	const activity = await djangoSessionJson<Activity>(event, base);
	if (!activity) error(404, 'Activity not found');

	const [series, visit, integrations, epics] = await Promise.all([
		activity.gpx_file ? djangoSessionJson<TrackSeries>(event, `${base}series/`) : null,
		activity.visit
			? djangoSessionJson<{ images: ContentImage[] }>(event, `/api/visits/${activity.visit}/`)
			: null,
		djangoSessionJson<IntegrationsResponse>(event, '/api/integrations/'),
		event.locals.user?.uuid === activity.user
			? djangoSessionJson<Epic[]>(event, `/api/epics/?activity=${activity.id}`)
			: null
	]);
	// The page draws the series; the whole track again as GeoJSON would only weigh it down.
	const epic = epics?.[0];
	return {
		epic: epic ? { id: epic.id, name: epic.name } : null,
		activity: { ...activity, geojson: undefined },
		series,
		images: coverFirst(visit?.images ?? []),
		hasImmich: parseImmichIntegration(integrations?.immich).enabled
	};
}) satisfies PageServerLoad;
