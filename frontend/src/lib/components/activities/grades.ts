/** The grading systems, read from the API once so there is one list of grades. */
export type GradeSystems = {
	systems: { key: string; label: string; grades: string[] }[];
	by_sport: Record<string, string[]>;
};

let loading: Promise<GradeSystems> | null = null;

export function loadGradeSystems(): Promise<GradeSystems> {
	loading ??= fetch('/api/activities/grade-systems/')
		.then((response) => {
			if (!response.ok) throw new Error(`Grading systems: ${response.status}`);
			return response.json() as Promise<GradeSystems>;
		})
		.catch((error) => {
			// Asked again next time.
			loading = null;
			throw error;
		});
	return loading;
}

/** The systems to offer for a sport, its default first. The one in use is always among them. */
export function systemsFor(all: GradeSystems, sportType: string, current = ''): string[] {
	const keys = all.by_sport[sportType] ?? [];
	return current && !keys.includes(current) ? [...keys, current] : keys;
}
