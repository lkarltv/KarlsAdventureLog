"""Several activities shown as one adventure."""

from adventures.services.activities.line import activity_line, max_heart_rate, series
from adventures.services.day_plan.dates import visit_local_dates
from core.errors import ServiceError
from mountains.models import Epic, EpicPart

# So many points draw a whole epic well. Each activity gets its share, but never fewer than the least.
SERIES_POINTS = 6000
LEAST_POINTS = 500
# A trail walked in pieces over the years has no day 400: then the days are only counted.
LONGEST_TRIP_DAYS = 60


class EpicError(ServiceError):
    pass


def ordered_activities(epic):
    """Its activities in the order they were made."""
    return sorted(
        (part.activity for part in epic.parts.all()),
        key=lambda activity: (activity.start_date is None, activity.start_date, str(activity.pk)),
    )


def set_activities(epic, activities):
    """Make ``activities`` the ones of ``epic``. One that belongs to another epic is refused."""
    wanted = {activity.pk for activity in activities}
    taken = EpicPart.objects.filter(activity__in=wanted).exclude(epic=epic).select_related('epic', 'activity').first()
    if taken:
        raise EpicError(
            f'{taken.activity.name} is already part of {taken.epic.name}.', code='epic.activity_taken', status=409,
            extra={'activity': str(taken.activity_id), 'epic': str(taken.epic_id)},
        )
    epic.parts.exclude(activity__in=wanted).delete()
    present = set(epic.parts.values_list('activity', flat=True))
    EpicPart.objects.bulk_create(EpicPart(epic=epic, activity_id=pk) for pk in wanted - present)


def local_date(activity):
    """The day it started, where it was."""
    return visit_local_dates(activity.start_date, None, activity.timezone)[0] if activity.start_date else None


def totals(activities):
    def total(name):
        return sum(getattr(activity, name) or 0 for activity in activities)

    moving = [activity.moving_time.total_seconds() for activity in activities if activity.moving_time]
    dates = [activity.start_date for activity in activities if activity.start_date]
    return {
        'distance': total('distance'), 'elevation_gain': total('elevation_gain'), 'elevation_loss': total('elevation_loss'),
        'moving_seconds': sum(moving), 'calories': total('calories'),
        'highest': max((a.elev_high for a in activities if a.elev_high is not None), default=None),
        'start_date': min(dates, default=None), 'end_date': max(dates, default=None), 'count': len(activities),
    }


def days(activities):
    """
    The days of an epic with something on them. They are numbered by the calendar: after a rest day, day 3
    follows day 1, unless they are months apart. Activities without a date come last, without a number.
    """
    found = {}
    for activity in activities:
        found.setdefault(local_date(activity), []).append(activity)
    dated = sorted(day for day in found if day)
    one_trip = not dated or (dated[-1] - dated[0]).days < LONGEST_TRIP_DAYS
    return [
        {
            'number': ((day - dated[0]).days if one_trip else index) + 1 if day else None, 'date': day,
            'activities': [activity.pk for activity in found[day]], 'totals': totals(found[day]),
        }
        for index, day in enumerate([*dated, *([None] if None in found else [])])
    ]


def photos(epic):
    """
    The photos of the visits its activities belong to, in the order of those. Each has the ids of the
    activities of its visit in ``epic_activities``.
    """
    visits = {}
    for activity in ordered_activities(epic):
        if activity.visit_id:
            visits.setdefault(activity.visit_id, []).append(activity)
    found = []
    for activities in visits.values():
        for photo in activities[0].visit.images.all():
            photo.epic_activities = [activity.pk for activity in activities]
            found.append(photo)
    return found


def cover(epic):
    """The chosen photo, as long as it is still one of its own, else the cover of one of its activities, else the first."""
    found = photos(epic)
    chosen = next((photo for photo in found if photo.pk == epic.cover_image_id), None)
    return chosen or next((photo for photo in found if photo.is_primary), None) or next(iter(found), None)


def epic_series(epic: Epic):
    """
    The tracks of an epic one after another, as one set of columns (``line.series``), and where each starts.

    Distance and time run on from one activity to the next. The nights between them do not count.
    """
    lines = [(activity, activity_line(activity)) for activity in ordered_activities(epic)]
    lines = [(activity, line) for activity, line in lines if line is not None and len(line)]
    if not lines:
        return None
    most = max(LEAST_POINTS, SERIES_POINTS // len(lines))
    timed = all(line.timed for _, line in lines)
    columns, parts, distance, seconds = {}, [], 0.0, 0.0
    for activity, line in lines:
        part = _thinned(series(line), most)
        parts.append({'activity': activity.pk, 'name': activity.name, 'start': len(columns.get('distance', ()))})
        part['distance'] = [round(value + distance, 1) for value in part['distance']]
        distance = part['distance'][-1]
        if timed:
            part['seconds'] = [value + seconds for value in part['seconds']]
            seconds = part['seconds'][-1]
        for name, values in part.items():
            columns.setdefault(name, []).extend(values)
    if not timed:
        columns['seconds'] = [None] * len(columns['distance'])
    return {**columns, 'parts': parts, 'max_heart_rate': max_heart_rate(epic.user)}


def _thinned(columns, most):
    count = len(columns['distance'])
    if count <= most:
        return columns
    kept = [round(index * (count - 1) / (most - 1)) for index in range(most)]
    return {name: [values[index] for index in kept] for name, values in columns.items()}
