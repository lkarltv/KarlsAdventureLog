"""A stored recording as one line you can ask questions of: where at this time, how far from that point."""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from math import cos, hypot, radians

from django.db.models import Max

from .reading import read_track

METERS_PER_DEGREE = 111_195.0
# Enough to draw and to measure against: a long day is a point every ten meters or so.
MAX_POINTS = 2000


@dataclass
class TrackLine:
    """Parallel lists, one entry per kept point. ``time`` is epoch seconds; ``distance`` meters from the start."""

    lat: list = field(default_factory=list)
    lon: list = field(default_factory=list)
    ele: list = field(default_factory=list)
    time: list = field(default_factory=list)
    distance: list = field(default_factory=list)
    heart_rate: list = field(default_factory=list)
    cadence: list = field(default_factory=list)

    def __len__(self):
        return len(self.lat)

    @property
    def timed(self):
        return bool(self.time) and all(moment is not None for moment in self.time)

    @property
    def start(self):
        return datetime.fromtimestamp(self.time[0], timezone.utc) if self.timed else None

    @property
    def end(self):
        return datetime.fromtimestamp(self.time[-1], timezone.utc) if self.timed else None

    def nearest(self, lat, lon):
        """``(index, meters)`` of the point closest to a position."""
        east = METERS_PER_DEGREE * cos(radians(lat))
        best, best_square = 0, float('inf')
        for index, (a, b) in enumerate(zip(self.lat, self.lon)):
            dy, dx = (a - lat) * METERS_PER_DEGREE, (b - lon) * east
            square = dy * dy + dx * dx
            if square < best_square:
                best, best_square = index, square
        return best, best_square ** 0.5

    def at(self, moment: datetime, margin=timedelta(0)):
        """
        ``(lat, lon, distance)`` at a time, between the two points around it. Up to ``margin`` before the
        start or after the end counts as the start or the end; None beyond that.
        """
        if not self.timed:
            return None
        when = moment.timestamp()
        slack = margin.total_seconds()
        if when < self.time[0] - slack or when > self.time[-1] + slack:
            return None
        when = min(max(when, self.time[0]), self.time[-1])
        after = min(bisect_left(self.time, when), len(self) - 1)
        before = max(after - 1, 0)
        span = self.time[after] - self.time[before]
        part = (when - self.time[before]) / span if span > 0 else 0

        def between(values):
            return values[before] + (values[after] - values[before]) * part

        return between(self.lat), between(self.lon), between(self.distance)


def line_of(track) -> TrackLine:
    """A ``Track`` as a line of at most ``MAX_POINTS`` points; distances are measured over all of them."""
    points = track.points
    line = TrackLine()
    step = max(1, len(points) / MAX_POINTS)
    travelled, previous, wanted = 0.0, None, 0.0
    for index, point in enumerate(points):
        if previous is not None:
            travelled += hypot(
                (point.lat - previous.lat) * METERS_PER_DEGREE,
                (point.lon - previous.lon) * METERS_PER_DEGREE * cos(radians(point.lat)),
            )
        previous = point
        if index < wanted and index != len(points) - 1:
            continue
        wanted += step
        line.lat.append(point.lat)
        line.lon.append(point.lon)
        line.ele.append(point.ele)
        line.time.append(point.time.timestamp() if point.time else None)
        line.distance.append(travelled)
        line.heart_rate.append(point.heart_rate)
        line.cadence.append(point.cadence)
    return line


def activity_line(activity) -> TrackLine | None:
    """The line of a saved activity, or None when it has no track that can be read."""
    if not activity.gpx_file:
        return None
    from .errors import UnreadableTrackError

    try:
        with activity.gpx_file.open('rb') as stored:
            line = line_of(read_track(stored))
    except (UnreadableTrackError, OSError):
        return None
    _match_total(line, activity.distance)
    return line


def _match_total(line, total):
    """
    Stretch the distances to the activity's own total. A watch smooths its GPS or counts strides, so
    its kilometers are not those between the points, and one activity must not show two totals.
    """
    measured = line.distance[-1] if len(line) else 0
    if total and measured and 0.7 < total / measured < 1.3:
        line.distance = [meters * total / measured for meters in line.distance]


# Speed over a single GPS second is noise.
_SPEED_WINDOW_SECONDS = 30


def speeds(line: TrackLine) -> list:
    """Speed in m/s at every point, over about half a minute each side; all None without times."""
    if not line.timed:
        return [None] * len(line)
    result, first, last = [], 0, 0
    for index, when in enumerate(line.time):
        while line.time[first] < when - _SPEED_WINDOW_SECONDS and first < index:
            first += 1
        while last < len(line) - 1 and line.time[last] < when + _SPEED_WINDOW_SECONDS:
            last += 1
        span = line.time[last] - line.time[first]
        result.append(round((line.distance[last] - line.distance[first]) / span, 2) if span > 0 else 0.0)
    return result


# A strap that slips reads far above any heart.
_HIGHEST_HEART_RATE = 230


def max_heart_rate(user) -> int | None:
    """The maximum heart rate of ``user``: the one they set, else the highest they ever recorded."""
    from adventures.models import Activity

    if user.max_heart_rate:
        return user.max_heart_rate
    highest = Activity.objects.filter(
        user=user, max_heart_rate__lte=_HIGHEST_HEART_RATE,
    ).aggregate(highest=Max('max_heart_rate'))['highest']
    return round(highest) if highest else None


def series(line: TrackLine) -> dict:
    """The line as columns for charts: the same position in every list is the same moment."""
    return {
        'latitude': line.lat, 'longitude': line.lon, 'distance': [round(value, 1) for value in line.distance],
        'seconds': [moment - line.time[0] if line.timed else None for moment in line.time],
        'elevation': line.ele, 'heart_rate': line.heart_rate, 'cadence': line.cadence, 'speed': speeds(line),
    }
