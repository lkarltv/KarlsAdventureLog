"""The time zone at a point on earth, from a boundary map that ships with the app (no network)."""

from tzfpy import get_tz

from core.timezones import TIMEZONES

_KNOWN = frozenset(TIMEZONES)


def timezone_at(lat, lon):
    """The IANA zone at a point, or None at sea and where the app does not know the zone."""
    zone = get_tz(float(lon), float(lat))
    return zone if zone in _KNOWN and not zone.startswith('Etc/') else None
