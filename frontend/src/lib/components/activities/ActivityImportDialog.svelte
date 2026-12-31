<!-- Logs any number of track files, one after another. A file that fails never stops the rest. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import { SPORT_TYPE_CHOICES } from '#lib';
	import { apiErrorCode, apiErrorMessage } from '#lib/api/index.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import OwnPlaceField from '#lib/components/shared/OwnPlaceField.svelte';
	import type { LoggedActivity } from '#lib/types.js';
	import AlertIcon from '~icons/mdi/alert-circle-outline';
	import CheckIcon from '~icons/mdi/check-circle-outline';
	import ClockIcon from '~icons/mdi/clock-outline';
	import DuplicateIcon from '~icons/mdi/content-duplicate';
	import FileUploadIcon from '~icons/mdi/file-upload-outline';
	import LoadingIcon from '~icons/mdi/loading';

	interface Props {
		/** Whether anything was imported. */
		onClose: (imported: boolean) => void;
	}

	let { onClose }: Props = $props();

	const EXTENSIONS = ['.gpx', '.fit', '.tcx', '.kml', '.kmz'];

	type Row = {
		file: File;
		/** `place`: recorded without GPS, so it needs to be told where it was. */
		state: 'waiting' | 'running' | 'done' | 'duplicate' | 'place' | 'failed';
		placeName?: string;
		message?: string;
		activity?: LoggedActivity;
	};

	let rows = $state<Row[]>([]);
	let sportType = $state('');
	let running = $state(false);
	let stopping = $state(false);
	let dragging = $state(false);
	let imported = false;

	const finished = $derived(
		rows.filter((row) => row.state !== 'waiting' && row.state !== 'running').length
	);

	function choose(files: FileList | null | undefined) {
		for (const file of files ?? []) {
			const known = EXTENSIONS.some((extension) => file.name.toLowerCase().endsWith(extension));
			rows.push(
				known
					? { file, state: 'waiting' }
					: { file, state: 'failed', message: $t('activities.import_unsupported') }
			);
		}
		void run();
	}

	async function run() {
		if (running) return;
		running = true;
		stopping = false;
		let next: Row | undefined;
		while (!stopping && (next = rows.find((row) => row.state === 'waiting'))) await send(next);
		running = false;
	}

	async function send(row: Row) {
		row.state = 'running';
		const body = new FormData();
		body.append('file', row.file);
		if (row.placeName?.trim()) body.append('location_name', row.placeName.trim());
		if (sportType) body.append('sport_type', sportType);
		try {
			const response = await fetch('/api/activities/import/', { method: 'POST', body });
			const data = await response.json().catch(() => null);
			if (response.ok) {
				imported = true;
				row.activity = data.activity;
				row.state = 'done';
				row.message = data.created_location
					? $t('activities.import_done_new_place')
					: $t('activities.import_done');
			} else if (apiErrorCode(data) === 'activity.already_imported') {
				row.state = 'duplicate';
				row.message = $t('activities.import_duplicate');
			} else if (apiErrorCode(data) === 'activity.place_required') {
				row.state = 'place';
				row.message = $t('activities.import_no_gps');
			} else {
				row.state = 'failed';
				row.message = apiErrorMessage(data, $t('activities.import_failed'));
			}
		} catch (error) {
			console.error(error);
			row.state = 'failed';
			row.message = $t('activities.import_failed');
		}
	}

	const status = (row: Row) =>
		row.message ??
		(row.state === 'running' ? $t('activities.import_running') : $t('activities.import_waiting'));
</script>

<AppDialog
	title={$t('activities.import_title')}
	subtitle={$t('activities.import_subtitle')}
	icon={FileUploadIcon}
	busy={running}
	onClose={() => onClose(imported)}
>
	<div class="space-y-4">
		<div>
			<label class="field-label" for="import-sport">{$t('activities.import_as')}</label>
			<select
				id="import-sport"
				class="select mt-1 w-full"
				bind:value={sportType}
				disabled={running}
			>
				<option value="">{$t('activities.sport_from_file')}</option>
				{#each SPORT_TYPE_CHOICES as choice (choice.key)}
					<option value={choice.key}>{choice.icon} {choice.label}</option>
				{/each}
			</select>
		</div>

		<label
			class={[
				'flex cursor-pointer flex-col items-center gap-1 rounded-xl border-2 border-dashed px-4 text-center transition-colors focus-within:ring-2 focus-within:ring-primary',
				rows.length > 0 ? 'py-4' : 'py-10',
				dragging
					? 'border-primary bg-primary/10'
					: 'border-base-300 bg-base-200/40 hover:border-primary/60'
			]}
			ondragover={(event) => {
				event.preventDefault();
				dragging = true;
			}}
			ondragleave={() => (dragging = false)}
			ondrop={(event) => {
				event.preventDefault();
				dragging = false;
				choose(event.dataTransfer?.files);
			}}
		>
			<FileUploadIcon class="h-8 w-8 text-primary" />
			<span class="font-semibold">{$t('activities.drop_files')}</span>
			<span class="text-sm text-base-content/70">{$t('activities.drop_files_hint')}</span>
			<span class="text-xs text-base-content/70">GPX · FIT · TCX · KML · KMZ</span>
			<input
				type="file"
				class="sr-only"
				multiple
				accept={EXTENSIONS.join(',')}
				onchange={(event) => {
					choose(event.currentTarget.files);
					event.currentTarget.value = '';
				}}
			/>
		</label>

		{#if rows.length > 0}
			<p class="text-sm text-base-content/70" role="status">
				{$t('activities.import_progress', { values: { done: finished, total: rows.length } })}
			</p>
			<ul class="divide-y divide-base-300 rounded-box border border-base-300">
				{#each rows as row, index (index)}
					<li class="flex items-center gap-3 px-3 py-2">
						{#if row.state === 'done'}<CheckIcon class="h-5 w-5 shrink-0 text-success" />
						{:else if row.state === 'failed' || row.state === 'place'}<AlertIcon
								class="h-5 w-5 shrink-0 text-error"
							/>
						{:else if row.state === 'duplicate'}<DuplicateIcon
								class="h-5 w-5 shrink-0 text-base-content/60"
							/>
						{:else if row.state === 'running'}<LoadingIcon
								class="h-5 w-5 shrink-0 animate-spin text-primary"
							/>
						{:else}<ClockIcon class="h-5 w-5 shrink-0 text-base-content/50" />{/if}
						<div class="min-w-0 flex-1">
							<p class="truncate text-sm font-medium">{row.activity?.name ?? row.file.name}</p>
							<p class="text-xs text-base-content/70">{status(row)}</p>
							{#if row.state === 'place'}
								<form
									class="mt-2 flex items-end gap-2"
									onsubmit={(event) => {
										event.preventDefault();
										row.message = undefined;
										row.state = 'waiting';
										void run();
									}}
								>
									<div class="min-w-0 flex-1">
										<OwnPlaceField
											id="import-place-{index}"
											label={$t('activities.place')}
											required
											bind:name={() => row.placeName ?? '', (value) => (row.placeName = value)}
										/>
									</div>
									<button type="submit" class="btn btn-primary btn-sm">
										{$t('activities.import_here')}
									</button>
								</form>
							{/if}
						</div>
					</li>
				{/each}
			</ul>
		{/if}
	</div>

	{#snippet footer({ close })}
		{#if running}
			<button type="button" class="btn" disabled={stopping} onclick={() => (stopping = true)}>
				{$t('activities.import_stop')}
			</button>
		{:else}
			<button type="button" class="btn btn-primary" onclick={close}>{$t('about.close')}</button>
		{/if}
	{/snippet}
</AppDialog>
