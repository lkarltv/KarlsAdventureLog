/** Crags, routes and the logbook: shapes, choices and requests shared by the climbing pages. */

import { get } from 'svelte/store';
import { t } from 'svelte-i18n';
import { apiErrorMessage, type Schemas } from '#lib/api/index.js';
import { addToast } from '#lib/toasts.js';

export type Crag = Schemas['Crag'];
export type CragSummary = Schemas['CragList'];
export type ClimbingRoute = Schemas['ClimbingRoute'];
export type Ascent = Schemas['Ascent'];
export type Sector = Schemas['Sector'];
export type Topo = Schemas['Topo'];
export type TopoLine = Schemas['TopoLine'];
export type ClimbingStats = Schemas['ClimbingStats'];
export type AscentStyle = Ascent['style'];
export type Discipline = NonNullable<ClimbingRoute['discipline']>;

/** The sport whose grading systems a discipline uses. */
export const DISCIPLINE_SPORTS: Record<Discipline, string> = {
	sport: 'RockClimbing',
	trad: 'RockClimbing',
	multi_pitch: 'RockClimbing',
	boulder: 'Bouldering',
	via_ferrata: 'ViaFerrata',
	alpine: 'Mountaineering',
	ice: 'IceClimbing'
};
export const DISCIPLINES = Object.keys(DISCIPLINE_SPORTS) as Discipline[];

/** Best first. */
export const STYLES: AscentStyle[] = [
	'onsight',
	'flash',
	'redpoint',
	'top_rope',
	'hung',
	'attempt'
];
export const isSend = (style: AscentStyle | null | undefined) =>
	style === 'onsight' || style === 'flash' || style === 'redpoint';

export const ASPECTS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'] as const;

/**
 * Calls the climbing API. Returns the answer, or null after showing what went wrong.
 * A deletion answers with true.
 */
export async function climbingApi<T = true>(
	method: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE',
	path: string,
	body?: unknown
): Promise<T | null> {
	const response = await fetch(`/api/climbing/${path}`, {
		method,
		...(body === undefined
			? {}
			: { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
	}).catch(() => null);
	if (response?.status === 204) return true as T;
	const data = await response?.json().catch(() => null);
	if (response?.ok) return data as T;
	addToast('error', apiErrorMessage(data, get(t)('climbing.failed')));
	return null;
}

export type RouteDraft = {
	name: string;
	grade?: string;
	length?: number;
	bolts?: number;
};

/**
 * Routes from pasted lines such as "Ciao bella 6a+ 25m 11 bolts", "6b Pillar" or "Name; 7a; 30; 14".
 * The grade is the first word `isGrade` knows, reading from either end of the line.
 */
export function readRouteLines(text: string, isGrade: (word: string) => boolean): RouteDraft[] {
	return text
		.split('\n')
		.map((line) => line.trim())
		.filter(Boolean)
		.map((line) => readRouteLine(line, isGrade))
		.filter((route) => route.name);
}

function readRouteLine(line: string, isGrade: (word: string) => boolean): RouteDraft {
	const cells = line.split(/[;\t|]/).map((cell) => cell.trim());
	if (cells.length > 1) {
		const [name, grade, length, bolts] = cells;
		return {
			name,
			...(grade ? { grade } : {}),
			...(parseInt(length) ? { length: parseInt(length) } : {}),
			...(parseInt(bolts) ? { bolts: parseInt(bolts) } : {})
		};
	}
	const route: RouteDraft = { name: line };
	const take = (pattern: RegExp) => {
		const found = route.name.match(pattern);
		if (found) route.name = route.name.replace(found[0], ' ').trim();
		return found ? parseInt(found[1]) : undefined;
	};
	// A number in front is the route's place in the guidebook.
	route.name = route.name.replace(/^\d{1,3}[.)]\s+/, '');
	const bolts = take(/\b(\d{1,3})\s*(?:bolts?|draws?|qd)\b/i);
	const length = take(/\b(\d{1,4})\s*m(?:eters?)?\b/i);
	const words = route.name.split(/\s+/);
	const last = words.length - 1;
	const at = [last, 0, ...words.keys()].find(
		(index) => words.length > 1 && isGrade(bare(words[index]))
	);
	if (at !== undefined) {
		route.grade = bare(words[at]);
		words.splice(at, 1);
	}
	route.name = words.join(' ').replace(/[\s,\-–]+$/, '');
	if (length) route.length = length;
	if (bolts) route.bolts = bolts;
	return route;
}

const bare = (word: string) => word.replace(/^[(,]+|[),]+$/g, '');
