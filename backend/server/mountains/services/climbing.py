"""Crags and the logbook: what changes more than one record, and the numbers over all of them."""

from __future__ import annotations

from collections import defaultdict

from django.db import transaction
from django.db.models import Max

from adventures.models import Location
from core.errors import ServiceError
from core.geo import make_point
from mountains.grades import ladder, read_grade
from mountains.models import SENDS, STYLE_ORDER, Ascent, ClimbingRoute, Crag, Topo, TopoLine


class ClimbingError(ServiceError):
    """A crag, topo or ascent that cannot be saved as asked."""


@transaction.atomic
def create_crag(user, fields, *, location=None, name='', latitude=None, longitude=None) -> Crag:
    """Make one of the user's places a crag, or a new place called ``name``."""
    if location is None:
        location = Location(
            user=user, created_by=user, name=name.strip(), coordinates=make_point(longitude, latitude),
        )
        location.save()
    elif Crag.objects.filter(location=location).exists():
        raise ClimbingError('This place is already a crag.', code='conflict', status=409)
    return Crag.objects.create(user=user, location=location, **fields)


def next_position(rows):
    return (rows.order_by().aggregate(last=Max('position'))['last'] or 0) + 1


@transaction.atomic
def add_routes(crag, rows) -> list[ClimbingRoute]:
    """Add several routes, after the ones the crag has, in the order given."""
    position = next_position(crag.routes)
    return [
        ClimbingRoute.objects.create(crag=crag, **{'position': position + offset, **row})
        for offset, row in enumerate(rows)
    ]


@transaction.atomic
def add_topo(crag, image, **fields) -> Topo:
    if image.content_object != crag.location:
        raise ClimbingError('Add the photo to the crag first: it has to be one of its photos.', code='climbing.not_a_photo_of_the_crag')
    if image.is_video:
        raise ClimbingError('Routes cannot be drawn on a video.', code='climbing.not_a_photo_of_the_crag')
    if Topo.objects.filter(image=image).exists():
        raise ClimbingError('This photo is already a topo.', code='conflict', status=409)
    return Topo.objects.create(crag=crag, image=image, **{'position': next_position(crag.topos), **fields})


@transaction.atomic
def draw_lines(topo, lines) -> Topo:
    """Replace everything drawn on ``topo``. A route has one line on it."""
    routes = [line['route'] for line in lines]
    if any(route.crag_id != topo.crag_id for route in routes):
        raise ClimbingError('A topo shows only routes of its own crag.', code='climbing.other_crag')
    if len({route.pk for route in routes}) < len(routes):
        raise ClimbingError('A route can be drawn once on a topo.', code='climbing.drawn_twice')
    topo.lines.all().delete()
    TopoLine.objects.bulk_create([TopoLine(topo=topo, **line) for line in lines])
    topo.save(update_fields=['updated_at'])
    return topo


@transaction.atomic
def log_ascent(fields) -> Ascent:
    """Log an ascent. A project that is done is no longer a project."""
    ascent = Ascent.objects.create(**fields)
    if ascent.style in SENDS and ascent.route.is_project:
        ClimbingRoute.objects.filter(pk=ascent.route_id).update(is_project=False)
        ascent.route.is_project = False
    return ascent


def best_style(ascents):
    """The best way a route was climbed among ``ascents``, or None."""
    styles = {ascent.style for ascent in ascents}
    return next((style for style in STYLE_ORDER if style in styles), None)


def climbing_stats(user, *, year=None, disciplines=()):
    """
    The logbook in numbers: totals, a pyramid per grade scale, and each year.

    A pyramid counts every route once, at the best style it was climbed in, on the scale its grade is
    compared on (``grades.ladder``): Yosemite and UIAA routes stand among the French ones.
    """
    ascents = Ascent.objects.filter(route__crag__user=user).select_related('route__crag__location')
    if disciplines:
        ascents = ascents.filter(route__discipline__in=disciplines)
    everything = list(ascents)
    chosen = [ascent for ascent in everything if year is None or ascent.date.year == year]
    by_year = defaultdict(list)
    for ascent in everything:
        by_year[ascent.date.year].append(ascent)
    projects = ClimbingRoute.objects.filter(crag__user=user, is_project=True)
    if disciplines:
        projects = projects.filter(discipline__in=disciplines)
    return {
        **_totals(chosen),
        'projects': projects.count(),
        'pyramids': _pyramids(chosen),
        'years': [{'year': found, **_totals(by_year[found])} for found in sorted(by_year, reverse=True)],
    }


def _totals(ascents):
    climbed = [ascent for ascent in ascents if ascent.style != Ascent.Style.ATTEMPT]
    return {
        'ascents': len(ascents),
        'days': len({ascent.date for ascent in ascents}),
        'routes_sent': len({ascent.route_id for ascent in ascents if ascent.style in SENDS}),
        'meters': sum(ascent.route.length or 0 for ascent in climbed),
    }


def _pyramids(ascents):
    by_route = defaultdict(list)
    for ascent in ascents:
        if ascent.route.grade:
            by_route[ascent.route_id].append(ascent)
    scales = defaultdict(dict)
    hardest = {}
    for climbs in by_route.values():
        style = best_style(climbs)
        if style == Ascent.Style.ATTEMPT:
            continue
        route = climbs[0].route
        system, grade, position = ladder(route.grade, route.grade_system)
        if position < 0:  # "other": no order to put it in
            continue
        step = scales[system].setdefault(
            position, {'grade': grade, **{name: 0 for name in STYLE_ORDER if name != Ascent.Style.ATTEMPT}},
        )
        step[style] += 1
        if style in SENDS and position > hardest.get(system, (-1,))[0]:
            ascent = min((climb for climb in climbs if climb.style in SENDS), key=lambda climb: climb.date)
            hardest[system] = (position, {
                'route': route.pk, 'name': route.name, 'grade': route.grade, 'grade_system': route.grade_system,
                'crag': route.crag_id, 'crag_name': route.crag.location.name, 'date': ascent.date, 'style': style,
            })
    return [
        {
            'system': system,
            'grades': [steps[position] for position in sorted(steps, reverse=True)],
            'hardest': hardest[system][1] if system in hardest else None,
        }
        for system, steps in sorted(scales.items(), key=lambda item: -len(item[1]))
    ]


def grade_fields(fields, instance=None):
    """Read the grade in ``fields`` the way it is stored, in place. Returns ``fields``."""
    if 'grade' not in fields and 'grade_system' not in fields:
        return fields
    grade = fields.get('grade', instance.grade if instance else '')
    discipline = fields.get('discipline', instance.discipline if instance else None)
    fields['grade'], fields['grade_system'] = read_grade(grade, fields.get('grade_system') or '', discipline)
    return fields
