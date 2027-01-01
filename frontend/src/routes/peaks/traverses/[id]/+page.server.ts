import { redirect } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';

// Traverses became epics, each under the id it had.
export const load = (({ params }) => redirect(308, `/epics/${params.id}`)) satisfies PageServerLoad;
