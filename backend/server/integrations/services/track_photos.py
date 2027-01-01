"""
The user's Immich photos that belong to a recording.

A photo with a position belongs when it was taken during the outing close to the track. One without
(most cameras) is put where the track was at that moment, which is what a camera's clock is for;
``clock_offset`` corrects one that runs ahead or behind.

Phones sometimes note a position that is far off. ``max_off_track`` says how far is still believable as
a photo of this outing, and one beyond ``NEAR_TRACK_METERS`` is put where the track was, like one without.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile

from adventures.models import ContentImage, Visit
from adventures.services.activities.line import activity_line
from adventures.services.images.metadata import ImageSource, create_content_image, fetch_immich_preview
from adventures.services.media_quota import media_storage_room
from core.errors import ServiceError
from core.geo import make_point

from .immich import asset_moment, asset_position, search_assets

# The summit photo before pressing start, and the beer after pressing stop.
MARGIN = timedelta(minutes=15)
NEAR_TRACK_METERS = 300
PAGE = 250
MAX_ASSETS = 2000


class TrackPhotoError(ServiceError):
    """An activity photos cannot be found for."""


@dataclass
class TrackPhoto:
    id: str
    file_name: str
    is_video: bool
    taken: datetime
    lat: float
    lon: float
    # Meters along the track, to place it on the chart.
    distance: float
    # How far off the track the photo's own position is; 0 for one placed by time.
    off_track: float
    # 'photo': its own GPS. 'track': worked out from the time.
    position_from: str
    added: bool = False


def _line(activity):
    line = activity_line(activity)
    if line is None or not len(line):
        raise TrackPhotoError('This activity has no track.', code='activity.no_track')
    if not line.timed:
        raise TrackPhotoError('This track has no times to match photos with.', code='activity.no_timestamps')
    return line


def find_track_photos(
    integration, activity, clock_offset=timedelta(0), max_off_track=NEAR_TRACK_METERS,
) -> list[TrackPhoto]:
    """Photos and videos taken on ``activity``, in the order they were taken."""
    line = _line(activity)
    # What the camera's clock said when the outing started and ended.
    after, before = line.start - MARGIN + clock_offset, line.end + MARGIN + clock_offset
    found, cursor, seen = [], None, 0
    while seen < MAX_ASSETS:
        page = search_assets(
            integration, after=after, before=before, types=('IMAGE', 'VIDEO'), with_exif=True, size=PAGE, cursor=cursor,
        )
        seen += len(page.items)
        found += [photo for photo in (_place(asset, line, clock_offset, max_off_track) for asset in page.items) if photo]
        cursor = page.cursor
        if not cursor or not page.items:
            break
    here = set(_photos_of(activity).filter(immich_id__isnull=False).values_list('immich_id', flat=True))
    copied = set(_photos_of(activity).filter(source=ImageSource.IMMICH).values_list('source_url', flat=True))
    for photo in found:
        photo.added = photo.id in here or copy_mark(photo.id) in copied
    return sorted(found, key=lambda photo: photo.taken)


def _place(asset, line, clock_offset, max_off_track):
    if asset.get('type') not in ('IMAGE', 'VIDEO'):
        return None
    taken = asset_moment(asset)
    if taken is None:
        return None
    taken -= clock_offset
    position = asset_position(asset)
    index, off_track = line.nearest(*position) if position else (None, 0.0)
    if off_track > max_off_track:
        return None
    if position and off_track <= NEAR_TRACK_METERS:
        where, distance, source = position, line.distance[index], 'photo'
    else:
        spot = line.at(taken, MARGIN)
        if spot is None:
            return None
        where, distance, source = spot[:2], spot[2], 'track'
    return TrackPhoto(
        id=str(asset['id']), file_name=asset.get('originalFileName') or '', is_video=asset['type'] == 'VIDEO',
        taken=taken, lat=where[0], lon=where[1], distance=distance, off_track=off_track, position_from=source,
    )


def _photos_of(activity):
    return ContentImage.objects.filter(
        content_type=ContentType.objects.get_for_model(Visit), object_id=activity.visit_id,
    )


def copy_mark(asset_id):
    """
    Says which Immich photo a copied file came from, so it is not offered twice.

    My Immich is Immich's own redirect to whatever server the reader uses. The server's real address will
    not do: a home server is often called just "homeserver", which is no valid address to Django.
    """
    return f'https://my.immich.app/photos/{asset_id}'


def add_track_photos(
    integration, activity, asset_ids, clock_offset=timedelta(0), max_off_track=NEAR_TRACK_METERS,
) -> list[ContentImage]:
    """Put chosen photos on the activity's visit, where they were taken. Ones already there are left alone."""
    if activity.visit_id is None:
        raise TrackPhotoError('Photos go on a visit, and this activity is on a trip day.', code='activity.no_visit')
    wanted = set(asset_ids)
    chosen = [
        photo for photo in find_track_photos(integration, activity, clock_offset, max_off_track)
        if photo.id in wanted and not photo.added
    ]
    return [
        attach_asset(
            integration, activity.visit, photo.id, is_video=photo.is_video, lat=photo.lat, lon=photo.lon,
        )
        for photo in chosen
    ]


def attach_asset(integration, record, asset_id, *, is_video, lat, lon) -> ContentImage:
    """
    One Immich photo on a place or a visit, with a position. Copied when the user keeps copies; a video
    is always linked, since only Immich can play it.
    """
    common = dict(
        user=integration.user, content_type=ContentType.objects.get_for_model(type(record)), object_id=record.pk,
        coordinates=make_point(lon, lat),
    )
    if integration.copy_locally and not is_video:
        content = fetch_immich_preview(integration, asset_id)
        if content:
            with media_storage_room(integration.user, len(content)):
                return create_content_image(
                    image_file=ContentFile(content, name=f'immich_{asset_id}.jpg'), explicit_source=ImageSource.IMMICH,
                    source_url=copy_mark(asset_id), **common,
                )
    return create_content_image(immich_id=asset_id, is_video=is_video, **common)
