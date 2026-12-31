<!-- An ascent or attempt: new, or to change. -->
<script lang="ts">
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { climbingApi, STYLES, type Ascent, type AscentStyle } from '#lib/climbing.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import StarInput from '#lib/components/shared/StarInput.svelte';
	import CheckIcon from '~icons/mdi/check-bold';

	interface Props {
		route: { id: string; name: string; grade?: string };
		ascent?: Ascent;
		/** Climbed before: a first-try style no longer makes sense. */
		triedBefore?: boolean;
		date?: string;
		partner?: string;
		activity?: string | null;
		onSaved: (ascent: Ascent) => void;
		onClose: () => void;
		onDelete?: () => void;
	}

	let {
		route,
		ascent,
		triedBefore = false,
		date,
		partner = '',
		activity = null,
		onSaved,
		onClose,
		onDelete
	}: Props = $props();

	const today = new Date().toLocaleDateString('sv');
	let form = $state(
		untrack(() => ({
			date: ascent?.date ?? date ?? today,
			style: (ascent?.style ?? (triedBefore ? 'redpoint' : 'onsight')) as AscentStyle,
			tries: ascent?.tries ?? null,
			partner: ascent?.partner ?? partner,
			felt_grade: ascent?.felt_grade ?? '',
			rating: ascent?.rating ?? null,
			notes: ascent?.notes ?? ''
		}))
	);
	let saving = $state(false);

	async function save(event: SubmitEvent) {
		event.preventDefault();
		saving = true;
		const saved = ascent
			? await climbingApi<Ascent>('PATCH', `ascents/${ascent.id}/`, form)
			: await climbingApi<Ascent>('POST', 'ascents/', { ...form, route: route.id, activity });
		saving = false;
		if (saved) onSaved(saved);
	}
</script>

<AppDialog
	title={ascent ? $t('climbing.edit_ascent') : $t('climbing.log_ascent')}
	subtitle={[route.name, route.grade].filter(Boolean).join(' · ')}
	icon={CheckIcon}
	busy={saving}
	{onClose}
>
	<form id="ascent-form" class="grid gap-4 sm:grid-cols-2" onsubmit={save}>
		<fieldset class="sm:col-span-2">
			<legend class="field-label">{$t('climbing.how')}</legend>
			<div class="mt-1 grid grid-cols-2 gap-2 sm:grid-cols-3">
				{#each STYLES as style (style)}
					<label
						class={[
							'cursor-pointer rounded-lg border px-3 py-2',
							form.style === style ? 'border-primary bg-primary/10' : 'border-base-300'
						]}
					>
						<input
							type="radio"
							name="style"
							value={style}
							class="sr-only"
							bind:group={form.style}
						/>
						<span class="block font-medium">{$t(`climbing.style_${style}`)}</span>
						<span class="block text-xs text-base-content/70"
							>{$t(`climbing.style_${style}_hint`)}</span
						>
					</label>
				{/each}
			</div>
		</fieldset>
		<div>
			<label class="field-label" for="ascent-date">{$t('adventures.date')}</label>
			<input
				id="ascent-date"
				type="date"
				max={today}
				required
				class="input mt-1 w-full"
				bind:value={form.date}
			/>
		</div>
		<div>
			<label class="field-label" for="ascent-tries">{$t('climbing.tries')}</label>
			<input
				id="ascent-tries"
				type="number"
				min="1"
				class="input mt-1 w-full"
				bind:value={form.tries}
			/>
		</div>
		<div>
			<label class="field-label" for="ascent-partner">{$t('climbing.partner')}</label>
			<input
				id="ascent-partner"
				class="input mt-1 w-full"
				maxlength="200"
				bind:value={form.partner}
			/>
		</div>
		<div>
			<label class="field-label" for="ascent-felt">{$t('climbing.felt_grade')}</label>
			<input
				id="ascent-felt"
				class="input mt-1 w-full"
				maxlength="20"
				placeholder={route.grade}
				bind:value={form.felt_grade}
			/>
		</div>
		<div class="sm:col-span-2">
			<label class="field-label" for="ascent-notes">{$t('adventures.notes')}</label>
			<textarea id="ascent-notes" class="textarea mt-1 w-full" rows="3" bind:value={form.notes}
			></textarea>
		</div>
		<div>
			<span class="field-label">{$t('climbing.enjoyed')}</span>
			<div class="mt-1">
				<StarInput
					label={$t('climbing.enjoyed')}
					value={form.rating}
					onchange={(value) => (form.rating = value)}
				/>
			</div>
		</div>
	</form>

	{#snippet footer({ close })}
		{#if onDelete}
			<button type="button" class="btn btn-ghost me-auto text-error" onclick={onDelete}>
				{$t('adventures.delete')}
			</button>
		{/if}
		<button type="button" class="btn btn-ghost" onclick={close}>{$t('adventures.cancel')}</button>
		<button type="submit" form="ascent-form" class="btn btn-primary" disabled={saving}>
			{$t('climbing.save')}
		</button>
	{/snippet}
</AppDialog>
