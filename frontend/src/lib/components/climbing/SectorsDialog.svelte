<!-- The sectors of a crag: add, rename, delete. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import { climbingApi, type Sector } from '#lib/climbing.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import DeleteIcon from '~icons/mdi/delete-outline';
	import SectorIcon from '~icons/mdi/view-split-vertical';

	interface Props {
		crag: string;
		sectors: Sector[];
		onChanged: () => void;
		onClose: () => void;
	}

	let { crag, sectors, onChanged, onClose }: Props = $props();

	let name = $state('');
	let busy = $state(false);

	async function run(method: 'POST' | 'PATCH' | 'DELETE', path: string, body?: unknown) {
		busy = true;
		const done = await climbingApi(method, `sectors/${path}`, body);
		busy = false;
		if (done) onChanged();
		return Boolean(done);
	}

	async function add(event: SubmitEvent) {
		event.preventDefault();
		if (name.trim() && (await run('POST', '', { crag, name: name.trim() }))) name = '';
	}
</script>

<AppDialog title={$t('climbing.sectors')} icon={SectorIcon} {onClose}>
	<ul class="space-y-2">
		{#each sectors as sector (sector.id)}
			<li class="flex items-center gap-2">
				<input
					class="input input-sm flex-1"
					aria-label={$t('climbing.sector')}
					maxlength="200"
					value={sector.name}
					onchange={(event) => {
						const next = event.currentTarget.value.trim();
						if (next) void run('PATCH', `${sector.id}/`, { name: next });
						else event.currentTarget.value = sector.name;
					}}
				/>
				<button
					type="button"
					class="btn btn-square btn-ghost btn-sm text-error"
					aria-label={$t('climbing.delete_sector', { values: { name: sector.name } })}
					title={$t('climbing.delete_sector_hint')}
					disabled={busy}
					onclick={() => run('DELETE', `${sector.id}/`)}
				>
					<DeleteIcon class="h-5 w-5" />
				</button>
			</li>
		{/each}
	</ul>
	<form class="mt-4 flex gap-2" onsubmit={add}>
		<input
			class="input input-sm flex-1"
			maxlength="200"
			placeholder={$t('climbing.new_sector')}
			aria-label={$t('climbing.new_sector')}
			bind:value={name}
		/>
		<button type="submit" class="btn btn-primary btn-sm" disabled={busy || !name.trim()}>
			{$t('climbing.add')}
		</button>
	</form>
</AppDialog>
