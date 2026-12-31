<!-- How hard it was: the scale, then the grade. Only for sports that have grades. -->
<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { addToast } from '#lib/toasts.js';
	import { loadGradeSystems, systemsFor, type GradeSystems } from './grades.js';

	interface Props {
		sportType: string;
		grade: string;
		system: string;
	}

	let { sportType, grade = $bindable(), system = $bindable() }: Props = $props();

	let all = $state.raw<GradeSystems | null>(null);
	const systems = $derived(all ? systemsFor(all, sportType, grade ? system : '') : []);
	/** The scale shown: the one the grade is in, else the sport's default. */
	const shown = $derived(systems.includes(system) ? system : (systems[0] ?? ''));
	const grades = $derived(all?.systems.find((item) => item.key === shown)?.grades ?? []);

	onMount(async () => {
		try {
			all = await loadGradeSystems();
		} catch (error) {
			console.error(error);
			addToast('error', $t('activities.grades_failed'));
		}
	});

	function setSystem(value: string) {
		if (value === shown) return;
		// A grade means nothing in another scale.
		grade = '';
		system = value;
	}

	function setGrade(value: string) {
		grade = value;
		system = shown;
	}
</script>

{#if systems.length > 0}
	<div class="grid grid-cols-2 gap-4 md:col-span-2">
		<div>
			<label class="field-label" for="grade-system">{$t('activities.grade_system')}</label>
			<select
				id="grade-system"
				class="select mt-1 w-full"
				value={shown}
				onchange={(event) => setSystem(event.currentTarget.value)}
			>
				{#each systems as key (key)}
					<option value={key}>{$t(`activities.system_${key}`)}</option>
				{/each}
			</select>
		</div>
		<div>
			<label class="field-label" for="grade">{$t('activities.grade')}</label>
			{#if grades.length > 0}
				<select
					id="grade"
					class="select mt-1 w-full"
					value={grade}
					onchange={(event) => setGrade(event.currentTarget.value)}
				>
					<option value="">{$t('activities.no_grade')}</option>
					{#each grades as item (item)}
						<option value={item}>{item}</option>
					{/each}
				</select>
			{:else}
				<input
					id="grade"
					class="input mt-1 w-full"
					maxlength="20"
					value={grade}
					oninput={(event) => setGrade(event.currentTarget.value)}
				/>
			{/if}
		</div>
	</div>
{/if}
