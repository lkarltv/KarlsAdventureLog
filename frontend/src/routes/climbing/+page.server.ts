import type { PageServerLoad } from './$types';
import type { Paginated } from '#lib/api/index.js';
import type { Ascent, ClimbingRoute, ClimbingStats, CragSummary } from '#lib/climbing.js';
import { requireUser } from '#lib/index.server.js';
import { djangoSessionJson } from '#lib/server/django-auth.js';

export const load = (async (event) => {
	requireUser(event);
	const year = event.url.searchParams.get('year') ?? '';
	const only = /^\d{4}$/.test(year) ? `year=${year}` : '';
	const get = <T>(path: string) => djangoSessionJson<T>(event, `/api/climbing/${path}`);
	const [crags, projects, ascents, stats] = await Promise.all([
		get<CragSummary[]>('crags/'),
		get<Paginated<ClimbingRoute>>('routes/?projects=true&page_size=200'),
		get<Paginated<Ascent>>(`ascents/?page_size=100&${only}`),
		get<ClimbingStats>(`stats/?${only}`)
	]);
	return {
		crags,
		projects: projects?.results ?? [],
		ascents,
		stats,
		year: only ? year : ''
	};
}) satisfies PageServerLoad;
