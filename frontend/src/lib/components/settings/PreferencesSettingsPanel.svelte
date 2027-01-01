<!-- Units, formats, looks and emails. Each choice is saved when it is made. -->
<script lang="ts">
	import { locale, locales, t } from 'svelte-i18n';
	import { getBasemapOptions, themes } from '#lib';
	import { appearance, setLanguage, setTheme, SYSTEM } from '#lib/appearance.svelte.js';
	import {
		DATE_FORMAT_OPTIONS,
		formatDateFormatPreview,
		normalizeDateFormat,
		type DateFormatPreference
	} from '#lib/dateFormat.js';
	import { languageNames } from '#lib/i18n-locales.js';
	import { CURRENCY_OPTIONS, currencyName } from '#lib/money.js';
	import type { User } from '#lib/types.js';
	import SettingRow from './SettingRow.svelte';
	import SettingsCard from './SettingsCard.svelte';
	import TrackIcon from '~icons/mdi/map-marker-path';
	import Email from '~icons/mdi/email-outline';
	import Palette from '~icons/mdi/palette';
	import Ruler from '~icons/mdi/ruler';

	interface Props {
		user: User;
		/** Saves at once; what is shown goes back when that fails. */
		onSave: (changes: Partial<User>) => void;
	}

	let { user, onSave }: Props = $props();
	let usaFlash = $state(false);
	// Follows the slider while it is held; saved when it is let go.
	let photoSize = $derived(user.track_photo_size);

	const dateFormatLabels: Record<DateFormatPreference, string> = {
		locale: 'settings.date_format_locale',
		mdy: 'settings.date_format_mdy',
		dmy: 'settings.date_format_dmy',
		ymd: 'settings.date_format_ymd'
	};

	const basemaps = getBasemapOptions();
	const defaultBasemap = basemaps.find((option) => option.value === 'default');
	const basemapGroups = [
		'Standard',
		'3D Terrain',
		'Satellite',
		'Topographic',
		'Clean',
		'Specialized'
	]
		.map((category) => ({
			category,
			options: basemaps.filter((option) => option.category === category)
		}))
		.filter((group) => group.options.length > 0);

	function setImperial(on: boolean) {
		onSave({ measurement_system: on ? 'imperial' : 'metric' });
		// Replay the animation each time imperial is switched on.
		usaFlash = false;
		if (on) requestAnimationFrame(() => (usaFlash = true));
	}
</script>

<div class="space-y-4 sm:space-y-6">
	<SettingsCard icon={Ruler} title={$t('settings.units_and_formats')}>
		<div class="divide-y divide-base-300">
			<div class="pb-4">
				<div
					class="rounded-xl"
					class:usa-flash={usaFlash}
					onanimationend={() => (usaFlash = false)}
				>
					<SettingRow
						inline
						for="measurement_system"
						label={$t('settings.use_imperial')}
						hint={$t('settings.use_imperial_desc')}
					>
						<input
							id="measurement_system"
							type="checkbox"
							class="toggle toggle-primary"
							aria-describedby="measurement_system-hint"
							checked={user.measurement_system === 'imperial'}
							onchange={(e) => setImperial(e.currentTarget.checked)}
						/>
					</SettingRow>
				</div>
			</div>
			<SettingRow
				for="date_format"
				label={$t('settings.preferred_date_format')}
				hint={$t('settings.preferred_date_format_desc')}
			>
				<select
					id="date_format"
					class="select w-full"
					value={normalizeDateFormat(user.date_format)}
					onchange={(e) => onSave({ date_format: normalizeDateFormat(e.currentTarget.value) })}
				>
					{#each DATE_FORMAT_OPTIONS as option (option)}
						<option value={option}>
							{$t(dateFormatLabels[option])} ({formatDateFormatPreview(option)})
						</option>
					{/each}
				</select>
			</SettingRow>
			<SettingRow
				for="default_currency"
				label={$t('settings.preferred_currency')}
				hint={$t('settings.preferred_currency_desc')}
			>
				<select
					id="default_currency"
					class="select w-full"
					value={user.default_currency}
					onchange={(e) => onSave({ default_currency: e.currentTarget.value })}
				>
					{#each CURRENCY_OPTIONS as code (code)}
						<option value={code}>{code} - {currencyName(code, $locale)}</option>
					{/each}
				</select>
			</SettingRow>
		</div>
	</SettingsCard>

	<SettingsCard icon={Palette} title={$t('settings.appearance')}>
		<div class="divide-y divide-base-300">
			<SettingRow for="theme" label={$t('navbar.theme_selection')}>
				<select
					id="theme"
					class="select w-full"
					value={appearance.theme}
					onchange={(e) => setTheme(e.currentTarget.value)}
				>
					<option value={SYSTEM}>{$t('navbar.themes.system')}</option>
					{#each themes as option (option.name)}
						<option value={option.name}>{$t(`navbar.themes.${option.name}`)}</option>
					{/each}
				</select>
			</SettingRow>
			<SettingRow for="language" label={$t('navbar.language_selection')}>
				<select
					id="language"
					class="select w-full"
					value={$locale}
					onchange={(e) => setLanguage(e.currentTarget.value)}
				>
					{#each $locales as code (code)}
						<option value={code}>{languageNames[code] ?? code}</option>
					{/each}
				</select>
			</SettingRow>
			<SettingRow
				for="map_style"
				label={$t('settings.default_map_style')}
				hint={$t('settings.map_style_desc')}
			>
				<select
					id="map_style"
					class="select w-full"
					value={user.map_style}
					onchange={(e) => onSave({ map_style: e.currentTarget.value })}
				>
					{#if !basemaps.some((option) => option.value === user.map_style)}
						<option value={user.map_style} hidden>
							{defaultBasemap?.label}
						</option>
					{/if}
					{#each basemapGroups as group (group.category)}
						<optgroup label={group.category}>
							{#each group.options as option (option.value)}
								<option value={option.value}>{option.label}</option>
							{/each}
						</optgroup>
					{/each}
				</select>
			</SettingRow>
		</div>
	</SettingsCard>

	<SettingsCard icon={TrackIcon} title={$t('settings.tracks')}>
		<div class="divide-y divide-base-300">
			<SettingRow
				for="track_photo_size"
				label={$t('settings.track_photo_size')}
				hint={$t('settings.track_photo_size_desc')}
			>
				<div class="flex items-center gap-3">
					<input
						id="track_photo_size"
						type="range"
						class="range range-primary range-sm min-w-0 flex-1"
						min="100"
						max="500"
						step="25"
						aria-describedby="track_photo_size-hint"
						bind:value={photoSize}
						onchange={() => onSave({ track_photo_size: photoSize })}
					/>
					<output for="track_photo_size" class="w-12 text-end text-sm tabular-nums">
						{photoSize}%
					</output>
				</div>
			</SettingRow>
			<SettingRow
				for="max_heart_rate"
				label={$t('settings.max_heart_rate')}
				hint={$t('settings.max_heart_rate_desc')}
			>
				<label class="input w-full">
					<input
						id="max_heart_rate"
						type="number"
						min="100"
						max="240"
						inputmode="numeric"
						placeholder={$t('settings.max_heart_rate_auto')}
						aria-describedby="max_heart_rate-hint"
						value={user.max_heart_rate}
						onchange={(e) => {
							if (e.currentTarget.reportValidity())
								onSave({ max_heart_rate: e.currentTarget.valueAsNumber || null });
						}}
					/>
					<span class="label">bpm</span>
				</label>
			</SettingRow>
		</div>
	</SettingsCard>

	<SettingsCard icon={Email} title={$t('settings.emails')}>
		<div>
			<SettingRow
				inline
				for="trip_emails"
				label={$t('settings.trip_emails')}
				hint={$t('settings.trip_emails_desc')}
			>
				<input
					id="trip_emails"
					type="checkbox"
					class="toggle toggle-primary"
					aria-describedby="trip_emails-hint"
					checked={user.email_trip_notifications ?? true}
					onchange={(e) => onSave({ email_trip_notifications: e.currentTarget.checked })}
				/>
			</SettingRow>
		</div>
	</SettingsCard>
</div>

<style>
	@property --usa-angle {
		syntax: '<angle>';
		inherits: false;
		initial-value: 0deg;
	}

	/* A red, white and blue light that circles the box's border once when imperial is switched on. */
	.usa-flash {
		position: relative;
	}

	.usa-flash::before {
		content: '';
		position: absolute;
		inset: -0.5rem;
		border-radius: inherit;
		padding: 3px;
		pointer-events: none;
		background: conic-gradient(
			from var(--usa-angle),
			transparent 0deg,
			#e5484d 40deg,
			#ffffff 80deg,
			#3e63dd 120deg,
			transparent 160deg
		);
		-webkit-mask:
			linear-gradient(#000 0 0) content-box,
			linear-gradient(#000 0 0);
		-webkit-mask-composite: xor;
		mask:
			linear-gradient(#000 0 0) content-box,
			linear-gradient(#000 0 0);
		mask-composite: exclude;
		animation: usa-spin 1.3s ease-in-out;
	}

	@keyframes usa-spin {
		from {
			--usa-angle: 0deg;
			opacity: 1;
		}
		85% {
			opacity: 1;
		}
		to {
			--usa-angle: 360deg;
			opacity: 0;
		}
	}

	@media (prefers-reduced-motion: reduce) {
		.usa-flash::before {
			animation: none;
			display: none;
		}
	}
</style>
