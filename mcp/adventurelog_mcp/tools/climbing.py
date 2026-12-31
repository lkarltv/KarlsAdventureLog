"""Crags, routes, topos and the logbook."""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from mcp.server.mcpserver import Context
from pydantic import BaseModel, Field

from ..app import overwrites, reads, writes
from ..client import call
from .common import Day, Latitude, Longitude, Page, PageSize, given

Discipline = Literal['sport', 'trad', 'multi_pitch', 'boulder', 'via_ferrata', 'alpine', 'ice']
Style = Annotated[
    Literal['onsight', 'flash', 'redpoint', 'top_rope', 'hung', 'attempt'],
    Field(description=(
        'onsight: first try without knowing the route. flash: first try with advice. redpoint: clean after practice. '
        'top_rope: clean on top rope. hung: to the top with rests or falls. attempt: did not reach the top.'
    )),
]
Grade = Annotated[str, Field(description='French or Fontainebleau unless it can only be another system (5.10a, V5, VII+, WI4).')]
Aspect = Literal['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']
Share = Annotated[float, Field(ge=0, le=1)]


@reads
async def list_crags(ctx: Context, words: Annotated[str | None, Field(description='Part of the name of a crag or a route.')] = None) -> Any:
    """The user's crags with how many routes there are and how many they did."""
    found = await call(ctx, 'GET', '/api/climbing/crags/', query={'q': words})
    return [{name: value for name, value in crag.items() if name != 'photo'} for crag in found]


@reads
async def get_crag(ctx: Context, crag: UUID) -> Any:
    """One crag with its sectors, routes, topos and the user's ascents."""
    found = await call(ctx, 'GET', f'/api/climbing/crags/{crag}/')
    # Every route and ascent repeats the crag's name, which is above them already.
    for route in found.get('routes', []):
        route.pop('crag_name', None)
        route.pop('crag', None)
        route['ascents'] = [
            {name: ascent.get(name) for name in ('id', 'date', 'style', 'tries', 'partner', 'felt_grade', 'notes')}
            for ascent in route.get('ascents', [])
        ]
    return found


@writes
async def add_crag(
    ctx: Context, name: Annotated[str | None, Field(description='For a new place.')] = None,
    place: Annotated[UUID | None, Field(description='One of the places the user has.')] = None,
    latitude: Latitude | None = None, longitude: Longitude | None = None, approach: str | None = None,
    approach_minutes: Annotated[int | None, Field(ge=0)] = None, aspect: Aspect | None = None, rock: str | None = None,
    descent: str | None = None,
) -> Any:
    """Add a crag: one of the user's places, or a new one."""
    return await call(ctx, 'POST', '/api/climbing/crags/', body=given(
        name=name, location=place, latitude=latitude, longitude=longitude, approach=approach, approach_minutes=approach_minutes,
        aspect=aspect, rock=rock, descent=descent,
    ))


@writes
async def add_sector(ctx: Context, crag: UUID, name: str, notes: str | None = None) -> Any:
    """Add a sector to a crag."""
    return await call(ctx, 'POST', '/api/climbing/sectors/', body=given(crag=crag, name=name, notes=notes))


class NewRoute(BaseModel):
    name: str
    grade: Grade | None = None
    discipline: Discipline = 'sport'
    length: Annotated[int | None, Field(ge=0, description='Meters.')] = None
    pitches: Annotated[int | None, Field(ge=0)] = None
    bolts: Annotated[int | None, Field(ge=0)] = None
    stars: Annotated[int | None, Field(ge=0, le=5)] = None
    notes: str | None = None
    is_project: bool = False
    sector: Annotated[UUID | None, Field(description='The id of a sector of this crag.')] = None


@writes
async def add_routes(ctx: Context, crag: UUID, routes: Annotated[list[NewRoute], Field(min_length=1, max_length=300)]) -> Any:
    """Add routes to a crag, in the order they are on the wall. All are added, or none when one is wrong."""
    added = await call(ctx, 'POST', '/api/climbing/routes/add-many/', body={
        'crag': str(crag), 'routes': [route.model_dump(mode='json', exclude_none=True) for route in routes],
    })
    return [{name: route.get(name) for name in ('id', 'name', 'grade', 'grade_system')} for route in added]


@overwrites
async def update_route(
    ctx: Context, route: UUID, name: str | None = None, grade: Grade | None = None, discipline: Discipline | None = None,
    length: int | None = None, pitches: int | None = None, bolts: int | None = None,
    stars: Annotated[int | None, Field(ge=0, le=5)] = None, notes: str | None = None, is_project: bool | None = None,
    sector: UUID | None = None,
) -> Any:
    """Change a route, or mark it as a project. What is left out stays as it is."""
    return await call(ctx, 'PATCH', f'/api/climbing/routes/{route}/', body=given(
        name=name, grade=grade, discipline=discipline, length=length, pitches=pitches, bolts=bolts, stars=stars, notes=notes,
        is_project=is_project, sector=sector,
    ))


@reads
async def list_routes(
    ctx: Context, words: str | None = None, crag: UUID | None = None, discipline: Discipline | None = None,
    only_projects: bool = False, page: Page = 1, page_size: PageSize = 50,
) -> Any:
    """Routes at all of the user's crags, with their ascents. only_projects lists what they want to climb."""
    return await call(ctx, 'GET', '/api/climbing/routes/', query={
        'q': words, 'crag': crag, 'discipline': discipline, 'projects': only_projects, 'page': page, 'page_size': page_size,
    })


@writes
async def log_ascent(
    ctx: Context, route: UUID, date: Day, style: Style, tries: Annotated[int | None, Field(ge=1)] = None,
    partner: str | None = None, felt_grade: str | None = None, rating: Annotated[int | None, Field(ge=1, le=5)] = None,
    notes: str | None = None, activity: Annotated[UUID | None, Field(description='The recording of that session.')] = None,
) -> Any:
    """Log an ascent or an attempt of a route."""
    return await call(ctx, 'POST', '/api/climbing/ascents/', body=given(
        route=route, date=date, style=style, tries=tries, partner=partner, felt_grade=felt_grade, rating=rating, notes=notes,
        activity=activity,
    ))


@reads
async def climbing_logbook(
    ctx: Context, year: int | None = None, crag: UUID | None = None, route: UUID | None = None, style: Style | None = None,
    page: Page = 1, page_size: PageSize = 50,
) -> Any:
    """The user's ascents and attempts, newest first."""
    return await call(ctx, 'GET', '/api/climbing/ascents/', query={
        'year': year, 'crag': crag, 'route': route, 'style': style, 'page': page, 'page_size': page_size,
    })


@reads
async def climbing_stats(ctx: Context, year: int | None = None) -> Any:
    """Climbing in numbers: days, meters, a grade pyramid, the hardest route, and every year."""
    return await call(ctx, 'GET', '/api/climbing/stats/', query={'year': year})


@writes
async def add_topo(
    ctx: Context, crag: UUID, photo: Annotated[UUID, Field(description="A photo of the crag's place; add one with add_photo.")],
    name: str | None = None, sector: UUID | None = None,
) -> Any:
    """Make a photo of a crag a topo, which routes are drawn on."""
    return await call(ctx, 'POST', '/api/climbing/topos/', body=given(crag=crag, image=photo, name=name, sector=sector))


class Mark(BaseModel):
    type: Literal['bolt', 'anchor', 'start', 'top', 'crux']
    x: Share
    y: Share


class RouteLine(BaseModel):
    route: UUID
    points: Annotated[list[tuple[Share, Share]], Field(description='[x, y] from bottom to top. 0,0 is the top left of the photo, 1,1 the bottom right.')]
    markers: list[Mark] = []


@overwrites
async def draw_topo(ctx: Context, topo: UUID, lines: list[RouteLine]) -> Any:
    """Replace every line on a topo. Read the crag first and send the lines that should stay too."""
    return await call(ctx, 'PUT', f'/api/climbing/topos/{topo}/lines/', body={'lines': [line.model_dump(mode='json') for line in lines]})
