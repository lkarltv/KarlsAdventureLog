"""Places, visits, photos and the world map."""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from ..app import overwrites, reads, writes
from ..client import call
from .common import Content, Latitude, Longitude, Moment, Page, PageSize, file_bytes, given, moment, trim_place


@reads
async def search(
    ctx: Context, words: Annotated[str, Field(min_length=1)],
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
) -> Any:
    """Search everything of the user's by name: places, trips, notes, lodging, transport, regions and more."""
    return await call(ctx, 'GET', '/api/search/', query={'q': words, 'limit': limit})


@reads
async def list_places(
    ctx: Context, words: str | None = None, category: str | None = None, visited: bool | None = None,
    country: Annotated[str | None, Field(description='Two letters, such as DE.')] = None,
    newest_first: bool = True, page: Page = 1, page_size: PageSize = 25,
) -> Any:
    """The user's places, shortened. get_place shows one in full."""
    found = await call(ctx, 'GET', '/api/locations/', query={
        'q': words, 'category': category, 'is_visited': visited, 'country': country, 'page': page, 'page_size': page_size,
        'ordering': '-updated_at' if newest_first else 'name',
    })
    return {'count': found.get('count'), 'results': [trim_place(place) for place in found.get('results', [])]}


@reads
async def get_place(ctx: Context, place: UUID) -> Any:
    """One place with its description, visits, activities, photos and collections."""
    return await call(ctx, 'GET', f'/api/locations/{place}/')


@writes
async def add_place(
    ctx: Context, name: str, latitude: Latitude | None = None, longitude: Longitude | None = None,
    description: Annotated[str | None, Field(description='Markdown.')] = None,
    address: str | None = None, category: Annotated[str | None, Field(description='The name of a category; list_categories.')] = None,
    tags: list[str] | None = None, link: str | None = None, rating: Annotated[float | None, Field(ge=0, le=5)] = None,
    visited_from: Moment | None = None, visited_to: Moment | None = None,
    collections: Annotated[list[UUID] | None, Field(description='Trips or folders to put it in.')] = None,
    even_if_similar: Annotated[bool, Field(description='Add it although a place like it is there.')] = False,
) -> Any:
    """Add a place, with a visit when dates are given. If the user has a place like it already, that is returned instead."""
    if not even_if_similar:
        similar = await call(ctx, 'POST', '/api/locations/check-duplicates/', body=given(
            name=name, latitude=latitude, longitude=longitude, location=address,
        ))
        if similar['matches']:
            return {'added': False, 'note': 'The user may have this place already. Use it, or set even_if_similar.', 'similar': similar['matches'][:5]}
    body = given(
        name=name, latitude=latitude, longitude=longitude, description=description, location=address, tags=tags, link=link,
        rating=rating, collections=collections,
    )
    if category:
        body['category'] = await _category(ctx, category)
    if visited_from:
        body['visits'] = [{'start_date': moment(visited_from), 'end_date': moment(visited_to or visited_from)}]
    return trim_place(await call(ctx, 'POST', '/api/locations/', body=body))


@overwrites
async def update_place(
    ctx: Context, place: UUID, name: str | None = None, description: str | None = None, latitude: Latitude | None = None,
    longitude: Longitude | None = None, address: str | None = None, category: str | None = None,
    tags: Annotated[list[str] | None, Field(description='Replaces all tags.')] = None, link: str | None = None,
    rating: Annotated[float | None, Field(ge=0, le=5)] = None,
) -> Any:
    """Change a place. What is left out stays as it is."""
    body = given(
        name=name, description=description, latitude=latitude, longitude=longitude, location=address, tags=tags, link=link, rating=rating,
    )
    if category:
        body['category'] = await _category(ctx, category)
    return trim_place(await call(ctx, 'PATCH', f'/api/locations/{place}/', body=body))


async def _category(ctx, name):
    categories = await call(ctx, 'GET', '/api/categories/')
    for category in categories:
        if name.lower() in (category['name'].lower(), category['display_name'].lower()):
            return {key: category[key] for key in ('name', 'display_name', 'icon')}
    raise ToolError(f'There is no category "{name}". There are: {", ".join(category["name"] for category in categories)}.')


@reads
async def list_categories(ctx: Context) -> Any:
    """The user's place categories."""
    return await call(ctx, 'GET', '/api/categories/')


@writes
async def add_visit(
    ctx: Context, place: UUID, start: Moment, end: Moment | None = None, notes: str | None = None,
    timezone: Annotated[str | None, Field(description='Such as Europe/Vienna, when times are given.')] = None,
    trip: Annotated[UUID | None, Field(description='The trip it was part of.')] = None,
    rating: Annotated[float | None, Field(ge=0, le=5)] = None,
) -> Any:
    """Log a visit to one of the user's places."""
    return await call(ctx, 'POST', '/api/visits/', body=given(
        location=place, start_date=moment(start), end_date=moment(end or start), notes=notes, timezone=timezone, collection=trip,
        rating=rating,
    ))


@writes
async def add_photo(
    ctx: Context, target: Annotated[UUID, Field(description='The id of the record the photo is of.')],
    kind: Literal['location', 'visit', 'activity', 'lodging', 'transportation', 'note', 'trail'] = 'location',
    url: Annotated[str | None, Field(description='A picture on the web.')] = None,
    content: Content | None = None, file_name: str = 'photo.jpg',
) -> Any:
    """Add a photo to a record, from the web or from a file."""
    if bool(url) == bool(content):
        raise ToolError('Give either a url or the content of a file.')
    target_fields = {'content_type': kind, 'object_id': str(target)}
    if url:
        return await call(ctx, 'POST', '/api/images/import-from-urls/', body={**target_fields, 'urls': [url]})
    return await call(ctx, 'POST', '/api/images/', form=target_fields, files={'image': (file_name, file_bytes(content))})


@writes
async def set_cover(
    ctx: Context, photo: UUID,
    place: Annotated[UUID | None, Field(description="Make it this place's cover, even if it is one of a visit's photos.")] = None,
) -> Any:
    """Make a photo the cover of its record: an activity shows its visit's cover. With place, the cover of that place."""
    return await call(ctx, 'POST', f'/api/images/{photo}/toggle-primary/', body=given(location=place))


@reads
async def find_on_map(
    ctx: Context, words: str | None = None, latitude: Latitude | None = None, longitude: Longitude | None = None,
) -> Any:
    """Look up any place in the world by name, or what is at a position. Not limited to the user's places."""
    if words:
        return await call(ctx, 'GET', '/api/places/search/', query={'q': words})
    if latitude is None or longitude is None:
        raise ToolError('Give words to search for, or a latitude and longitude.')
    return await call(ctx, 'GET', '/api/places/reverse/', query={'lat': latitude, 'lon': longitude})


@reads
async def suggest_nearby(
    ctx: Context, category: Literal['tourism', 'lodging', 'food'], latitude: Latitude, longitude: Longitude,
    radius: Annotated[int, Field(ge=100, le=50000, description='Meters.')] = 5000,
) -> Any:
    """Sights, places to stay or places to eat around a position."""
    return await call(ctx, 'GET', '/api/recommendations/', query={
        'category': category, 'lat': latitude, 'lon': longitude, 'radius': radius, 'limit': 20,
    })


@reads
async def world_travel(
    ctx: Context, country: Annotated[str | None, Field(description='Two letters, for its regions.')] = None,
) -> Any:
    """Countries visited, or the regions of one country and which of them were."""
    if not country:
        countries = await call(ctx, 'GET', '/api/countries/')
        return {'visited': [
            {'name': item['name'], 'code': item['country_code'], 'regions_visited': item.get('num_visits'), 'regions': item.get('num_regions')}
            for item in countries if item.get('num_visits')
        ], 'countries_in_the_world': len(countries)}
    regions = await call(ctx, 'GET', f'/api/countries/{country.upper()}/regions/')
    visited = {row['region'] for row in await call(ctx, 'GET', '/api/visited-regions/')}
    return [{'id': item['id'], 'name': item['name'], 'visited': item['id'] in visited} for item in regions]


@writes
async def mark_region_visited(ctx: Context, region: Annotated[str, Field(description='Its id from world_travel, such as DE-BY.')]) -> Any:
    """Mark a region as visited on the user's world map."""
    return await call(ctx, 'POST', '/api/visited-regions/', body={'region': region})
