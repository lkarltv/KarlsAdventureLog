<!--
	Draws routes on a photo. With the pencil, a click adds a point and a drag draws freehand; points and
	markers can be dragged. Everything is told to the page through `onChange`, which saves it.
-->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { Component } from 'svelte';
	import TopoShape from './TopoShape.svelte';
	import {
		inPhoto,
		lineColor,
		MARKER_TYPES,
		simplify,
		type Line,
		type Marker,
		type Position
	} from './topo.js';
	import BoltIcon from '~icons/mdi/circle-medium';
	import AnchorIcon from '~icons/mdi/record-circle-outline';
	import CruxIcon from '~icons/mdi/rhombus';
	import DrawIcon from '~icons/mdi/draw';
	import EraserIcon from '~icons/mdi/eraser';
	import HandIcon from '~icons/mdi/hand-back-right-outline';
	import StartIcon from '~icons/mdi/square-rounded';
	import TopIcon from '~icons/mdi/triangle';
	import UndoIcon from '~icons/mdi/undo';
	import ZoomIn from '~icons/mdi/magnify-plus-outline';
	import ZoomOut from '~icons/mdi/magnify-minus-outline';

	type Tool = 'move' | 'line' | Marker['type'] | 'erase';

	interface Props {
		src: string;
		lines: Line[];
		/** The route being drawn. */
		active: string | null;
		numbers: Map<string, number>;
		onChange: (lines: Line[]) => void;
		onPick: (route: string) => void;
	}

	let { src, lines, active, numbers, onChange, onPick }: Props = $props();

	const TOOLS: { id: Tool; icon: Component<any> }[] = [
		{ id: 'line', icon: DrawIcon },
		{ id: 'bolt', icon: BoltIcon },
		{ id: 'anchor', icon: AnchorIcon },
		{ id: 'start', icon: StartIcon },
		{ id: 'top', icon: TopIcon },
		{ id: 'crux', icon: CruxIcon },
		{ id: 'erase', icon: EraserIcon },
		{ id: 'move', icon: HandIcon }
	];
	const isMarker = (value: Tool): value is Marker['type'] =>
		(MARKER_TYPES as string[]).includes(value);

	let tool = $state<Tool>('line');
	let zoom = $state(1);
	let width = $state(0);
	let height = $state(0);
	let svg: SVGSVGElement | undefined = $state();
	let past = $state.raw<Line[][]>([]);

	/** What the pointer is doing: a stroke, or a point or marker on the move. */
	let stroke = $state.raw<Position[] | null>(null);
	let dragging = $state.raw<{ kind: 'point' | 'marker'; index: number; at: Position } | null>(null);
	/** The mark on the move was just placed: placing and moving it is one step to undo. */
	let placing = false;

	const current = $derived(lines.find((line) => line.route === active) ?? null);
	/** The active line with the change under way. */
	const shown = $derived.by((): Line | null => {
		if (!active) return null;
		const line = current ?? { route: active, points: [], markers: [] };
		if (stroke) return { ...line, points: [...line.points, ...stroke] };
		if (!dragging) return line;
		const { kind, index, at } = dragging;
		return kind === 'point'
			? { ...line, points: line.points.map((point, i) => (i === index ? at : point)) }
			: {
					...line,
					markers: line.markers.map((marker, i) =>
						i === index ? { ...marker, x: at[0], y: at[1] } : marker
					)
				};
	});
	const others = $derived(lines.filter((line) => line.route !== active));

	function commit(line: Line, sameStep = false) {
		if (!sameStep) past = [...past.slice(-49), lines];
		const empty = line.points.length === 0 && line.markers.length === 0;
		const rest = lines.filter((item) => item.route !== line.route);
		onChange(empty ? rest : [...rest, line]);
	}

	function undo() {
		const before = past.at(-1);
		if (!before) return;
		past = past.slice(0, -1);
		onChange(before);
	}

	function at(event: PointerEvent): Position {
		const box = svg!.getBoundingClientRect();
		return inPhoto((event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height);
	}

	/** The point or marker of the active line under the pointer; a finger needs more room than a mouse. */
	function under(position: Position, reach: number): typeof dragging {
		if (!current) return null;
		const away = ([x, y]: Position) =>
			Math.hypot((x - position[0]) * width, (y - position[1]) * height);
		const found = [
			...current.markers.map((marker, index) => ({
				kind: 'marker' as const,
				index,
				at: [marker.x, marker.y] as Position
			})),
			...current.points.map((point, index) => ({ kind: 'point' as const, index, at: point }))
		]
			.map((item) => ({ item, distance: away(item.at) }))
			.filter(({ distance }) => distance <= reach)
			.sort((a, b) => a.distance - b.distance)[0];
		return found?.item ?? null;
	}

	function down(event: PointerEvent) {
		if (tool === 'move' || event.button !== 0 || !active) return;
		event.preventDefault();
		svg!.setPointerCapture(event.pointerId);
		const position = at(event);
		moves = 0;
		const hit = under(position, event.pointerType === 'touch' ? 20 : 10);
		if (tool === 'erase') {
			if (hit && current) erase(hit.kind, hit.index);
			return;
		}
		// The last point is where the line goes on, so the pencil draws from it instead of moving it.
		const goesOn =
			tool === 'line' && hit?.kind === 'point' && hit.index === (current?.points.length ?? 0) - 1;
		if (hit && !goesOn && (hit.kind === 'marker' || tool === 'line')) {
			dragging = hit;
			placing = false;
		} else if (tool === 'line') stroke = [position];
		else if (isMarker(tool)) {
			const line = current ?? { route: active, points: [], markers: [] };
			commit({
				...line,
				markers: [...line.markers, { type: tool, x: position[0], y: position[1] }]
			});
			dragging = { kind: 'marker', index: line.markers.length, at: position };
			placing = true;
		}
	}

	let moves = 0;
	function move(event: PointerEvent) {
		moves++;
		if (dragging) dragging = { ...dragging, at: at(event) };
		else if (stroke) stroke = [...stroke, at(event)];
	}

	function up() {
		if (stroke && shown) {
			const size = { width, height };
			const length = stroke.reduce(
				(sum, [x, y], index) =>
					index === 0
						? 0
						: sum +
							Math.hypot((x - stroke![index - 1][0]) * width, (y - stroke![index - 1][1]) * height),
				0
			);
			// A click that shook a little is still a click.
			const drawn = length < 8 ? [stroke[0]] : simplify(stroke, size);
			const line = current ?? { route: active!, points: [], markers: [] };
			stroke = null;
			commit({ ...line, points: [...line.points, ...drawn] });
		} else if (dragging && shown) {
			const line = shown;
			const moved = moves > 0;
			dragging = null;
			if (moved) commit(line, placing);
		}
	}

	function erase(kind: 'point' | 'marker', index: number) {
		if (!current) return;
		commit(
			kind === 'point'
				? { ...current, points: current.points.filter((_, i) => i !== index) }
				: { ...current, markers: current.markers.filter((_, i) => i !== index) }
		);
	}

	function onKeydown(event: KeyboardEvent) {
		const typing =
			event.target instanceof HTMLElement && event.target.closest('input, textarea, select');
		if (typing || !(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 'z') return;
		event.preventDefault();
		undo();
	}
</script>

<svelte:window onkeydown={onKeydown} />

<div class="space-y-3">
	<div class="flex flex-wrap items-center gap-2">
		<div class="join" role="group" aria-label={$t('climbing.tools')}>
			{#each TOOLS as item (item.id)}
				<button
					type="button"
					class={['btn join-item btn-sm btn-square', tool === item.id && 'btn-primary']}
					aria-pressed={tool === item.id}
					aria-label={$t(`climbing.tool_${item.id}`)}
					title={$t(`climbing.tool_${item.id}`)}
					onclick={() => (tool = item.id)}
				>
					<item.icon class="h-5 w-5" />
				</button>
			{/each}
		</div>
		<button
			type="button"
			class="btn btn-sm btn-square"
			aria-label={$t('climbing.undo')}
			title={$t('climbing.undo')}
			disabled={past.length === 0}
			onclick={undo}
		>
			<UndoIcon class="h-5 w-5" />
		</button>
		<button
			type="button"
			class="btn btn-sm"
			disabled={!current}
			onclick={() => active && commit({ route: active, points: [], markers: [] })}
		>
			{$t('climbing.clear_line')}
		</button>
		<div class="join ms-auto">
			<button
				type="button"
				class="btn join-item btn-sm btn-square"
				aria-label={$t('climbing.zoom_out')}
				disabled={zoom <= 1}
				onclick={() => (zoom = Math.max(1, zoom - 0.5))}
			>
				<ZoomOut class="h-5 w-5" />
			</button>
			<button
				type="button"
				class="btn join-item btn-sm btn-square"
				aria-label={$t('climbing.zoom_in')}
				disabled={zoom >= 4}
				onclick={() => (zoom = Math.min(4, zoom + 0.5))}
			>
				<ZoomIn class="h-5 w-5" />
			</button>
		</div>
	</div>
	<p class="text-sm text-base-content/70">
		{active ? $t(`climbing.tool_${tool}_hint`) : $t('climbing.choose_route')}
	</p>

	<div class="max-h-[80dvh] overflow-auto rounded-lg border border-base-300 bg-base-200">
		<div
			class="relative select-none"
			style:width="{zoom * 100}%"
			bind:clientWidth={width}
			bind:clientHeight={height}
		>
			<img {src} alt="" class="block w-full" draggable="false" />
			<svg
				bind:this={svg}
				role="img"
				aria-label={$t('climbing.drawing')}
				viewBox="0 0 {width || 1} {height || 1}"
				class={[
					'absolute inset-0 h-full w-full',
					tool === 'move' || !active ? 'cursor-grab' : 'cursor-crosshair touch-none'
				]}
				onpointerdown={down}
				onpointermove={move}
				onpointerup={up}
				onpointercancel={() => (stroke = dragging = null)}
			>
				{#each others as line (line.route)}
					{@const number = numbers.get(line.route) ?? 0}
					<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
					<g onclick={() => tool === 'move' && onPick(line.route)}>
						<TopoShape
							{line}
							{width}
							{height}
							color={lineColor(number)}
							label={String(number + 1)}
							dim={active !== null}
						/>
					</g>
				{/each}
				{#if shown}
					{@const number = numbers.get(shown.route) ?? 0}
					<TopoShape
						line={shown}
						{width}
						{height}
						color={lineColor(number)}
						label={String(number + 1)}
						strong
					/>
					{#if tool === 'line' || tool === 'erase'}
						{#each shown.points as [x, y], index (index)}
							<circle
								cx={x * width}
								cy={y * height}
								r="5"
								fill="white"
								stroke="black"
								stroke-width="1.5"
							/>
						{/each}
					{/if}
				{/if}
			</svg>
		</div>
	</div>
</div>
