"""
Talking to the user's own Immich server.

Immich 3.2 replaced its flat search fields and page numbers with a ``filter`` and a ``cursor``, refuses
a request that mixes the two, and deprecates the old ones in 4. An older server would quietly ignore a
``filter`` and answer with the whole library. So the server is asked its version, and gets exactly one form.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import quote

import requests
from django.core.cache import cache

from core.errors import ServiceError
from core.net import self_hosted_session

logger = logging.getLogger(__name__)

# Seconds to wait for list and search calls; large libraries can be slow.
REQUEST_TIMEOUT = 30
VISIBILITY = 'timeline'
FILTER_SEARCH = (3, 2)
PATCH_ASSETS = (4, 0)
_VERSION_CACHE_SECONDS = 60 * 60
# A cursor of ours for a server that still pages by number.
_PAGE_CURSOR = 'page:'


class ImmichError(ServiceError):
    """Immich could not be reached, or refused a request."""


def immich_get(url, **kwargs):
    """GET from an Immich server the user configured. Never dials a metadata or link-local address."""
    with self_hosted_session() as session:
        return session.get(url, **kwargs)


def immich_post(url, **kwargs):
    with self_hosted_session() as session:
        return session.post(url, **kwargs)


def _headers(integration):
    return {'x-api-key': integration.api_key}


def server_version(integration):
    """``(major, minor)`` of the server, or ``(0, 0)`` when it does not say."""
    key = f'immich-version:{integration.pk}:{integration.server_url}'
    version = cache.get(key)
    if version is None:
        try:
            answer = immich_get(
                f'{integration.server_url}/server/version', headers=_headers(integration), timeout=10,
            ).json()
            version = (int(answer['major']), int(answer['minor']))
        except (requests.RequestException, ValueError, KeyError, TypeError):
            logger.warning('Could not read the version of an Immich server')
            return (0, 0)
        cache.set(key, version, _VERSION_CACHE_SECONDS)
    return tuple(version)


@dataclass
class AssetPage:
    items: list
    # Send it back for the next page; None on the last one.
    cursor: str | None


def _iso(moment):
    return moment.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')


def search_assets(
    integration, *, query=None, after: datetime | None = None, before: datetime | None = None, album=None,
    types=(), from_camera=False, with_exif=False, size=250, cursor=None, page=None,
) -> AssetPage:
    """
    One page of the photos on the user's timeline, newest first, or best match first for a ``query``.

    ``after`` and ``before`` are aware datetimes; ``before`` itself is left out. ``from_camera`` leaves out
    pictures without a camera in them, such as screenshots (Immich 3.2 and later; older ones return them).
    Never read on just to count: smart search ranks the whole library, so any text "matches" all of it.
    """
    if server_version(integration) >= FILTER_SEARCH and page is None and not (cursor or '').startswith(_PAGE_CURSOR):
        body = {'size': size, 'filter': _filter(after, before, album, types, from_camera)}
        if cursor:
            body['cursor'] = cursor
    else:
        page = int(page or (cursor or '').removeprefix(_PAGE_CURSOR) or 1)
        body = {'size': size, 'page': page, 'visibility': VISIBILITY}
        if after:
            body['takenAfter'] = _iso(after)
        if before:
            body['takenBefore'] = _iso(before)
        if album:
            body['albumIds'] = [album]
        if len(types) == 1:
            body['type'] = types[0]
    if query:
        body['query'] = query
    if with_exif:
        body['withExif'] = True
    kind = 'smart' if query else 'metadata'
    try:
        response = immich_post(
            f'{integration.server_url}/search/{kind}', headers=_headers(integration), json=body, timeout=REQUEST_TIMEOUT,
        )
        answer = response.json()
    except (requests.ConnectionError, requests.Timeout) as error:
        raise ImmichError('The Immich server is down or unreachable.', code='immich.server_down', status=503) from error
    except ValueError as error:
        raise ImmichError('Immich sent an answer that could not be read.', code='immich.search_failed', status=502) \
            from error
    if not response.ok:
        logger.warning('Immich search failed: status=%s response=%s', response.status_code, answer)
        raise ImmichError('Immich refused the search.', code='immich.search_failed', status=502)
    assets = answer.get('assets') if isinstance(answer, dict) else None
    assets = assets if isinstance(assets, dict) else {}
    following = assets.get('nextCursor') if 'filter' in body else None
    if 'filter' not in body and assets.get('nextPage'):
        following = f'{_PAGE_CURSOR}{page + 1}'
    return AssetPage(items=assets.get('items') or [], cursor=following)


def _filter(after, before, album, types, from_camera):
    wanted = {'visibility': {'eq': VISIBILITY}}
    taken = {}
    if after:
        taken['gte'] = _iso(after)
    if before:
        taken['lt'] = _iso(before)
    if taken:
        wanted['takenAt'] = taken
    if album:
        wanted['albumIds'] = {'any': [album]}
    if types:
        wanted['type'] = {'in': list(types)}
    if from_camera:
        wanted['make'] = {'ne': None}
    return wanted


def set_location(integration, asset_id, lat, lon):
    """Write a position to a photo in Immich itself. Needs a key with the ``asset.update`` permission."""
    method = 'PATCH' if server_version(integration) >= PATCH_ASSETS else 'PUT'
    try:
        with self_hosted_session() as session:
            response = session.request(
                method, f'{integration.server_url}/assets/{quote(str(asset_id), safe="")}',
                headers=_headers(integration), json={'latitude': lat, 'longitude': lon}, timeout=REQUEST_TIMEOUT,
            )
    except (requests.ConnectionError, requests.Timeout) as error:
        raise ImmichError('The Immich server is down or unreachable.', code='immich.server_down', status=503) from error
    if response.status_code == 403:
        raise ImmichError(
            'Your Immich key may not change photos. Give it the asset.update permission.',
            code='immich.write_forbidden', status=403,
        )
    if not response.ok:
        logger.warning('Immich did not save a location: status=%s', response.status_code)
        raise ImmichError('Immich did not save the location.', code='immich.write_failed', status=502)


def asset_position(asset):
    """``(lat, lon)`` from a photo's own metadata, or None."""
    exif = asset.get('exifInfo') or {}
    lat, lon = exif.get('latitude'), exif.get('longitude')
    # Cameras without a fix write 0, 0.
    if lat is None or lon is None or (lat == 0 and lon == 0):
        return None
    return float(lat), float(lon)


def asset_moment(asset):
    """When a photo was taken, as an aware datetime, or None."""
    raw = asset.get('fileCreatedAt')
    try:
        moment = datetime.fromisoformat(str(raw).replace('Z', '+00:00'))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
