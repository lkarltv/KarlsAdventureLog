<!--
	A small window over its parent (which has to be positioned): moved by its bar, resized by its
	corner. It remembers both, and always stays inside.
-->
<script lang="ts">
	import { onMount, type Snippet } from 'svelte';
	import { t } from 'svelte-i18n';
	import { wheelSteps } from '#lib/wheelSteps.js';
	import Close from '~icons/mdi/close';
	import ResizeIcon from '~icons/mdi/resize-bottom-right';

	interface Props {
		title: string;
		/** Under which name this browser remembers the place and size. */
		remember: string;
		/** Buttons before the one that closes it. */
		actions?: Snippet;
		children: Snippet;
		onClose: () => void;
		/** One further or back: the arrow keys and the wheel, while the pointer is over the window. */
		onStep?: (by: 1 | -1) => void;
	}

	let { title, remember, actions, children, onClose, onStep }: Props = $props();

	const LEAST = { width: 220, height: 180 };
	const GAP = 12;
	let room = $state({ width: 0, height: 0 });
	let wanted = $state({ left: GAP, top: Infinity, width: 480, height: 400 });

	// What was wanted may not fit the screen of today.
	const width = $derived(Math.max(LEAST.width, Math.min(wanted.width, room.width - 2 * GAP)));
	const height = $derived(Math.max(LEAST.height, Math.min(wanted.height, room.height - 2 * GAP)));
	const left = $derived(Math.max(0, Math.min(wanted.left, room.width - width - GAP)));
	const top = $derived(Math.max(0, Math.min(wanted.top, room.height - height - GAP)));

	onMount(() => {
		try {
			const saved = JSON.parse(localStorage.getItem(remember) ?? 'null');
			if (['left', 'top', 'width', 'height'].every((name) => Number.isFinite(saved?.[name])))
				wanted = saved;
		} catch {
			// Then it opens where it does the first time.
		}
	});

	function save() {
		wanted = { left, top, width, height };
		try {
			localStorage.setItem(remember, JSON.stringify(wanted));
		} catch {
			// It is only forgotten.
		}
	}

	type Box = { left: number; top: number; width: number; height: number };
	/** Follows the pointer from here on; `change` says what its way does to the window. */
	function drag(event: PointerEvent, change: (from: Box, x: number, y: number) => Partial<Box>) {
		if (event.button !== 0) return;
		const handle = event.currentTarget as HTMLElement;
		const from = { left, top, width, height };
		const start = { x: event.clientX, y: event.clientY };
		handle.setPointerCapture(event.pointerId);
		const move = (next: PointerEvent) =>
			(wanted = { ...from, ...change(from, next.clientX - start.x, next.clientY - start.y) });
		const stop = () => {
			handle.removeEventListener('pointermove', move);
			save();
		};
		handle.addEventListener('pointermove', move);
		handle.addEventListener('lostpointercapture', stop, { once: true });
	}

	const grow = (from: Box, x: number, y: number) => ({
		width: Math.max(LEAST.width, Math.min(from.width + x, room.width - from.left - GAP)),
		height: Math.max(LEAST.height, Math.min(from.height + y, room.height - from.top - GAP))
	});

	let over = $state(false);
	const STEPS: Record<string, 1 | -1> = {
		ArrowRight: 1,
		ArrowDown: 1,
		ArrowLeft: -1,
		ArrowUp: -1
	};
	function stepByKey(event: KeyboardEvent) {
		const by = STEPS[event.key];
		if (!over || !onStep || !by) return;
		if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
		// Whatever has the focus, such as the map or a video, would move as well.
		event.preventDefault();
		event.stopPropagation();
		onStep(by);
	}

	const turned = wheelSteps();
	function stepByWheel(event: WheelEvent) {
		// With Ctrl it is the browser's zoom.
		if (!onStep || event.ctrlKey) return;
		event.preventDefault();
		const by = turned(event);
		if (by) onStep(by);
	}

	function resizeByKey(event: KeyboardEvent) {
		const way = { ArrowRight: [20, 0], ArrowLeft: [-20, 0], ArrowDown: [0, 20], ArrowUp: [0, -20] }[
			event.key
		];
		if (!way) return;
		event.preventDefault();
		const from = { left, top, width, height };
		wanted = { ...from, ...grow(from, way[0], way[1]) };
		save();
	}
</script>

<svelte:window onkeydowncapture={stepByKey} />

<div
	class="pointer-events-none absolute inset-0"
	bind:clientWidth={room.width}
	bind:clientHeight={room.height}
>
	{#if room.width > 0}
		<section
			class="pointer-events-auto absolute flex flex-col overflow-hidden rounded-xl border border-base-300 bg-base-100 shadow-xl"
			style:left="{left}px"
			style:top="{top}px"
			style:width="{width}px"
			style:height="{height}px"
			aria-label={title}
			onpointerenter={() => (over = true)}
			onpointerleave={() => (over = false)}
			onwheel={stepByWheel}
		>
			<div class="flex shrink-0 items-center gap-1 ps-3 pe-1">
				<div
					class="min-w-0 flex-1 cursor-move touch-none select-none truncate py-2.5 text-sm font-semibold"
					role="presentation"
					onpointerdown={(event) =>
						drag(event, (from, x, y) => ({
							left: Math.max(0, Math.min(from.left + x, room.width - from.width)),
							top: Math.max(0, Math.min(from.top + y, room.height - from.height))
						}))}
				>
					{title}
				</div>
				{@render actions?.()}
				<button
					type="button"
					class="btn btn-square btn-ghost btn-sm"
					aria-label={$t('about.close')}
					title={$t('about.close')}
					onclick={onClose}
				>
					<Close class="h-5 w-5" />
				</button>
			</div>
			<div class="relative min-h-0 flex-1">{@render children()}</div>
			<button
				type="button"
				class="absolute bottom-0 right-0 z-10 grid h-7 w-7 cursor-nwse-resize touch-none place-items-center rounded-tl-lg bg-base-100/80 text-base-content/70"
				aria-label={$t('track_map.resize')}
				title={$t('track_map.resize')}
				onpointerdown={(event) => drag(event, grow)}
				onkeydown={resizeByKey}
			>
				<ResizeIcon class="h-4 w-4" />
			</button>
		</section>
	{/if}
</div>
