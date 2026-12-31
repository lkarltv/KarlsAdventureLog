<!-- On a still picture: this one plays. -->
<script lang="ts">
	import PlayIcon from '~icons/mdi/play';

	let { small = false }: { small?: boolean } = $props();
</script>

<span
	class="pointer-events-none absolute inset-0 flex items-center justify-center"
	aria-hidden="true"
>
	<span class={['rounded-full bg-black/60 text-white', small ? 'p-0.5' : 'p-2']}>
		<PlayIcon class={small ? 'h-4 w-4' : 'h-6 w-6'} />
	</span>
</span>
