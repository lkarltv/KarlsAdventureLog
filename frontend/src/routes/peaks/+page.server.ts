import type { PageServerLoad } from './$types';
import type { Paginated } from '#lib/api/index.js';
import { requireUser } from '#lib/index.server.js';
import type { PeakSummary, Summit, Traverse } from '#lib/mountains.js';
import { djangoSessionJson } from '#lib/server/django-auth.js';

export const load = (async (event) => {
	requireUser(event);
	const [peaks, summits, traverses] = await Promise.all([
		djangoSessionJson<PeakSummary[]>(event, '/api/peaks/'),
		djangoSessionJson<Paginated<Summit>>(event, '/api/summits/?page_size=500'),
		djangoSessionJson<Traverse[]>(event, '/api/traverses/')
	]);
	return { peaks: peaks ?? [], summits: summits?.results ?? [], traverses: traverses ?? [] };
}) satisfies PageServerLoad;
