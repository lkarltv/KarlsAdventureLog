import { error } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import type { Crag } from '#lib/climbing.js';
import { requireUser } from '#lib/index.server.js';
import { djangoSessionJson } from '#lib/server/django-auth.js';

export const load = (async (event) => {
	requireUser(event);
	const crag = await djangoSessionJson<Crag>(event, `/api/climbing/crags/${event.params.id}/`);
	const topo = crag?.topos.find((item) => item.id === event.params.topo);
	if (!crag || !topo) error(404, 'Topo not found');
	return { crag, topo };
}) satisfies PageServerLoad;
