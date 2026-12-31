"""Finding the peaks a track went over, and logging summits."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from math import ceil, cos, floor, radians
from zoneinfo import ZoneInfo

from django.contrib.gis.geos import Polygon
from django.db import transaction

from adventures.models import Activity
from adventures.providers.recommendations.osm import execute_overpass_query
from adventures.services.activities.line import METERS_PER_DEGREE, activity_line
from core.errors import ServiceError
from core.geo import make_point
from mountains.models import Peak, Summit

logger = logging.getLogger(__name__)

# A phone or watch is some meters off, and the cross is rarely on the mapped spot.
ON_SUMMIT_METERS = 60
# Wider than any day out with peaks; beyond it the map server would be asked for a whole country.
MAX_BOX_DEGREES = 2.5


class PeakError(ServiceError):
    """Peaks that cannot be looked up or logged as asked."""


@dataclass
class PeakOnTrack:
    osm_id: int | None
    name: str
    elevation: int | None
    latitude: float
    longitude: float
    off_track: float
    distance: float
    time: datetime | None
    peak: Peak | None = None


def _box(line, step=0.0):
    """``(south, west, north, east)`` around a track with room for a peak beside it, on a grid of ``step`` degrees."""
    margin_lat = 2 * ON_SUMMIT_METERS / METERS_PER_DEGREE
    margin_lon = margin_lat / max(cos(radians(line.lat[0])), 0.05)
    south, north = min(line.lat) - margin_lat, max(line.lat) + margin_lat
    west, east = min(line.lon) - margin_lon, max(line.lon) + margin_lon
    if step:
        # Rounded outwards, so the same walk asks the same question and is answered from the cache.
        south, west = floor(south / step) * step, floor(west / step) * step
        north, east = ceil(north / step) * step, ceil(east / step) * step
    return south, west, north, east


def _place(line, lat, lon):
    """``(meters off, meters along, moment)`` of the closest point of a track."""
    index, off = line.nearest(lat, lon)
    moment = datetime.fromtimestamp(line.time[index], timezone.utc) if line.timed else None
    return off, line.distance[index], moment


def peaks_on_track(user, activity) -> list[PeakOnTrack]:
    """The named peaks on OpenStreetMap that ``activity`` went over, in the order they were reached."""
    line = activity_line(activity)
    if line is None or len(line) == 0:
        raise PeakError('This activity has no track.', code='activity.no_track', status=404)
    south, west, north, east = _box(line, step=0.01)
    if north - south > MAX_BOX_DEGREES or east - west > MAX_BOX_DEGREES:
        raise PeakError('This track covers too large an area to look for peaks.', code='peaks.area_too_large')
    query = (
        '[out:json][timeout:20];'
        f'node["natural"~"^(peak|volcano)$"]["name"]({south:.2f},{west:.2f},{north:.2f},{east:.2f});'
        'out body 2000;'
    )
    result = execute_overpass_query(query, timeout=20)
    if result.error or result.data is None:
        raise PeakError('OpenStreetMap could not be reached. Try again later.', code='upstream_error', status=502)
    known = {peak.osm_id: peak for peak in Peak.objects.filter(user=user, osm_id__isnull=False)}
    found = []
    for element in result.data.get('elements') or []:
        tags, lat, lon = element.get('tags') or {}, element.get('lat'), element.get('lon')
        if lat is None or lon is None or not tags.get('name'):
            continue
        off, along, moment = _place(line, lat, lon)
        if off <= ON_SUMMIT_METERS:
            found.append(PeakOnTrack(
                osm_id=element['id'], name=tags['name'][:200], elevation=_meters(tags.get('ele')), latitude=lat,
                longitude=lon, off_track=round(off, 1), distance=round(along, 1), time=moment, peak=known.get(element['id']),
            ))
    return sorted(found, key=lambda peak: peak.distance)


def _meters(value):
    """The height in a map tag such as "2224", "2224.5 m" or "2 224"; None when it is not one."""
    try:
        return round(float(str(value).replace(' ', '').replace(',', '.').removesuffix('m')))
    except (TypeError, ValueError):
        return None


@transaction.atomic
def log_peaks_on_track(user, activity, osm_ids) -> list[Summit]:
    """Log the summits of the chosen peaks of ``peaks_on_track``, adding the peaks that are new."""
    chosen = [found for found in peaks_on_track(user, activity) if found.osm_id in set(osm_ids)]
    summits = []
    for found in chosen:
        peak = found.peak or Peak.objects.create(
            user=user, name=found.name, elevation=found.elevation, osm_id=found.osm_id,
            coordinates=make_point(found.longitude, found.latitude),
        )
        summits.append(_log(peak, activity, found.time)[0])
    return summits


def _log(peak, activity, moment):
    start = moment or activity.start_date
    zone = ZoneInfo(activity.timezone) if activity.timezone else timezone.utc
    day = start.astimezone(zone).date() if start else activity.visit.start_date.date()
    return Summit.objects.get_or_create(
        peak=peak, activity=activity, defaults={'date': day, 'time': moment, 'source': Summit.Source.TRACK},
    )


def match_activity(activity) -> int:
    """Log the user's own peaks that a recording went over. Returns how many were new."""
    if not Peak.objects.filter(user=activity.user).exists():
        return 0
    line = activity_line(activity)
    if line is None or len(line) == 0:
        return 0
    south, west, north, east = _box(line)
    near = Peak.objects.filter(user=activity.user, coordinates__coveredby=Polygon.from_bbox((west, south, east, north)))
    return sum(_log_when_near(peak, activity, line) for peak in near)


def match_peak(peak) -> int:
    """Log ``peak`` for every recording of the user that went over it. Returns how many were new."""
    lat, lon = peak.coordinates.y, peak.coordinates.x
    # A day out starts within reach of its peaks; this saves reading every track there is.
    around = Polygon.from_bbox((lon - 1.5, max(lat - 1, -90), lon + 1.5, min(lat + 1, 90)))
    rows = Activity.objects.filter(
        user=peak.user, promoted_activity__isnull=True, start_point__coveredby=around,
    ).exclude(gpx_file='').exclude(gpx_file__isnull=True)
    found = 0
    for activity in rows.iterator():
        line = activity_line(activity)
        if line is not None and len(line):
            found += _log_when_near(peak, activity, line)
    return found


def _log_when_near(peak, activity, line):
    off, _, moment = _place(line, peak.coordinates.y, peak.coordinates.x)
    return int(off <= ON_SUMMIT_METERS and _log(peak, activity, moment)[1])
