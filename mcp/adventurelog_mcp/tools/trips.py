"""Collections: folders of places, and trips with a plan for each day."""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from mcp.server.mcpserver import Context
from pydantic import Field

from ..app import overwrites, reads, writes
from ..client import call
from .common import Day, Latitude, Longitude, Moment, given, moment, trim_place


_RECORDS = {
    'location': 'locations', 'lodging': 'lodging', 'transportation': 'transportations', 'note': 'notes', 'checklist': 'checklists',
}


@reads
async def list_collections(
    ctx: Context, kind: Literal['trip', 'folder'] | None = None, archived: bool | None = None,
) -> Any:
    """The user's trips and folders."""
    found = await call(ctx, 'GET', '/api/collections/', query={'type': kind, 'archived': archived, 'page_size': 100})
    wanted = ('id', 'name', 'type', 'start_date', 'end_date', 'status', 'day_count', 'is_archived', 'location_count')
    return [{name: row.get(name) for name in wanted} for row in found.get('results', found if isinstance(found, list) else [])]


@reads
async def get_collection(ctx: Context, collection: UUID) -> Any:
    """A trip or folder with its places, lodging, transport, notes and checklists. get_plan shows a trip day by day."""
    found = await call(ctx, 'GET', f'/api/collections/{collection}/')
    # The plan is a tool of its own, and places are long.
    return {
        **{name: value for name, value in found.items() if name not in ('itinerary', 'itinerary_days', 'days')},
        'locations': [trim_place(place) for place in found.get('locations') or []],
    }


@reads
async def get_plan(ctx: Context, trip: UUID) -> Any:
    """A trip day by day: what is on each day in order, and what is not planned yet."""
    plan = await call(ctx, 'GET', f'/api/collections/{trip}/itinerary/')
    found = await call(ctx, 'GET', f'/api/collections/{trip}/')
    records = {}
    for kind, name in _RECORDS.items():
        for record in found.get(name) or plan.get(name) or []:
            records[(kind, record['id'])] = record.get('name')
    rows = sorted(plan.get('itinerary') or [], key=lambda row: row.get('order') or 0)

    def shown(row):
        return {
            'plan_item': row['id'], 'kind': row['content_type'], 'id': row['object_id'],
            'name': records.get((row['content_type'], row['object_id'])), 'start_time': row.get('start_time'),
            'end_time': row.get('end_time'), 'last_day': row.get('span_end_index'), 'optional': row.get('is_optional') or None,
        }

    planned = {(row['content_type'], row['object_id']) for row in rows}
    return {
        'trip': plan.get('collection'),
        'days': [
            {
                'day': day['index'], 'date': day.get('date'), 'name': day.get('name'), 'description': day.get('description'),
                'items': [shown(row) for row in rows if row.get('day_index') == day['index']],
            }
            for day in plan.get('itinerary_days') or []
        ],
        'whole_trip': [shown(row) for row in rows if row.get('is_global')],
        'ideas': [shown(row) for row in rows if not row.get('day_index') and not row.get('is_global')],
        'not_in_the_plan': [
            {'kind': kind, 'id': record, 'name': name} for (kind, record), name in records.items() if (kind, record) not in planned
        ],
    }


@writes
async def add_collection(
    ctx: Context, name: str, kind: Literal['trip', 'folder'] = 'trip', start: Day | None = None, end: Day | None = None,
    description: str | None = None,
    day_count: Annotated[int | None, Field(ge=1, le=365, description='For a trip without dates.')] = None,
) -> Any:
    """Make a trip (with a plan for each day) or a folder of places."""
    return await call(ctx, 'POST', '/api/collections/', body=given(
        name=name, type=kind, start_date=start, end_date=end, description=description, day_count=day_count,
    ))


@overwrites
async def update_collection(
    ctx: Context, collection: UUID, name: str | None = None, start: Day | None = None, end: Day | None = None,
    description: str | None = None, archived: bool | None = None,
) -> Any:
    """Change a trip or folder. What is left out stays as it is."""
    return await call(ctx, 'PATCH', f'/api/collections/{collection}/', body=given(
        name=name, start_date=start, end_date=end, description=description, is_archived=archived,
    ))


@writes
async def add_place_to_collection(ctx: Context, collection: UUID, place: UUID) -> Any:
    """Put one of the user's places in a trip or folder."""
    return await call(ctx, 'POST', f'/api/locations/{place}/collections/{collection}/')


@writes
async def add_to_plan(
    ctx: Context, trip: UUID, kind: Literal['location', 'lodging', 'transportation', 'note', 'checklist'], item: UUID,
    day: Annotated[int | None, Field(ge=1, description='1 is the first day. Left out: in Ideas, for later.')] = None,
    start_time: Annotated[str | None, Field(description='HH:MM')] = None, end_time: Annotated[str | None, Field(description='HH:MM')] = None,
) -> Any:
    """Put a record that is in a trip on one of its days."""
    return await call(ctx, 'POST', f'/api/collections/{trip}/itinerary-items/', body=given(
        content_type=kind, object_id=item, day_index=day, start_time=start_time, end_time=end_time,
    ))


@writes
async def add_lodging(
    ctx: Context, name: str, trip: UUID | None = None,
    kind: Literal['hotel', 'hostel', 'resort', 'bnb', 'campground', 'cabin', 'apartment', 'house', 'villa', 'motel', 'other'] = 'other',
    check_in: Moment | None = None, check_out: Moment | None = None, timezone: str | None = None, address: str | None = None,
    latitude: Latitude | None = None, longitude: Longitude | None = None, reservation_number: str | None = None,
    description: str | None = None, link: str | None = None,
) -> Any:
    """Add a place to stay, such as a hotel, hut or campsite."""
    return await call(ctx, 'POST', '/api/lodgings/', body=given(
        name=name, collection=trip, type=kind, check_in=moment(check_in), check_out=moment(check_out), timezone=timezone,
        location=address, latitude=latitude, longitude=longitude, reservation_number=reservation_number, description=description,
        link=link,
    ))


@writes
async def add_transport(
    ctx: Context, name: str, kind: Literal['car', 'motorcycle', 'plane', 'train', 'bus', 'boat', 'bike', 'walking', 'other'],
    trip: UUID | None = None, start: Moment | None = None, end: Moment | None = None, from_place: str | None = None,
    to_place: str | None = None, flight_number: str | None = None, description: str | None = None,
    start_timezone: str | None = None, end_timezone: str | None = None,
) -> Any:
    """Add a flight, train, drive or other way of getting somewhere."""
    return await call(ctx, 'POST', '/api/transportations/', body=given(
        name=name, type=kind, collection=trip, date=moment(start), end_date=moment(end), from_location=from_place,
        to_location=to_place, flight_number=flight_number, description=description, start_timezone=start_timezone,
        end_timezone=end_timezone,
    ))


@writes
async def add_note(
    ctx: Context, name: str, content: Annotated[str | None, Field(description='Markdown.')] = None, trip: UUID | None = None,
    day: Day | None = None, links: list[str] | None = None,
) -> Any:
    """Add a note, on its own or in a trip."""
    return await call(ctx, 'POST', '/api/notes/', body=given(name=name, content=content, collection=trip, date=day, links=links))


@writes
async def add_checklist(ctx: Context, name: str, items: Annotated[list[str], Field(min_length=1)], trip: UUID | None = None) -> Any:
    """Add a checklist, such as a packing list."""
    return await call(ctx, 'POST', '/api/checklists/', body=given(
        name=name, collection=trip, items=[{'name': item, 'is_checked': False} for item in items],
    ))


@reads
async def calendar(ctx: Context, start: Day | None = None, end: Day | None = None) -> Any:
    """Visits, stays, transport and trips between two days."""
    return await call(ctx, 'GET', '/api/calendar/events/', query={'start': start, 'end': end})
