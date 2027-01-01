<!--
	Where a track starts and where it finishes. The two signs lean away from each other, so that both
	can be read on a round trip, where they stand on one spot.
-->
<script lang="ts">
	import { Marker } from 'svelte-maplibre';
	import { t } from 'svelte-i18n';
	import FinishIcon from '~icons/mdi/flag-checkered';
	import StartIcon from '~icons/mdi/play';

	interface Props {
		start: [number, number];
		finish: [number, number];
	}

	let { start, finish }: Props = $props();

	const ends = $derived([
		{ key: 'start', at: start, label: $t('track_map.start'), Icon: StartIcon },
		{ key: 'finish', at: finish, label: $t('track_map.finish'), Icon: FinishIcon }
	]);
</script>

{#each ends as { key, at, label, Icon } (key)}
	<!-- Only to look at: a photo below stays within reach. -->
	<Marker
		lngLat={at}
		anchor={key === 'start' ? 'bottom-right' : 'bottom-left'}
		class="pointer-events-none"
	>
		<span
			class={[
				'flex h-7 w-7 items-center justify-center border-2 border-white text-white shadow-md',
				key === 'start'
					? 'rounded-full rounded-br-none bg-green-600'
					: 'rounded-full rounded-bl-none bg-neutral-900'
			]}
			role="img"
			aria-label={label}
			title={label}
			data-testid="track-{key}"
		>
			<Icon class="h-4 w-4" />
		</span>
	</Marker>
{/each}
