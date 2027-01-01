"""
The tray of Immich photos that have no position.

A photo leaves it when it is put somewhere, snoozed, or dismissed. Where the user has a recording from
that time, the tray suggests the spot on its track.
"""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from adventures.models import Activity, ContentImage, Location
from adventures.services.activities.line import activity_line
from adventures.services.activity_import import nearest_place
from core.geo import make_point
from integrations.models import ImmichPhotoReview

from .immich import asset_moment, asset_position, search_assets, set_location
from .track_photos import MARGIN, attach_asset, copy_mark

PAGE = 200
# A page of the tray looks at no more than this many photos, so a tidy library answers quickly.
MAX_PAGES = 5


def untagged_photos(integration, *, cursor=None, limit=60):
    """``(photos, cursor)``: camera photos without a position, newest first. Ends when the cursor is None."""
    photos = []
    for _ in range(MAX_PAGES):
        page = search_assets(
            integration, types=('IMAGE', 'VIDEO'), from_camera=True, with_exif=True, size=PAGE, cursor=cursor,
        )
        bare = [
            asset for asset in page.items
            if asset_position(asset) is None and (asset.get('exifInfo') or {}).get('make')
        ]
        away = _put_away(integration.user, [asset['id'] for asset in bare])
        photos += [asset for asset in bare if asset['id'] not in away]
        cursor = page.cursor
        if not cursor or len(photos) >= limit:
            break
    return _with_suggestions(integration.user, photos), cursor


def _put_away(user, asset_ids):
    """The assets the user already dealt with: put away, or added here with a position."""
    placed = ContentImage.objects.filter(user=user, coordinates__isnull=False)
    marks = {copy_mark(asset_id): asset_id for asset_id in asset_ids}
    copied = placed.filter(source_url__in=marks).values_list('source_url', flat=True)
    linked = placed.filter(immich_id__in=asset_ids).values_list('immich_id', flat=True)
    return set(linked) | {marks[url] for url in copied} | set(
        ImmichPhotoReview.objects.filter(user=user, immich_id__in=asset_ids)
        .filter(Q(snoozed_until__isnull=True) | Q(snoozed_until__gt=timezone.now()))
        .values_list('immich_id', flat=True)
    )


def _with_suggestions(user, assets):
    timed = [(asset, asset_moment(asset)) for asset in assets]
    moments = [moment for _, moment in timed if moment]
    recordings = []
    if moments:
        # A recording longer than two days is not one people take photos through unnoticed.
        recordings = list(
            Activity.objects.filter(
                user=user, start_date__gte=min(moments) - timedelta(days=2), start_date__lte=max(moments) + MARGIN,
            ).exclude(gpx_file='').exclude(gpx_file__isnull=True).select_related('visit__location')
        )
    lines = {}
    rows = []
    for asset, moment in timed:
        suggestion = None
        for activity in recordings:
            if moment is None or not (
                activity.start_date - MARGIN <= moment <= activity.start_date + (activity.elapsed_time or timedelta(0)) + MARGIN
            ):
                continue
            if activity.pk not in lines:
                lines[activity.pk] = activity_line(activity)
            spot = lines[activity.pk].at(moment, MARGIN) if lines[activity.pk] else None
            if spot:
                suggestion = {
                    'latitude': spot[0], 'longitude': spot[1], 'activity': str(activity.pk),
                    'activity_name': activity.name,
                    'location': str(activity.visit.location_id) if activity.visit_id else None,
                }
                break
        rows.append({
            'id': asset['id'], 'file_name': asset.get('originalFileName') or '', 'taken': moment,
            'is_video': asset.get('type') == 'VIDEO', 'suggestion': suggestion,
        })
    return rows


def place_photos(integration, photos, *, lat, lon, location=None, location_name='', write_back=False):
    """
    Put photos on one of the user's places at a position, and take them out of the tray.

    ``photos`` is ``[(asset id, is video)]``. Without a ``location`` it is their place next to the
    position, or a new one called ``location_name``. ``write_back`` also saves the position in Immich,
    first, so a key that may not do that changes nothing here.
    """
    if write_back:
        for asset_id, _ in photos:
            set_location(integration, asset_id, lat, lon)
    user = integration.user
    place = location or nearest_place(user, lat, lon)
    if place is None:
        place = Location(
            user=user, created_by=user, name=location_name or f'{lat:.4f}, {lon:.4f}', coordinates=make_point(lon, lat),
        )
        place.save()
    for asset_id, is_video in photos:
        attach_asset(integration, place, asset_id, is_video=is_video, lat=lat, lon=lon)
    put_away(user, [asset_id for asset_id, _ in photos])
    return place


def put_away(user, asset_ids, days=None):
    """Take photos out of the tray for ``days``, or for good."""
    until = timezone.now() + timedelta(days=days) if days else None
    ImmichPhotoReview.objects.bulk_create(
        [ImmichPhotoReview(user=user, immich_id=asset_id, snoozed_until=until) for asset_id in asset_ids],
        update_conflicts=True, unique_fields=['user', 'immich_id'], update_fields=['snoozed_until'],
    )
