import type { SvelteSet } from 'svelte/reactivity';

/**
 * Clicking one of many: it is taken or left. With shift held, everything from the last one clicked up
 * to this one goes the same way, as in a file manager.
 */
export function pick(
	chosen: SvelteSet<string> | Set<string>,
	ids: string[],
	id: string,
	from: string | null,
	shift: boolean
) {
	const take = !chosen.has(id);
	const [a, b] = [ids.indexOf(from ?? ''), ids.indexOf(id)];
	const range = shift && a >= 0 ? ids.slice(Math.min(a, b), Math.max(a, b) + 1) : [id];
	for (const item of range) {
		if (take) chosen.add(item);
		else chosen.delete(item);
	}
}
