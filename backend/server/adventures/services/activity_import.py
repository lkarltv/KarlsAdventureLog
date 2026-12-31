"""
Logging an outing from its track file alone: the place and the visit are found, or made.

An activity needs a visit, and a visit a place. Someone importing a folder of recordings should not
have to make those by hand, so the place is one of theirs next to where the track starts (or a new
one there), and the visit is theirs to that place on that day (or a new one).
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from datetime import timedelta

from django.contrib.gis.geos import Polygon
from django.db import transaction

from adventures.models import Activity, Location, Visit
from adventures.services import travelers
from adventures.services.activities import prepare_activity_file
from adventures.services.day_plan.dates import visit_local_dates
from adventures.services.geocoding.reverse import reverse_geocode
from adventures.services.locations.matching import NEAR_METERS
from adventures.services.media_quota import get_uploaded_file_size, media_storage_room
from adventures.services.visited import ensure_not_in_future
from adventures.utils.grades import default_system, normalize_grade
from adventures.utils.sports_types import SPORT_TYPE_CHOICES
from core.errors import ServiceError
from core.geo import distance_km, make_point

logger = logging.getLogger(__name__)

# A watch's FIT file and the GPX exported from it can start some seconds apart.
SAME_RECORDING = timedelta(seconds=60)
_SPORT_LABELS = dict(SPORT_TYPE_CHOICES)
_NAME_LENGTH = 200


class ActivityImportError(ServiceError):
    """A track that is readable but cannot be logged by itself."""


@dataclass
class ImportedActivity:
    activity: Activity
    location: Location
    created_location: bool
    created_visit: bool


def import_activity(user, upload, *, location=None, timezone_name=None, given=None) -> ImportedActivity:
    """
    Log ``upload`` as an activity of ``user``.

    ``location`` is one of the user's places, when they chose it. ``given`` holds activity fields
    that win over the file's. A recording they already have is refused with ``activity.already_imported``.
    """
    fields = dict(given or {})
    grade, grade_system = fields.pop('grade', ''), fields.pop('grade_system', '')
    fields['gpx_file'] = upload
    analysis = prepare_activity_file(fields, upload)
    # The sport may come from the file, and it decides how a bare grade is read.
    _apply_grade(fields, grade, grade_system)

    start = fields.get('start_date')
    if start is None:
        raise ActivityImportError(
            'This file does not say when it was recorded. Send a start date, or add it from the place it belongs to.',
            code='activity.date_required',
        )
    ensure_not_in_future(start, timezone_name, end=None)
    _refuse_duplicate(user, start)

    lat, lon = fields.pop('start_lat'), fields.pop('start_lng')
    fields['start_point'] = make_point(lon, lat)
    fields['end_point'] = make_point(fields.pop('end_lng'), fields.pop('end_lat'))
    place = location or nearest_place(user, lat, lon)
    # The outside lookup happens before anything is locked or saved.
    place_name = place.name if place else (_area_name(user, lat, lon) or _file_title(upload.name))
    fields['name'] = (fields.get('name') or f"{_SPORT_LABELS[fields['sport_type']]}, {place_name}")[:_NAME_LENGTH]
    if timezone_name:
        fields['timezone'] = timezone_name

    with transaction.atomic(), media_storage_room(user, get_uploaded_file_size(fields['gpx_file'])):
        # The storage lock is held now, so two uploads of one recording cannot both get past this.
        _refuse_duplicate(user, start)
        created_location = place is None
        if created_location:
            new_name = (analysis.values.get('name') or place_name)[:_NAME_LENGTH]
            place = Location(user=user, created_by=user, name=new_name, coordinates=make_point(lon, lat))
            place.save()
        end = start + fields['elapsed_time'] if fields.get('elapsed_time') else None
        visit, created_visit = _visit_for(user, place, start, end, timezone_name)
        activity = Activity.objects.create(user=user, visit=visit, **fields)
    return ImportedActivity(activity, place, created_location, created_visit)


def _apply_grade(fields, grade, system):
    if not grade:
        return
    system = system or default_system(fields['sport_type'])
    written = normalize_grade(system, grade)
    if written is None:
        raise ActivityImportError(f'{grade} is not a grade of this system ({system}).', code='activity.invalid_grade')
    fields.update(grade=written, grade_system=system)


def _refuse_duplicate(user, start):
    existing = Activity.objects.filter(
        user=user, start_date__range=(start - SAME_RECORDING, start + SAME_RECORDING)
    ).first()
    if existing is not None:
        raise ActivityImportError(
            f'You already have this recording: {existing.name}.',
            code='activity.already_imported', status=409, extra={'activity': str(existing.pk)},
        )


def nearest_place(user, lat, lon):
    """The user's own place closest to a point, within ``NEAR_METERS``; None when there is none."""
    # A box wide enough at any latitude people hike at, then real distances.
    pad_lat, pad_lon = 0.002, 0.02
    box = Polygon.from_bbox((lon - pad_lon, lat - pad_lat, lon + pad_lon, lat + pad_lat))
    box.srid = 4326
    near = [
        (distance_km(lat, lon, place.coordinates.y, place.coordinates.x) * 1000, place)
        for place in Location.objects.filter(user=user, coordinates__bboverlaps=box)
    ]
    near = [pair for pair in near if pair[0] <= NEAR_METERS]
    return min(near, key=lambda pair: pair[0])[1] if near else None


def _area_name(user, lat, lon):
    """The town or area at a point. An import never fails because the lookup did."""
    try:
        found = reverse_geocode(lat, lon, user, with_place=False).data
    except Exception:
        logger.warning('Could not look up the area of an imported activity', exc_info=True)
        return None
    if found.get('error'):
        return None
    return found.get('city') or found.get('location_name') or found.get('region')


def _file_title(filename):
    """"hindelang-hike.fit" as "Hindelang hike"."""
    stem = os.path.splitext(os.path.basename(filename or ''))[0]
    words = re.sub(r'[\s_\-]+', ' ', stem).strip()
    return (words[:1].upper() + words[1:]) or 'Activity'


def _visit_for(user, place, start, end, timezone_name):
    """The user's visit to ``place`` on the day it started, or a new one. Returns ``(visit, created)``."""
    day, _ = visit_local_dates(start, end, timezone_name)
    for visit in Visit.objects.filter(location=place, travelers=user, start_date__isnull=False).order_by('start_date'):
        first, last = visit_local_dates(visit.start_date, visit.end_date, visit.timezone or timezone_name)
        if first <= day <= last:
            return visit, False
    visit = Visit.objects.create(
        location=place, start_date=start, end_date=end, timezone=timezone_name, created_by=user
    )
    travelers.set_travelers(visit, [user], user, fresh=True)
    return visit, True
