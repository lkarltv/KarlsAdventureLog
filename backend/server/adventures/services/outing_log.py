"""Your own activities as a log: searched, filtered and totalled, without their tracks."""

from django.db.models import Count, F, Max, Q, Sum

from adventures.models import Activity

ORDERINGS = {
    '-start_date': F('start_date').desc(nulls_last=True),
    'start_date': F('start_date').asc(nulls_last=True),
    '-distance': F('distance').desc(nulls_last=True),
    '-elevation_gain': F('elevation_gain').desc(nulls_last=True),
    '-elev_high': F('elev_high').desc(nulls_last=True),
    '-moving_time': F('moving_time').desc(nulls_last=True),
}


def logged_activities(user):
    """
    Everything ``user`` recorded: on their visits, and on trip days until it is copied onto a visit
    (the copy counts then, so an outing is never counted twice).
    """
    return Activity.objects.filter(user=user, promoted_activity__isnull=True)


def filter_activities(rows, *, q='', sport_types=(), year=None, since=None, until=None, ordering='-start_date'):
    if q:
        rows = rows.filter(Q(name__icontains=q) | Q(visit__location__name__icontains=q) | Q(grade__iexact=q))
    if sport_types:
        rows = rows.filter(sport_type__in=sport_types)
    if year:
        rows = rows.filter(start_date__year=year)
    if since:
        rows = rows.filter(start_date__date__gte=since)
    if until:
        rows = rows.filter(start_date__date__lte=until)
    return rows.order_by(ORDERINGS[ordering], 'id')


def one_per_epic(rows):
    """``rows`` with only the latest of each epic (``mountains``), standing for the whole of it."""
    latest, others = {}, []
    grouped = rows.filter(epic_part__isnull=False).order_by(ORDERINGS['-start_date'], 'id')
    for pk, epic in grouped.values_list('pk', 'epic_part__epic'):
        if latest.setdefault(epic, pk) != pk:
            others.append(pk)
    return rows.exclude(pk__in=others)


def activity_totals(rows):
    totals = rows.order_by().aggregate(
        count=Count('pk'), distance=Sum('distance'), elevation_gain=Sum('elevation_gain'),
        moving_time=Sum('moving_time'), highest=Max('elev_high'),
    )
    return {**totals, 'distance': totals['distance'] or 0, 'elevation_gain': totals['elevation_gain'] or 0}


def activity_facets(rows):
    """What the log can be narrowed by: the sports in it, most used first, and its years, newest first."""
    rows = rows.order_by()
    sports = rows.values('sport_type').annotate(count=Count('pk')).order_by('-count', 'sport_type')
    years = rows.filter(start_date__isnull=False).values_list('start_date__year', flat=True).distinct()
    return {'sport_types': list(sports), 'years': sorted(set(years), reverse=True)}
