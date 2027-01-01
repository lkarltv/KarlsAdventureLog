import { error } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import type { Crag } from '#lib/climbing.js';
import { coverFirst } from '#lib/images.js';
import { requireUser } from '#lib/index.server.js';
import { djangoSessionJson } from '#lib/server/django-auth.js';
import type { Activity, Location } from '#lib/types.js';

export const load = (async (event) => {
	requireUser(event);
	const crag = await djangoSessionJson<Crag>(event, `/api/climbing/crags/${event.params.id}/`);
	if (!crag) error(404, 'Crag not found');
	// Coming from a recording: the climbs logged now belong to it.
	const session = event.url.searchParams.get('activity');
	const [place, activity] = await Promise.all([
		djangoSessionJson<Location>(event, `/api/locations/${crag.location.id}/`),
		session && /^[\da-f-]{36}$/i.test(session)
			? djangoSessionJson<Activity>(event, `/api/activities/${session}/`)
			: null
	]);
	return {
		crag,
		images: coverFirst(place?.images ?? []),
		ownsPlace: place?.user?.uuid === event.locals.user?.uuid,
		session: activity && {
			id: activity.id,
			name: activity.name,
			date: (activity.start_date_local ?? activity.start_date ?? '').slice(0, 10)
		}
	};
}) satisfies PageServerLoad;
