"""
Garmin Connect's Personal API: reading one's own activities with the key made on its website
(Settings > Personal API Key). The key is swapped for a token that lasts a day; there is nothing to
refresh. It can only read.
"""

import io
import json
import logging
import time
import zipfile
from datetime import datetime, timezone

import requests
from django.conf import settings

from integrations.errors import IntegrationError

logger = logging.getLogger(__name__)

TOKEN_PATH = '/personalapitoken-service/personal-api/personal-api-key/token'
SEARCH_PATH = '/activitylist-service/activities/search/activities'
DOWNLOAD_PATH = '/download-service/files/activity/{id}'
TIMEOUT = (10, 60)
# Garmin answers with an error above this.
PAGE_SIZE = 100
# Garmin names no limits: it says how long to wait. Longer than this is for the next sync.
LONGEST_WAIT = 60
TRIES = 4
LARGEST_FILE = 100 * 1024 * 1024
FILE_ENDINGS = ('.fit', '.tcx', '.gpx')


def key_refused():
    return IntegrationError(
        'Garmin does not accept this key. If it has expired, make a new one in Garmin Connect.',
        code='garmin.key_refused', status=400,
    )


def _unreachable():
    return IntegrationError('Garmin Connect could not be reached. Try again later.', code='garmin.unreachable', status=503)


class GarminConnect:
    """One session with one key."""

    def __init__(self, api_key):
        self.api_key = api_key
        self._token = None
        self._session = requests.Session()

    def _send(self, method, path, **options):
        """A request that waits as long as Garmin asks, a few times over."""
        for attempt in range(TRIES):
            try:
                response = self._session.request(
                    method, settings.GARMIN_API_URL + path, timeout=TIMEOUT, allow_redirects=False, **options,
                )
            except requests.RequestException as error:
                logger.warning('Garmin Connect could not be reached: %s', type(error).__name__)
                raise _unreachable() from error
            if response.status_code != 429 and response.status_code < 500:
                return response
            wait = _wait(response, attempt)
            if attempt == TRIES - 1 or wait > LONGEST_WAIT:
                break
            time.sleep(wait)
        if response.status_code == 429:
            raise IntegrationError(
                'Garmin asks for a break. The rest follows with the next sync.', code='garmin.busy', status=503,
            )
        raise _unreachable()

    def connect(self):
        """Swap the key for a token. Raises ``garmin.key_refused``."""
        response = self._send('POST', TOKEN_PATH, headers={'Authorization': f'ApiKey {self.api_key}', 'Accept': '*/*'})
        token = response.text.strip().strip('"')
        if response.status_code in (400, 401, 403, 404):
            raise key_refused()
        if response.status_code >= 300 or not token or any(c.isspace() for c in token):
            raise _unreachable()
        self._token = token

    def _get(self, path, accept, params=None):
        for fresh in (self._token is None, True):
            if fresh:
                self.connect()
            response = self._send(
                'GET', path, params=params, headers={'Authorization': f'Bearer {self._token}', 'Accept': accept},
            )
            if response.status_code not in (401, 403):
                return response
        raise key_refused()

    def activities(self, since):
        """Every activity from the day ``since`` on, the newest first, as Garmin describes it."""
        start = 0
        while True:
            response = self._get(
                SEARCH_PATH, 'application/json', {'start': start, 'limit': PAGE_SIZE, 'startDate': since.isoformat()},
            )
            if response.status_code >= 300:
                raise _unreachable()
            try:
                page = json.loads(response.content or b'[]')
            except ValueError as error:
                raise _unreachable() from error
            page = [item for item in page if isinstance(item, dict)] if isinstance(page, list) else []
            yield from page
            if len(page) < PAGE_SIZE:
                return
            start += PAGE_SIZE

    def original_file(self, activity_id):
        """The file the watch recorded: ``(name, content)``. None when Garmin has none, as for one typed in by hand."""
        response = self._get(DOWNLOAD_PATH.format(id=int(activity_id)), '*/*')
        if response.status_code >= 300 or not response.content:
            return None
        return _unpacked(response.content)


def _wait(response, attempt):
    try:
        asked = float(response.headers.get('Retry-After', ''))
    except ValueError:
        asked = 0
    return max(asked, 2 ** attempt)


def _unpacked(content):
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            for entry in archive.infolist():
                if entry.filename.lower().endswith(FILE_ENDINGS) and entry.file_size <= LARGEST_FILE:
                    return entry.filename.rsplit('/', 1)[-1], archive.read(entry)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError):
        logger.warning('Garmin Connect sent an archive that cannot be read')
    return None


def started(item):
    """When an activity of ``activities`` started. Garmin writes UTC without saying so."""
    try:
        return datetime.fromisoformat(str(item.get('startTimeGMT'))).replace(tzinfo=timezone.utc)
    except ValueError:
        return None
