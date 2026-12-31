import type { PageServerLoad } from './$types';
import { parseImmichIntegration, type IntegrationsResponse } from '#lib/integrations.js';
import { requireUser } from '#lib/index.server.js';
import { djangoSessionJson } from '#lib/server/django-auth.js';

export const load = (async (event) => {
	requireUser(event);
	const integrations = await djangoSessionJson<IntegrationsResponse>(event, '/api/integrations/');
	return { hasImmich: parseImmichIntegration(integrations?.immich).enabled };
}) satisfies PageServerLoad;
