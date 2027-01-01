"""Several recordings shown as one outing."""

from adventures.services.activities.line import activity_line, max_heart_rate, series
from mountains.models import Traverse


def ordered_activities(traverse):
    """Its recordings in the order they were made."""
    return sorted(
        traverse.activities.all(), key=lambda activity: (activity.start_date is None, activity.start_date, str(activity.pk)),
    )


def traverse_totals(activities):
    def total(name):
        return sum(getattr(activity, name) or 0 for activity in activities)

    moving = [activity.moving_time.total_seconds() for activity in activities if activity.moving_time]
    dates = [activity.start_date for activity in activities if activity.start_date]
    return {
        'distance': total('distance'), 'elevation_gain': total('elevation_gain'), 'elevation_loss': total('elevation_loss'),
        'moving_seconds': sum(moving), 'highest': max((a.elev_high for a in activities if a.elev_high is not None), default=None),
        'start_date': min(dates, default=None), 'end_date': max(dates, default=None), 'count': len(activities),
    }


def traverse_series(traverse: Traverse):
    """
    The tracks of a traverse one after another, as one set of columns (``line.series``), and where each starts.

    Distance and time run on from one recording to the next. The nights between them do not count.
    """
    columns, parts = {}, []
    distance, seconds, timed = 0.0, 0.0, True
    for activity in ordered_activities(traverse):
        line = activity_line(activity)
        if line is None or len(line) == 0:
            continue
        part = series(line)
        timed = timed and line.timed
        parts.append({'activity': activity.pk, 'name': activity.name, 'start': len(columns.get('distance', ()))})
        part['distance'] = [round(value + distance, 1) for value in part['distance']]
        distance = part['distance'][-1]
        if timed:
            part['seconds'] = [value + seconds for value in part['seconds']]
            seconds = part['seconds'][-1]
        for name, values in part.items():
            columns.setdefault(name, []).extend(values)
    if not columns:
        return None
    if not timed:
        columns['seconds'] = [None] * len(columns['distance'])
    return {**columns, 'parts': parts, 'max_heart_rate': max_heart_rate(traverse.user)}
