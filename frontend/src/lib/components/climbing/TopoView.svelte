<!-- A photo of a crag with its routes drawn on it. Numbers match the list of routes. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import TopoShape from './TopoShape.svelte';
	import { lineColor, type Line } from './topo.js';

	interface Props {
		src: string;
		lines: Line[];
		/** Route id to its number in the list, from 0. */
		numbers: Map<string, number>;
		names: Map<string, string>;
		/** The route standing out. */
		active?: string | null;
		onPick?: (route: string) => void;
		class?: string;
	}

	let {
		src,
		lines,
		numbers,
		names,
		active = null,
		onPick,
		class: className = ''
	}: Props = $props();

	let width = $state(0);
	let height = $state(0);
</script>

<div class="relative overflow-hidden rounded-lg bg-base-200 {className}">
	<div class="relative" bind:clientWidth={width} bind:clientHeight={height}>
		<img {src} alt="" class="block w-full" />
		<svg class="absolute inset-0 h-full w-full" viewBox="0 0 {width || 1} {height || 1}">
			{#each lines as line (line.route)}
				{@const number = numbers.get(line.route) ?? 0}
				<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
				<g
					role={onPick ? 'button' : undefined}
					tabindex={onPick ? 0 : undefined}
					aria-label={$t('climbing.route_number', {
						values: { number: number + 1, name: names.get(line.route) ?? '' }
					})}
					class={[onPick && 'cursor-pointer', 'outline-none']}
					onclick={() => onPick?.(line.route)}
					onkeydown={(event) => {
						if (event.key === 'Enter' || event.key === ' ') {
							event.preventDefault();
							onPick?.(line.route);
						}
					}}
				>
					<TopoShape
						{line}
						{width}
						{height}
						color={lineColor(number)}
						label={String(number + 1)}
						dim={active !== null && active !== line.route}
						strong={active === line.route}
					/>
				</g>
			{/each}
		</svg>
	</div>
</div>
