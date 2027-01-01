import { expect, it } from 'vitest';
import { pick } from './selection.js';

it('takes one, leaves one, and with shift everything between', () => {
	const ids = ['a', 'b', 'c', 'd'];
	const chosen = new Set<string>();
	pick(chosen, ids, 'd', null, true);
	expect([...chosen]).toEqual(['d']);
	pick(chosen, ids, 'b', 'd', true);
	expect([...chosen].sort()).toEqual(['b', 'c', 'd']);
	pick(chosen, ids, 'c', 'b', false);
	expect([...chosen].sort()).toEqual(['b', 'd']);
	pick(chosen, ids, 'd', 'c', true);
	expect([...chosen]).toEqual(['b']);
});
