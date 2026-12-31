<!-- One route on a topo, inside an <svg> of the photo's size: its line, its number and its markers. -->
<script lang="ts">
	import { smoothPath, type Line } from './topo.js';

	interface Props {
		line: Line;
		width: number;
		height: number;
		color: string;
		label: string;
		dim?: boolean;
		strong?: boolean;
	}

	let { line, width, height, color, label, dim = false, strong = false }: Props = $props();

	const path = $derived(smoothPath(line.points, { width, height }));
	const foot = $derived(line.points[0]);
</script>

<g opacity={dim ? 0.35 : 1} fill="none" stroke-linecap="round" stroke-linejoin="round">
	{#if line.points.length > 1}
		<!-- Wide and unseen: easier to hit. -->
		<path d={path} stroke="transparent" stroke-width="22" />
		<path d={path} stroke="rgb(0 0 0 / 0.65)" stroke-width={strong ? 8 : 5.5} />
		<path d={path} stroke={color} stroke-width={strong ? 4.5 : 2.75} />
	{/if}
	{#each line.markers as marker, index (index)}
		{@const x = marker.x * width}
		{@const y = marker.y * height}
		<g stroke="rgb(0 0 0 / 0.75)" stroke-width="1.5" fill={color}>
			{#if marker.type === 'bolt'}
				<circle cx={x} cy={y} r="4" />
			{:else if marker.type === 'anchor'}
				<circle cx={x} cy={y} r="8" fill="rgb(0 0 0 / 0.55)" stroke={color} stroke-width="2.5" />
				<circle cx={x} cy={y} r="2.5" stroke="none" />
			{:else if marker.type === 'start'}
				<rect x={x - 6} y={y - 6} width="12" height="12" rx="2" />
			{:else if marker.type === 'top'}
				<path d="M{x} {y - 9}L{x + 8} {y + 6}L{x - 8} {y + 6}Z" />
			{:else}
				<path d="M{x} {y - 8}L{x + 8} {y}L{x} {y + 8}L{x - 8} {y}Z" />
				<path d="M{x} {y - 4}V{y + 1}M{x} {y + 4}V{y + 4}" stroke="black" stroke-width="2" />
			{/if}
		</g>
	{/each}
	{#if foot}
		{@const x = Math.min(Math.max(foot[0] * width, 13), width - 13)}
		{@const y = Math.min(Math.max(foot[1] * height + 14, 13), height - 13)}
		<circle cx={x} cy={y} r="11" fill={color} stroke="rgb(0 0 0 / 0.75)" stroke-width="1.5" />
		<text
			{x}
			{y}
			fill="black"
			font-size="12"
			font-weight="700"
			text-anchor="middle"
			dominant-baseline="central">{label}</text
		>
	{/if}
</g>
