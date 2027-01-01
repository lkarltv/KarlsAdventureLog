import { error } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import type { Epic, EpicPhoto, EpicSeries } from '#lib/epics.js';
import { coverFirst } from '#lib/images.js';
import { requireUser } from '#lib/index.server.js';
import { djangoSessionJson } from '#lib/server/django-auth.js';

export const load = (async (event) => {
	requireUser(event);
	const base = `/api/epics/${event.params.id}/`;
	const [epic, series, photos] = await Promise.all([
		djangoSessionJson<Epic>(event, base),
		djangoSessionJson<EpicSeries>(event, `${base}series/`),
		djangoSessionJson<EpicPhoto[]>(event, `${base}photos/`)
	]);
	if (!epic) error(404, 'Epic not found');
	// Primary here means the cover of the epic, not that of one of its visits.
	const images = (photos ?? []).map((photo) => ({
		...photo,
		is_primary: photo.id === epic.cover?.id
	}));
	return { epic, series, images: coverFirst(images) };
}) satisfies PageServerLoad;
