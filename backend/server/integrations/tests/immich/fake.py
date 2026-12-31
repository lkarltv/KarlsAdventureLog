"""
A stand-in Immich server for tests, as strict as the real one about what this app sends.

Checked against the OpenAPI definition of Immich 4.0.1: 3.2 and later refuse a search that mixes the
``filter`` form with the deprecated flat fields, and 4 only changes photos with PATCH.
"""

import base64
import json
import re
from datetime import datetime
from unittest.mock import patch

import requests

NEW_FIELDS = {'filter', 'orderBy', 'cursor'}
SHARED_FIELDS = {'size', 'query', 'language', 'withExif', 'withPeople', 'withStacked', 'queryAssetId'}
FLAT_FIELDS = {'page', 'visibility', 'takenAfter', 'takenBefore', 'albumIds', 'type'}
FILTERS = {'visibility', 'takenAt', 'albumIds', 'type', 'make'}
PIXEL = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=='
)
VIDEO = bytes(range(256)) * 16


def asset(asset_id, taken, *, kind='IMAGE', lat=None, lon=None, make='Canon', albums=()):
    return {
        'id': asset_id, 'type': kind, 'fileCreatedAt': taken, 'originalFileName': f'{asset_id}.jpg',
        'visibility': 'timeline', 'exifInfo': {'latitude': lat, 'longitude': lon, 'make': make}, 'albums': list(albums),
    }


def _moment(text):
    return datetime.fromisoformat(text.replace('Z', '+00:00'))


class FakeImmich:
    def __init__(self, assets=(), version=(4, 0, 1), may_write=True):
        self.assets = list(assets)
        self.version = version
        self.may_write = may_write
        self.calls = []

    def handle(self, method, path, body=None, headers=None):
        """``(status, content type, bytes, extra headers)`` for one request."""
        self.calls.append((method, path, body))
        path = path.split('?')[0].removeprefix('/api')
        if path == '/server/version':
            return self._json(dict(zip(('major', 'minor', 'patch'), self.version)))
        if path == '/users/me':
            return self._json({'id': 'u', 'email': 'a@b.c', 'name': 'A', 'isAdmin': True, 'createdAt': 'x'})
        if path == '/albums':
            return self._json([])
        if path in ('/search/metadata', '/search/smart') and method == 'POST':
            return self._search(body)
        found = re.fullmatch(r'/assets/([^/]+)(/thumbnail|/video/playback)?', path)
        item = next((a for a in self.assets if found and a['id'] == found.group(1)), None)
        if item is None:
            return self._json({'message': 'Not found'}, 404)
        if found.group(2) == '/thumbnail':
            return 200, 'image/png', PIXEL, {}
        if found.group(2) == '/video/playback':
            asked = re.fullmatch(r'bytes=(\d+)-(\d*)', (headers or {}).get('Range', ''))
            if not asked:
                return 200, 'video/mp4', VIDEO, {'Accept-Ranges': 'bytes'}
            first, last = int(asked.group(1)), int(asked.group(2) or len(VIDEO) - 1)
            return 206, 'video/mp4', VIDEO[first:last + 1], {'Content-Range': f'bytes {first}-{last}/{len(VIDEO)}'}
        if method == 'GET':
            return self._json(item)
        if method != ('PATCH' if self.version >= (4,) else 'PUT'):
            return self._json({'message': f'Cannot {method} {path}'}, 404)
        if not self.may_write:
            return self._json({'message': 'Missing required permission: asset.update'}, 403)
        item['exifInfo'].update(body)
        return self._json(item)

    @staticmethod
    def _json(value, status=200):
        return status, 'application/json', json.dumps(value).encode(), {}

    def _search(self, body):
        sent = set(body)
        if self.version < (3, 2):
            sent -= NEW_FIELDS  # Unknown fields are dropped without a word.
        elif sent & NEW_FIELDS and sent & FLAT_FIELDS:
            return self._json({'message': 'Deprecated field cannot be combined with filter/cursor'}, 400)
        if sent - NEW_FIELDS - SHARED_FIELDS - FLAT_FIELDS or set(body.get('filter', {})) - FILTERS:
            return self._json({'message': 'Unknown field'}, 400)
        rules = body.get('filter', {}) if 'filter' in sent else {}
        taken = rules.get('takenAt', {})
        after, before = taken.get('gte') or body.get('takenAfter'), taken.get('lt') or body.get('takenBefore')
        albums = rules.get('albumIds', {}).get('any') or body.get('albumIds')
        types = rules.get('type', {}).get('in') or ([body['type']] if body.get('type') else None)
        found = [
            a for a in sorted(self.assets, key=lambda a: a['fileCreatedAt'], reverse=True)
            if (not after or _moment(a['fileCreatedAt']) >= _moment(after))
            and (not before or _moment(a['fileCreatedAt']) < _moment(before))
            and (not albums or set(albums) & set(a['albums']))
            and (not types or a['type'] in types)
            and ('make' not in rules or a['exifInfo']['make'] is not None)
        ]
        size = body.get('size', 250)
        start = int(body['cursor']) if 'cursor' in sent else (body.get('page', 1) - 1) * size
        more = start + size < len(found)
        answer = {'items': found[start:start + size], 'nextPage': None, 'nextCursor': None}
        if more and sent & NEW_FIELDS:
            answer['nextCursor'] = str(start + size)
        elif more:
            answer['nextPage'] = str(body.get('page', 1) + 1)
        return self._json({'assets': answer})

    # -- standing in for the network

    def patch(self):
        """Answer everything this app asks an Immich server, for as long as the patch lasts."""
        fake = self

        class Session(requests.Session):
            def request(self, method, url, headers=None, json=None, **kwargs):
                path = '/' + url.split('/', 3)[3]
                status, kind, content, extra = fake.handle(method.upper(), path, json, headers)
                response = requests.Response()
                response.status_code, response._content = status, content
                response.headers.update({'Content-Type': kind, 'Content-Length': str(len(content)), **extra})
                response.raw = _Raw(content)
                return response

        return _Patches([
            patch(target, Session) for target in (
                'integrations.services.immich.self_hosted_session',
                'adventures.services.images.metadata.self_hosted_session',
                'integrations.views.immich.streaming_self_hosted_session',
            )
        ])


class _Raw:
    def __init__(self, content):
        self.content = content

    def stream(self, size):
        yield self.content

    def close(self):
        pass

    def release_conn(self):
        pass


class _Patches:
    def __init__(self, patches):
        self.patches = patches

    def start(self):
        for item in self.patches:
            item.start()

    def stop(self):
        for item in self.patches:
            item.stop()
