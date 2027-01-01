"""Background work of the integrations. Imported by the worker."""

from django.conf import settings
from procrastinate.contrib.django import app


def start_garmin_sync(integration):
    """Queue a sync unless one is running. The lock keeps two of one account apart, whatever happens."""
    from integrations.services.garmin_sync import claim

    if not claim(integration):
        return
    job = {'integration_id': str(integration.pk)}
    if settings.JOBS_RUN_INLINE:
        garmin_sync(**job)
    else:
        garmin_sync.configure(lock=f'garmin:{integration.pk}').defer(**job)


@app.periodic(cron='23 * * * *')
@app.task(name='integrations.garmin_sync_all', queueing_lock='integrations.garmin_sync_all')
def garmin_sync_all(timestamp):
    """Hourly: queue a sync for everyone who wants one. A refused key waits for its owner."""
    from integrations.models import GarminIntegration

    for integration in GarminIntegration.objects.filter(auto_sync=True, user__is_active=True).exclude(
        last_error_code='garmin.key_refused'
    ):
        start_garmin_sync(integration)


@app.task(name='integrations.garmin_sync', queue='heavy')
def garmin_sync(integration_id):
    """Bring in the new activities of one Garmin account, which the caller has claimed."""
    from integrations.models import GarminIntegration
    from integrations.services.garmin_sync import sync

    integration = GarminIntegration.objects.select_related('user').filter(pk=integration_id).first()
    if integration is not None:
        sync(integration)
