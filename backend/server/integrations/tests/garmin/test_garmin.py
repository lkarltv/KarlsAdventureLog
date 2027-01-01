from datetime import date, timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from adventures.models import Activity
from adventures.tests.activities.factories import make_gpx, walk
from core.errors import ServiceError
from integrations.models import GarminActivity, GarminIntegration
from integrations.tasks import garmin_sync_all
from integrations.tests.garmin.fake import KEY, FakeGarmin, activity, zipped
from jobs.testing import queued_jobs, run_pending_jobs
from users.models import CustomUser

URL = '/api/integrations/garmin/'
TASK = 'integrations.garmin_sync'


def recording(day_offset=0):
    """A short hike on 6 June 2026 and the days after."""
    return zipped(make_gpx(walk(120, start=day_offset * 86400)), '1_ACTIVITY.gpx')


@override_settings(GARMIN_PAUSE=0)
class GarminTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(username='walker', password='testpassword')
        self.client.force_authenticate(self.user)
        self.garmin = FakeGarmin(
            [activity(1, '2026-06-06 08:00:00'), activity(2, '2026-06-07 08:00:00', 'mountaineering', 'High Peak')],
            {1: recording(), 2: recording(1)},
        )
        for target, replacement in (
            ('integrations.services.garmin_connect.requests.Session.request', self.garmin.request),
            ('integrations.services.garmin_connect.time.sleep', lambda seconds: None),
            ('adventures.services.activity_import._area_name', lambda *args: 'Riverton'),
        ):
            patcher = patch(target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def connect(self, **more):
        return self.client.post(URL, {'api_key': KEY, 'sync_from': '2026-06-01', **more}, format='json')

    def sync(self):
        self.assertEqual(self.client.post(f'{URL}sync/').status_code, 202)
        run_pending_jobs(TASK)
        return self.client.get(URL).data

    def test_connecting_brings_activities_in_once(self):
        response = self.connect()
        self.assertEqual(response.status_code, 201, response.content)
        self.assertNotIn('api_key', response.data)
        self.assertTrue(response.data['syncing'])
        self.assertNotIn('fitness_gym', response.data['sports'])
        run_pending_jobs(TASK)

        state = self.client.get(URL).data
        self.assertEqual((state['syncing'], state['last_imported'], state['last_error']), (False, 2, ''))
        first, second = Activity.objects.order_by('start_date')
        self.assertEqual((first.name, first.sport_type, first.source_attribution), ('Riverton Hiking', 'Hike', 'Garmin'))
        # What it was called and sorted as on Garmin Connect wins over the file.
        self.assertEqual((second.name, second.sport_type, second.external_service_id), ('High Peak', 'Mountaineering', '2'))
        self.assertTrue(second.gpx_file)

        # Deleted here, it stays away; nothing is downloaded again.
        first.delete()
        self.garmin.calls.clear()
        self.assertEqual(self.sync()['last_imported'], 0)
        self.assertEqual([call for call in self.garmin.calls if 'download' in call], [])
        self.assertEqual(Activity.objects.count(), 1)

    def test_only_what_is_wanted_from_the_day_on(self):
        self.garmin.activities += [
            activity(3, '2026-06-08 08:00:00', 'strength_training'), activity(4, '2026-06-08 09:00:00', parentId=9),
        ]
        self.connect(sync_from='2026-06-07', sports=['climbing_adventure'])
        run_pending_jobs(TASK)
        self.assertEqual(list(GarminActivity.objects.values_list('garmin_id', flat=True)), [2])
        # An earlier day and another kind of sport catch up.
        self.client.patch(URL, {'sync_from': '2026-06-01', 'sports': ['walking_hiking']}, format='json')
        self.assertEqual(self.sync()['last_imported'], 1)

    def test_many_pages(self):
        self.garmin.activities = [activity(n, '2026-06-06 08:00:00', 'yoga') for n in range(10, 250)]
        self.connect()
        run_pending_jobs(TASK)
        self.assertEqual(sum('search' in call for call in self.garmin.calls), 3)

    def test_odd_ones_are_left_out_with_the_reason(self):
        self.client.post('/api/activities/import/', {'file': _upload(recording_file())}, format='multipart')
        self.garmin.activities += [activity(5, '2026-06-08 08:00:00'), activity(6, '2026-06-09 08:00:00')]
        self.garmin.files[6] = zipped(b'not a recording')
        self.connect()
        run_pending_jobs(TASK)
        outcomes = dict(GarminActivity.objects.values_list('garmin_id', 'outcome'))
        self.assertEqual(outcomes, {1: 'already_here', 2: 'imported', 5: 'failed', 6: 'failed'})
        self.assertEqual([row['garmin_id'] for row in self.client.get(f'{URL}left-out/').data], [6, 5])

    def test_a_refused_key(self):
        response = self.connect(api_key='gk-other')
        self.assertEqual((response.status_code, response.data['code']), (400, 'garmin.key_refused'))
        self.assertFalse(GarminIntegration.objects.exists())

        self.connect()
        run_pending_jobs(TASK)
        self.garmin.key = 'gk-new'
        self.assertEqual(self.sync()['last_error_code'], 'garmin.key_refused')
        self.assertFalse(self.client.post('/api/integrations/garmin/test/').data['ok'])
        # Nothing to try again before there is a new key.
        garmin_sync_all(0)
        self.assertEqual(queued_jobs(TASK).count(), 0)
        self.assertEqual(self.client.patch(URL, {'api_key': 'gk-new'}, format='json').data['last_error_code'], '')
        garmin_sync_all(0)
        self.assertEqual(queued_jobs(TASK).count(), 1)

    def test_garmin_asking_for_a_break(self):
        self.connect()
        self.garmin.busy = 2
        run_pending_jobs(TASK)
        self.assertEqual(self.client.get(URL).data['last_imported'], 2)
        self.garmin.busy = 50
        self.assertEqual(self.sync()['last_error_code'], 'garmin.busy')

    def test_a_full_account_stops_the_sync_and_forgets_nothing(self):
        self.connect()
        full = ServiceError('No room left.', code='quota', status=413)
        with patch('integrations.services.garmin_sync.import_activity', side_effect=full):
            run_pending_jobs(TASK)
        self.assertEqual(self.client.get(URL).data['last_error'], 'No room left.')
        self.assertEqual(self.sync()['last_imported'], 2)

    def test_one_sync_at_a_time_unless_it_died(self):
        self.connect()
        self.client.post(f'{URL}sync/')
        garmin_sync_all(0)
        self.assertEqual(queued_jobs(TASK).count(), 1)
        GarminIntegration.objects.update(syncing_at=timezone.now() - timedelta(hours=1))
        self.assertFalse(self.client.get(URL).data['syncing'])
        self.client.post(f'{URL}sync/')
        self.assertEqual(queued_jobs(TASK).count(), 2)

    def test_each_user_has_their_own(self):
        self.connect()
        self.assertEqual(self.connect().status_code, 409)
        self.client.force_authenticate(CustomUser.objects.create_user(username='other', password='testpassword'))
        self.assertEqual(self.client.get(URL).status_code, 404)
        self.assertEqual(self.client.post(f'{URL}sync/').status_code, 404)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.delete(URL).status_code, 204)
        self.assertFalse(self.client.get('/api/integrations/').data['garmin']['exists'])

    def test_a_month_back_by_default(self):
        response = self.client.post(URL, {'api_key': KEY}, format='json')
        self.assertAlmostEqual((date.today() - date.fromisoformat(response.data['sync_from'])).days, 30, delta=1)


def recording_file():
    return make_gpx(walk(120))


def _upload(content):
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile('a.gpx', content)
