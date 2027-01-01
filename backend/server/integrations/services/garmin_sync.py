"""Bringing the activities of Garmin Connect in, each of them once."""

import logging
import re
import time
from datetime import timedelta

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import Q
from django.utils import timezone

from adventures.services.activities.sports import DEFAULT_SPORT, normalize_sport_type
from adventures.services.activity_import import import_activity
from adventures.utils.sports_types import SPORT_CATEGORIES
from core.errors import ServiceError
from integrations.models import GarminActivity, GarminIntegration
from integrations.services.garmin import GARMIN
from integrations.services.garmin_connect import GarminConnect, started

logger = logging.getLogger(__name__)

# A sync that has not shown a sign of life for this long died with its worker.
DEAD_AFTER = timedelta(minutes=10)
# What ends a whole sync rather than one activity: no room left for anything.
_FULL = 413

Outcome = GarminActivity.Outcome


def is_running(integration, now=None):
    return bool(integration.syncing_at) and integration.syncing_at > (now or timezone.now()) - DEAD_AFTER


def claim(integration):
    """Mark the sync as running; False when one is already."""
    now = timezone.now()
    return bool(
        GarminIntegration.objects.filter(pk=integration.pk)
        .filter(Q(syncing_at=None) | Q(syncing_at__lte=now - DEAD_AFTER))
        .update(syncing_at=now, waiting=0)
    )


def sport_of(item):
    kind = item.get('activityType')
    key = str(kind.get('typeKey') or '') if isinstance(kind, dict) else ''
    return normalize_sport_type(key, key.removesuffix('_ws'))


def sync(integration):
    """Bring in what is new. Runs on a claimed ``integration`` and leaves how it went on it."""
    imported, error = 0, None
    try:
        imported = _bring_in(integration)
    except _Stopped as stopped:
        imported, error = stopped.imported, stopped.error
    except ServiceError as problem:
        error = problem
    except Exception:
        logger.exception('Garmin sync of user %s failed', integration.user_id)
        error = ServiceError('The sync failed. It tries again in an hour.', code='server_error')
    GarminIntegration.objects.filter(pk=integration.pk).update(
        syncing_at=None, waiting=0, last_synced_at=timezone.now(), last_imported=imported,
        last_error=error.message if error else '', last_error_code=error.code if error else '',
    )


class _Stopped(Exception):
    def __init__(self, error, imported):
        self.error, self.imported = error, imported


def _bring_in(integration):
    user, garmin = integration.user, GarminConnect(integration.api_key)
    wanted = {sport for group in integration.sports for sport in SPORT_CATEGORIES.get(group, ())}
    known = set(GarminActivity.objects.filter(user=user).values_list('garmin_id', flat=True))
    new = {}
    for item in garmin.activities(integration.sync_from):
        garmin_id = item.get('activityId')
        # The legs of a multisport day come by themselves too; the day as a whole holds them all.
        if isinstance(garmin_id, int) and garmin_id not in known and not item.get('parentId') and sport_of(item) in wanted:
            new[garmin_id] = item

    imported = 0
    # The oldest first: then places and visits are made in the order they happened.
    for done, garmin_id in enumerate(reversed(list(new))):
        alive = GarminIntegration.objects.filter(pk=integration.pk).update(
            syncing_at=timezone.now(), waiting=len(new) - done,
        )
        if not alive:  # Disconnected meanwhile.
            break
        if done:
            time.sleep(settings.GARMIN_PAUSE)
        try:
            imported += _bring_in_one(user, garmin, garmin_id, new[garmin_id])
        except ServiceError as problem:
            raise _Stopped(problem, imported) from problem
    return imported


def _file_name(name, original):
    ending = original[original.rindex('.'):].lower()
    return (re.sub(r'[^\w \-]+', ' ', name).strip()[:80] or 'garmin') + ending


def _bring_in_one(user, garmin, garmin_id, item):
    """One activity. Raises only what would stop the next one as well."""
    name = str(item.get('activityName') or '').strip()[:200]
    row = GarminActivity(user=user, garmin_id=garmin_id, name=name, start_date=started(item))
    found = garmin.original_file(garmin_id)
    if found is None:
        row.outcome, row.message = Outcome.FAILED, 'Garmin Connect has no recording of it.'
    else:
        sport = sport_of(item)
        given = {'name': name, 'external_service_id': str(garmin_id), 'source_attribution': GARMIN}
        if sport != DEFAULT_SPORT:
            # The file holds what the watch was set to; this is what the user corrected it to.
            given['sport_type'] = sport
        try:
            # A new place where nobody knows the area is called after its file.
            made = import_activity(user, SimpleUploadedFile(_file_name(name, found[0]), found[1]), given=given)
            row.outcome, row.activity = Outcome.IMPORTED, made.activity
        except ServiceError as problem:
            if problem.status == _FULL:
                raise
            row.message = problem.message
            row.outcome = {
                'activity.already_imported': Outcome.ALREADY_HERE, 'activity.place_required': Outcome.NO_GPS,
            }.get(problem.code, Outcome.FAILED)
            if row.outcome == Outcome.ALREADY_HERE:
                row.activity_id = problem.extra['activity']
        except Exception:
            # One odd recording must not keep the others out.
            logger.exception('Garmin activity %s could not be imported', garmin_id)
            row.outcome, row.message = Outcome.FAILED, 'This recording could not be read.'
    row.save()
    return row.outcome == Outcome.IMPORTED
