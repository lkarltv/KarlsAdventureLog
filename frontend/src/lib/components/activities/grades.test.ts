import { afterEach, describe, expect, it, vi } from 'vitest';
import { draftToFormData, emptyDraft } from './activityForm';
import { loadGradeSystems, systemsFor, type GradeSystems } from './grades';

const all: GradeSystems = {
	systems: [{ key: 'french', label: 'French', grades: ['6a', '6b'] }],
	by_sport: { RockClimbing: ['french', 'uiaa'] }
};

afterEach(() => vi.unstubAllGlobals());

describe('systemsFor', () => {
	it('offers what suits the sport, default first, and keeps the one in use', () => {
		expect(systemsFor(all, 'RockClimbing')).toEqual(['french', 'uiaa']);
		expect(systemsFor(all, 'RockClimbing', 'yds')).toEqual(['french', 'uiaa', 'yds']);
		expect(systemsFor(all, 'Golf')).toEqual([]);
	});
});

describe('loadGradeSystems', () => {
	it('asks again after a failure, then only once', async () => {
		const fetch = vi
			.fn()
			.mockResolvedValueOnce(new Response(null, { status: 503 }))
			.mockResolvedValue(new Response(JSON.stringify(all)));
		vi.stubGlobal('fetch', fetch);
		await expect(loadGradeSystems()).rejects.toThrow();
		await loadGradeSystems();
		expect(await loadGradeSystems()).toEqual(all);
		expect(fetch).toHaveBeenCalledTimes(2);
	});
});

describe('the grade in the request', () => {
	const draft = { ...emptyDraft('UTC', 'RockClimbing'), name: 'Slab', gradeSystem: 'french' };

	it('goes with its system', () => {
		const form = draftToFormData({ ...draft, grade: '6a' }, { units: 'metric' });
		expect([form.get('grade'), form.get('grade_system')]).toEqual(['6a', 'french']);
	});

	it('is cleared when editing, and left out when adding', () => {
		expect(draftToFormData(draft, { units: 'metric', clearEmpty: true }).get('grade')).toBe('');
		expect(draftToFormData(draft, { units: 'metric' }).has('grade')).toBe(false);
	});
});
