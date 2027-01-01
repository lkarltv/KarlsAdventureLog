import type { PageServerLoad } from './$types';
import { failLoad, requireUser } from '#lib/index.server.js';
import type { Epic } from '#lib/epics.js';
import type { IntegrationsResponse } from '#lib/integrations.js';
import { djangoSessionJson } from '#lib/server/django-auth.js';
import type { ActivityLog } from '#lib/types.js';

const PUBLIC_SERVER_URL = process.env['PUBLIC_SERVER_URL'];
const serverEndpoint = PUBLIC_SERVER_URL || 'http://localhost:8000';

const PAGE_SIZE = 30;
const SORTS = ['-start_date', '-distance', '-elevation_gain', '-elev_high', '-moving_time'];

export const load = (async (event) => {
	requireUser(event);

	const asked = event.url.searchParams;
	const q = asked.get('q')?.trim() ?? '';
	const sport = asked.get('sport') ?? '';
	const year = asked.get('year') ?? '';
	const sort = SORTS.includes(asked.get('sort') ?? '') ? asked.get('sort')! : SORTS[0];
	const page = Math.max(1, Number.parseInt(asked.get('page') ?? '', 10) || 1);

	const query = new URLSearchParams({
		page: String(page),
		page_size: String(PAGE_SIZE),
		ordering: sort
	});
	// Searching or ranking is about single activities; by date, an epic is one entry.
	const grouped = !q && !sport && sort === SORTS[0];
	if (grouped) query.set('group_epics', 'true');
	if (q) query.set('q', q);
	if (sport) query.set('sport_type', sport);
	if (year) query.set('year', year);

	const response = await fetch(`${serverEndpoint}/api/activities/log/?${query}`, {
		headers: { Cookie: `sessionid=${event.cookies.get('sessionid')}` }
	});
	const [integrations, epics] = await Promise.all([
		djangoSessionJson<IntegrationsResponse>(event, '/api/integrations/'),
		djangoSessionJson<Epic[]>(event, '/api/epics/')
	]);
	if (!response.ok) failLoad(event, response.status, 'Failed to load activities');
	const log: ActivityLog = await response.json();

	return {
		log,
		grouped,
		epics: epics ?? [],
		hasGarmin: Boolean(integrations?.garmin?.exists),
		filters: { q, sport, year, sort },
		page,
		totalPages: Math.max(1, Math.ceil(log.count / PAGE_SIZE))
	};
}) satisfies PageServerLoad;
