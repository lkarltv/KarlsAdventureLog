import { error } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import { requireUser } from '#lib/index.server.js';
import type { Traverse, TraverseSeries } from '#lib/mountains.js';
import { djangoSessionJson } from '#lib/server/django-auth.js';

export const load = (async (event) => {
	requireUser(event);
	const base = `/api/traverses/${event.params.id}/`;
	const [traverse, series] = await Promise.all([
		djangoSessionJson<Traverse>(event, base),
		djangoSessionJson<TraverseSeries>(event, `${base}series/`)
	]);
	if (!traverse) error(404, 'Traverse not found');
	return { traverse, series };
}) satisfies PageServerLoad;
