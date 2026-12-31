"""
The user's crags in a whole-account backup.

A crag names its place by the place's number in the file, a topo its photo by its position among the
place's photos, and an ascent its recording by the visit and the position there.
"""

from adventures.models import ContentImage
from adventures.services.backup.extensions import BackupSection
from mountains.models import Ascent, ClimbingRoute, Crag, Sector, Topo, TopoLine

CRAG_FIELDS = ('approach', 'approach_minutes', 'descent', 'aspect', 'rock')
SECTOR_FIELDS = ('name', 'notes', 'position')
ROUTE_FIELDS = (
    'name', 'discipline', 'grade', 'grade_system', 'length', 'pitches', 'bolts', 'stars', 'notes', 'is_project', 'position',
)
ASCENT_FIELDS = ('style', 'tries', 'partner', 'felt_grade', 'rating', 'notes')
TOPO_FIELDS = ('name', 'position')
LINE_FIELDS = ('points', 'markers')


def _pick(row, fields):
    return {name: getattr(row, name) for name in fields}


def _known(data, fields):
    """The fields a file has; the rest keep the model's defaults."""
    return {name: data[name] for name in fields if name in data}


def export_climbing(exporter):
    places = exporter.export_ids['location']
    crags = Crag.objects.filter(user=exporter.user).select_related('location').prefetch_related(
        'sectors', 'routes__ascents', 'topos__lines',
    )
    return [
        _export_crag(exporter, crag)
        for crag in sorted(crags, key=lambda crag: places.get(crag.location_id, -1)) if crag.location_id in places
    ]


def _export_crag(exporter, crag):
    sectors, routes = list(crag.sectors.all()), list(crag.routes.all())
    sector_at = {sector.pk: index for index, sector in enumerate(sectors)}
    route_at = {route.pk: index for index, route in enumerate(routes)}
    return {
        'location_export_id': exporter.export_ids['location'][crag.location_id],
        **_pick(crag, CRAG_FIELDS),
        'sectors': [_pick(sector, SECTOR_FIELDS) for sector in sectors],
        'routes': [
            {
                **_pick(route, ROUTE_FIELDS),
                'sector': sector_at.get(route.sector_id),
                'ascents': [
                    {
                        'date': ascent.date.isoformat(), **_pick(ascent, ASCENT_FIELDS),
                        'activity': exporter.activity_refs.get(ascent.activity_id),
                    }
                    for ascent in route.ascents.order_by('date', 'created_at', 'pk')
                ],
            }
            for route in routes
        ],
        'topos': [
            {
                **_pick(topo, TOPO_FIELDS),
                'sector': sector_at.get(topo.sector_id),
                'image_index': exporter.image_refs[topo.image_id]['image_index'],
                'lines': [{**_pick(line, LINE_FIELDS), 'route': route_at[line.route_id]} for line in topo.lines.all()],
            }
            for topo in crag.topos.all() if topo.image_id in exporter.image_refs
        ],
    }


def restore_climbing(restorer, rows):
    for data in rows:
        place_id = data.get('location_export_id')
        location = restorer.locations.get(place_id)
        if location is None or Crag.objects.filter(location=location).exists():
            continue
        crag = Crag.objects.create(user=restorer.user, location=location, **_known(data, CRAG_FIELDS))
        sectors = [Sector.objects.create(crag=crag, **_known(row, SECTOR_FIELDS)) for row in data.get('sectors') or []]
        routes = [_restore_route(restorer, crag, sectors, row) for row in data.get('routes') or []]
        photos = restorer.images['location'].get(place_id, [])
        for row in data.get('topos') or []:
            photo = _at(photos, row.get('image_index'))
            if isinstance(photo, ContentImage):
                topo = Topo.objects.create(
                    crag=crag, image=photo, sector=_at(sectors, row.get('sector')), **_known(row, TOPO_FIELDS),
                )
                TopoLine.objects.bulk_create([
                    TopoLine(topo=topo, route=routes[line['route']], **_known(line, LINE_FIELDS))
                    for line in row.get('lines') or [] if _at(routes, line.get('route'))
                ])
    restorer.summary['crags'] = len(rows)


def _restore_route(restorer, crag, sectors, data):
    route = ClimbingRoute.objects.create(crag=crag, sector=_at(sectors, data.get('sector')), **_known(data, ROUTE_FIELDS))
    for row in data.get('ascents') or []:
        Ascent.objects.create(
            route=route, date=row['date'], activity=restorer.activities.get(tuple(row.get('activity') or ())),
            **_known(row, ASCENT_FIELDS),
        )
    return route


def _at(rows, index):
    return rows[index] if isinstance(index, int) and 0 <= index < len(rows) else None


CLIMBING = BackupSection(export=export_climbing, restore=restore_climbing)
