"""A Garmin Connect that answers like the real Personal API, from a list of activities in memory."""

import io
import json
import zipfile
from urllib.parse import parse_qs, urlsplit

import requests

KEY, TOKEN = 'gk-valid', 'header.payload.signature'


def activity(garmin_id, start, kind='hiking', name='Riverton Hiking', **more):
    """One row of the activity search. ``start`` is UTC, as in ``2026-08-09 10:40:00``."""
    return {
        'activityId': garmin_id, 'activityName': name, 'startTimeGMT': start, 'activityType': {'typeKey': kind},
        'parentId': None, **more,
    }


def zipped(content, name='1_ACTIVITY.fit'):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as archive:
        archive.writestr(name, content)
    return out.getvalue()


class FakeGarmin:
    def __init__(self, activities=(), files=None):
        self.activities, self.files = list(activities), files or {}
        self.calls, self.key, self.busy = [], KEY, 0

    def handle(self, method, url, headers):
        """``(status, headers, body)`` for a request."""
        parts = urlsplit(url)
        self.calls.append(parts.path)
        if self.busy:
            self.busy -= 1
            return 429, {'Retry-After': '0'}, b''
        if parts.path.endswith('/personal-api-key/token'):
            assert method == 'POST'
            return (200, {}, TOKEN.encode()) if headers['Authorization'] == f'ApiKey {self.key}' else (401, {}, b'{}')
        if headers['Authorization'] != f'Bearer {TOKEN}':
            return 401, {}, b'{}'
        if parts.path.endswith('/activities/search/activities'):
            query = {name: values[0] for name, values in parse_qs(parts.query).items()}
            found = [a for a in self.activities if a['startTimeGMT'][:10] >= query['startDate']]
            found.sort(key=lambda a: a['startTimeGMT'], reverse=True)
            start, limit = int(query['start']), int(query['limit'])
            return 200, {'Content-Type': 'application/json'}, json.dumps(found[start:start + limit]).encode()
        content = self.files.get(int(parts.path.rsplit('/', 1)[-1]))
        return (200, {'Content-Type': 'application/x-zip-compressed'}, content) if content else (404, {}, b'')

    def request(self, method, url, params=None, headers=None, **options):
        """In the place of ``requests.Session.request``."""
        status, answered, body = self.handle(method, requests.Request(method, url, params=params).prepare().url, headers)
        response = requests.Response()
        response.status_code, response._content = status, body
        response.headers.update(answered)
        return response
