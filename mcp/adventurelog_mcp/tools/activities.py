"""Recordings from a watch, their photos, peaks and epics."""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from mcp.server.mcpserver import Context
from pydantic import Field

from ..app import overwrites, reads, writes
from ..client import call
from .common import Content, Day, Latitude, Longitude, Moment, Page, PageSize, file_bytes, given

Sport = Annotated[str, Field(description=(
    'Hike, Mountaineering, RockClimbing, Bouldering, ViaFerrata, IceClimbing, TrailRun, Run, Walk, Ride, MountainBikeRide, '
    'BackcountrySki, AlpineSki, Snowshoe and others.'
))]
Grade = Annotated[str, Field(description='Such as 6a+, 7A, PD+, T4 or 5.10a.')]


@reads
async def list_activities(
    ctx: Context, words: str | None = None, sport: Sport | None = None, year: int | None = None,
    order: Literal['newest', 'longest', 'most_climb', 'highest', 'longest_time'] = 'newest', page: Page = 1, page_size: PageSize = 30,
) -> Any:
    """The user's recorded activities, with totals over all that match."""
    ordering = {
        'newest': '-start_date', 'longest': '-distance', 'most_climb': '-elevation_gain', 'highest': '-elev_high',
        'longest_time': '-moving_time',
    }[order]
    return await call(ctx, 'GET', '/api/activities/log/', query={
        'q': words, 'sport_type': sport, 'year': year, 'ordering': ordering, 'page': page, 'page_size': page_size,
    })


@reads
async def get_activity(ctx: Context, activity: UUID) -> Any:
    """One activity with its numbers, the summits and the routes climbed during it."""
    found = await call(ctx, 'GET', f'/api/activities/{activity}/')
    summits = await call(ctx, 'GET', '/api/summits/', query={'activity': activity})
    ascents = await call(ctx, 'GET', '/api/climbing/ascents/', query={'activity': activity})
    return {**found, 'summits': summits.get('results'), 'ascents': ascents.get('results')}


@writes
async def import_recording(
    ctx: Context, file_name: Annotated[str, Field(description='With its extension: .fit, .gpx, .tcx, .kml or .kmz.')], content: Content,
    name: str | None = None, sport: Sport | None = None, grade: Grade | None = None,
    place: Annotated[UUID | None, Field(description='Left out: the place it starts at, found or made.')] = None,
    place_name: Annotated[str | None, Field(description='For a new place, or a recording without GPS.')] = None,
) -> Any:
    """Add a recording from a watch or phone. The place, the visit and the sport are worked out from the file."""
    return await call(ctx, 'POST', '/api/activities/import/', files={'file': (file_name, file_bytes(content))}, form=given(
        name=name, sport_type=sport, grade=grade, location=place, location_name=place_name,
    ))


@reads
async def garmin_status(ctx: Context) -> Any:
    """How the last Garmin sync went, whether one is running, and which activities could not be brought in."""
    state = await call(ctx, 'GET', '/api/integrations/garmin/')
    return {**state, 'left_out': await call(ctx, 'GET', '/api/integrations/garmin/left-out/')}


@writes
async def sync_garmin(ctx: Context) -> Any:
    """Look for new activities in the user's Garmin Connect now. It goes on in the background: see garmin_status."""
    return await call(ctx, 'POST', '/api/integrations/garmin/sync/')


@writes
async def log_activity(
    ctx: Context, sport: Sport, start: Annotated[str, Field(description='With the offset: 2026-08-09T18:00:00+02:00.')],
    place: UUID | None = None, place_name: Annotated[str | None, Field(description='Found by name, or made.')] = None,
    name: str | None = None, duration: Annotated[str | None, Field(description='HH:MM:SS')] = None,
    distance: Annotated[float | None, Field(ge=0, description='Meters.')] = None,
    elevation_gain: Annotated[float | None, Field(ge=0, description='Meters.')] = None, grade: Grade | None = None,
) -> Any:
    """Log an activity nobody recorded, such as an evening at the climbing gym."""
    return await call(ctx, 'POST', '/api/activities/session/', body=given(
        sport_type=sport, start_date=start, location=place, location_name=place_name, name=name, elapsed_time=duration,
        distance=distance, elevation_gain=elevation_gain, grade=grade,
    ))


@overwrites
async def update_activity(
    ctx: Context, activity: UUID, name: str | None = None, sport: Sport | None = None, grade: Grade | None = None,
    grade_system: Annotated[str | None, Field(description='french, font, french_alpine, french_via_ferrata, uiaa, yds, v_scale, via_ferrata, sac_hiking, ice or other.')] = None,
) -> Any:
    """Change the name, sport or grade of an activity."""
    return await call(ctx, 'PATCH', f'/api/activities/{activity}/', body=given(
        name=name, sport_type=sport, grade=grade, grade_system=grade_system,
    ))


# -- photos in Immich

MaxOffTrack = Annotated[int, Field(ge=0, le=21_000_000, description=(
    "Meters a photo's own position may be from the track. Raise it when photos are missing. Use the same value to find and to add."
))]


@reads
async def find_activity_photos(
    ctx: Context, activity: UUID,
    clock_offset_minutes: Annotated[int, Field(ge=-1440, le=1440, description='How far ahead the camera clock was.')] = 0,
    max_off_track: MaxOffTrack = 300,
) -> Any:
    """Photos and videos in the user's Immich library taken during an activity, by position or by time."""
    found = await call(ctx, 'GET', '/api/integrations/immich/track-photos/', query={
        'activity': activity, 'clock_offset_minutes': clock_offset_minutes, 'max_off_track': max_off_track,
    })
    return [{name: value for name, value in photo.items() if name != 'image_url'} for photo in found]


@writes
async def add_activity_photos(
    ctx: Context, activity: UUID, photo_ids: Annotated[list[str], Field(min_length=1, description='From find_activity_photos.')],
    clock_offset_minutes: int = 0, max_off_track: MaxOffTrack = 300,
) -> Any:
    """Keep photos from Immich with an activity."""
    return await call(ctx, 'POST', '/api/integrations/immich/track-photos/', body={
        'activity': str(activity), 'asset_ids': photo_ids, 'clock_offset_minutes': clock_offset_minutes,
        'max_off_track': max_off_track,
    })


@reads
async def list_unplaced_photos(ctx: Context, cursor: str | None = None) -> Any:
    """Immich photos that do not say where they were taken, with a suggestion where a recording covers the time."""
    found = await call(ctx, 'GET', '/api/integrations/immich/untagged/', query={'cursor': cursor})
    return {**found, 'results': [{k: v for k, v in photo.items() if k != 'image_url'} for photo in found.get('results', [])]}


@writes
async def place_photos(
    ctx: Context, photo_ids: Annotated[list[str], Field(min_length=1)], latitude: Latitude, longitude: Longitude,
    place: UUID | None = None, place_name: str | None = None,
    also_in_immich: Annotated[bool, Field(description='Save the position in the Immich library too. Only when the user asked for it.')] = False,
) -> Any:
    """Say where Immich photos were taken. They are added to that place."""
    return await call(ctx, 'POST', '/api/integrations/immich/untagged/place/', body=given(
        photos=[{'id': photo} for photo in photo_ids], latitude=latitude, longitude=longitude, location=place,
        location_name=place_name, write_back=also_in_immich,
    ))


# -- peaks and epics

@reads
async def list_peaks(ctx: Context) -> Any:
    """The peaks the user keeps, highest first, with how often and when they were on top."""
    return await call(ctx, 'GET', '/api/peaks/')


@reads
async def summit_log(ctx: Context, year: int | None = None, peak: UUID | None = None, page: Page = 1, page_size: PageSize = 50) -> Any:
    """The user's summits, newest first."""
    return await call(ctx, 'GET', '/api/summits/', query={'year': year, 'peak': peak, 'page': page, 'page_size': page_size})


@writes
async def add_peak(
    ctx: Context, name: str, latitude: Latitude, longitude: Longitude, elevation: Annotated[int | None, Field(description='Meters.')] = None,
    notes: str | None = None,
) -> Any:
    """Keep a peak. Recordings that went over it are found and logged as summits by themselves."""
    return await call(ctx, 'POST', '/api/peaks/', body=given(
        name=name, latitude=round(latitude, 6), longitude=round(longitude, 6), elevation=elevation, notes=notes,
    ))


@writes
async def log_summit(ctx: Context, peak: UUID, date: Day, notes: str | None = None, activity: UUID | None = None) -> Any:
    """Log a time on top of one of the user's peaks."""
    return await call(ctx, 'POST', '/api/summits/', body=given(peak=peak, date=date, notes=notes, activity=activity))


@reads
async def find_peaks_on_activity(ctx: Context, activity: UUID) -> Any:
    """The named peaks on OpenStreetMap a recording went over."""
    return await call(ctx, 'GET', '/api/peaks/on-track/', query={'activity': activity})


@writes
async def log_peaks_on_activity(
    ctx: Context, activity: UUID, osm_ids: Annotated[list[int], Field(min_length=1, description='From find_peaks_on_activity.')],
) -> Any:
    """Log peaks a recording went over as summits."""
    return await call(ctx, 'POST', '/api/peaks/on-track/', body={'activity': str(activity), 'osm_ids': osm_ids})


@reads
async def list_epics(ctx: Context) -> Any:
    """The user's epics: several activities shown as one adventure, such as a tour of many days. With totals, without the days."""
    epics = await call(ctx, 'GET', '/api/epics/')
    return [
        {
            **{name: epic[name] for name in ('id', 'name', 'notes', 'totals')},
            'activities': [{'id': one['id'], 'name': one['name']} for one in epic['activities']],
        }
        for epic in epics
    ]


@reads
async def get_epic(ctx: Context, epic: UUID) -> Any:
    """One epic: its days with their totals, and its activities of any sport in the order they were made."""
    return await call(ctx, 'GET', f'/api/epics/{epic}/')


@writes
async def add_epic(
    ctx: Context, name: str, activities: Annotated[list[UUID], Field(min_length=1)], notes: str | None = None,
) -> Any:
    """Group activities into an epic, of any sport and over any number of days. An activity is part of one epic at most."""
    return await call(ctx, 'POST', '/api/epics/', body=given(name=name, activity_ids=activities, notes=notes))


@writes
async def update_epic(
    ctx: Context, epic: UUID, name: str | None = None, notes: str | None = None,
    activities: Annotated[list[UUID] | None, Field(description='All of them: those left out are taken out.')] = None,
    cover_photo: Annotated[UUID | None, Field(description='One of the photos of its activities.')] = None,
) -> Any:
    """Change an epic. Only what is given changes."""
    return await call(ctx, 'PATCH', f'/api/epics/{epic}/', body=given(
        name=name, notes=notes, activity_ids=activities, cover_image=cover_photo,
    ))
