import type { PageServerLoad } from './$types';
import type { Epic } from '#lib/epics.js';
import { requireUser } from '#lib/index.server.js';
import { djangoSessionJson } from '#lib/server/django-auth.js';

export const load = (async (event) => {
	requireUser(event);
	const epics = (await djangoSessionJson<Epic[]>(event, '/api/epics/')) ?? [];
	// The latest adventure first; one without dates last.
	const when = (epic: Epic) => epic.totals.start_date ?? '';
	return { epics: epics.sort((a, b) => when(b).localeCompare(when(a))) };
}) satisfies PageServerLoad;
