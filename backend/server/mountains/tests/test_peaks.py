from datetime import timedelta
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APITestCase

from adventures.models import Activity, Location, Visit
from adventures.tests.activities.factories import METERS_PER_DEGREE, START, hill, make_gpx, walk
from core.geo import make_point
from core.results import ProviderResult
from core.testing import make_user
from jobs.testing import queued_jobs, run_pending_jobs
from mountains.models import Peak, Summit, Traverse


def north(meters):
    """A latitude so many meters along the test walk, which goes north from 41, 2."""
    return 41 + meters / METERS_PER_DEGREE


def osm(id, name, meters, off=0.0, **tags):
    return {'type': 'node', 'id': id, 'lat': north(meters), 'lon': 2 + off, 'tags': {'natural': 'peak', 'name': name, **tags}}


class PeaksCase(APITestCase):
    def setUp(self):
        self.user = make_user('climber')
        self.client.force_authenticate(self.user)
        self.place = Location.objects.create(user=self.user, name='Ridge')
        self.visit = Visit.objects.create(location=self.place, start_date=START)
        self.visit.travelers.set([self.user])

    def record(self, name='Ridge walk', start=START, content=None, **fields):
        return Activity.objects.create(
            user=self.user, visit=self.visit, name=name, start_date=start, timezone='Europe/Madrid',
            start_point=make_point(2, 41), gpx_file=ContentFile(content or make_gpx(walk(3600, ele=hill)), 'a.gpx'), **fields,
        )

    def send(self, method, path, body=None, status=200):
        response = getattr(self.client, method)(f'/api/{path}', body, **({} if method == 'get' else {'format': 'json'}))
        self.assertEqual(response.status_code, status, getattr(response, 'data', None))
        return response.data

    def peak(self, meters=2000, name='Tossal', **fields):
        return self.send('post', 'peaks/', {'name': name, 'latitude': round(north(meters), 6), 'longitude': 2, **fields}, 201)


class SummitTests(PeaksCase):
    def test_a_new_peak_is_found_on_the_recordings_there_are(self):
        self.record()
        far = self.peak(name='Elsewhere', meters=9000)
        near = self.peak(elevation=1200)
        run_pending_jobs('mountains.match_peak')
        self.assertEqual(self.send('get', f"peaks/{far['id']}/")['summits'], [])
        summit = self.send('get', f"peaks/{near['id']}/")['summits'][0]
        self.assertEqual((str(summit['date']), summit['source'], summit['activity_name']), ('2026-06-06', 'track', 'Ridge walk'))
        self.assertAlmostEqual(Summit.objects.get().time, START + timedelta(seconds=2000 / 1.4), delta=timedelta(seconds=5))

    def test_a_new_recording_is_looked_through_once_there_are_peaks(self):
        self.record()
        self.assertFalse(queued_jobs('mountains.match_activity').exists())
        self.peak()
        self.record(name='Again', start=START + timedelta(days=7))
        run_pending_jobs()
        self.assertEqual(Summit.objects.count(), 2)
        run_pending_jobs()
        row = self.send('get', 'peaks/')[0]
        self.assertEqual((row['summit_count'], row['name']), (2, 'Tossal'))
        self.assertEqual(self.send('get', 'summits/?year=2026')['count'], 2)

    def test_by_hand(self):
        peak = self.peak()
        summit = self.send('post', 'summits/', {'peak': peak['id'], 'date': '1998-07-12', 'notes': 'With dad'}, 201)
        self.assertEqual(summit['source'], 'manual')
        self.send('post', 'summits/', {'peak': peak['id'], 'date': '2098-07-12'}, 400)
        activity = str(self.record().pk)
        run_pending_jobs()
        self.send('post', 'summits/', {'peak': peak['id'], 'date': '2026-06-06', 'activity': activity}, 400)

    def test_strangers(self):
        peak = self.peak()
        activity = self.record()
        self.client.force_authenticate(make_user('other'))
        self.assertEqual(self.send('get', 'peaks/'), [])
        self.send('get', f"peaks/{peak['id']}/", status=404)
        self.send('post', 'summits/', {'peak': peak['id'], 'date': '2020-01-01'}, 400)
        self.send('get', f'peaks/on-track/?activity={activity.pk}', status=400)


class PeaksOnTrackTests(PeaksCase):
    def setUp(self):
        super().setUp()
        self.activity = self.record()
        self.query = f'peaks/on-track/?activity={self.activity.pk}'
        self.asked = []
        self.answer = ProviderResult(data={'elements': [
            osm(2, 'Second', 3000, ele='1 850 m'), osm(1, 'First', 1000, ele='1500'), osm(3, 'Beside', 1500, off=0.01),
            osm(4, 'Strange', 1200, ele='unknown'),
        ]})
        patcher = patch('mountains.services.peaks.execute_overpass_query', side_effect=self.ask)
        patcher.start()
        self.addCleanup(patcher.stop)

    def ask(self, query, timeout):
        self.asked.append(query)
        return self.answer

    def test_the_named_peaks_in_the_order_they_were_reached(self):
        found = self.send('get', self.query)
        self.assertEqual([(peak['name'], peak['elevation']) for peak in found], [('First', 1500), ('Strange', None), ('Second', 1850)])
        self.assertAlmostEqual(found[0]['distance'], 1000, delta=5)
        self.assertIn('(40.99,1.99,41.05,2.01)', self.asked[0])

    def test_logging_the_chosen_ones(self):
        body = {'activity': str(self.activity.pk), 'osm_ids': [2, 99]}
        logged = self.send('post', 'peaks/on-track/', body, 201)
        self.assertEqual([summit['peak_name'] for summit in logged], ['Second'])
        self.send('post', 'peaks/on-track/', body, 201)
        self.assertEqual((Peak.objects.count(), Summit.objects.count()), (1, 1))
        self.assertEqual([peak['logged'] for peak in self.send('get', self.query)], [False, False, True])

    def test_when_the_map_server_is_down(self):
        self.answer = ProviderResult(error='down')
        self.assertEqual(self.send('get', self.query, status=502)['code'], 'upstream_error')


class TraverseTests(PeaksCase):
    def test_recordings_run_on_from_one_another(self):
        second = self.record(name='Day 2', start=START + timedelta(days=1), distance=5000, elev_high=900)
        first = self.record(name='Day 1', distance=5038)
        made = self.send('post', 'traverses/', {'name': 'GR 11', 'activity_ids': [str(second.pk), str(first.pk)]}, 201)
        self.assertEqual([activity['name'] for activity in made['activities']], ['Day 1', 'Day 2'])
        self.assertEqual((made['totals']['distance'], made['totals']['highest'], made['totals']['count']), (10038, 900, 2))
        series = self.send('get', f"traverses/{made['id']}/series/")
        self.assertEqual({len(series[name]) for name in ('latitude', 'distance', 'seconds', 'elevation')}, {len(series['speed'])})
        start = series['parts'][1]['start']
        self.assertEqual(series['distance'][start], 5038)
        self.assertAlmostEqual(series['distance'][-1], 10038, delta=1)
        self.assertEqual(series['seconds'][start], series['seconds'][start - 1])

    def test_only_your_own_recordings(self):
        mine = str(self.record().pk)
        self.client.force_authenticate(make_user('other'))
        self.send('post', 'traverses/', {'name': 'X', 'activity_ids': [mine]}, 400)

    def test_no_tracks(self):
        made = self.send('post', 'traverses/', {'name': 'X'}, 201)
        self.send('get', f"traverses/{made['id']}/series/", status=404)


class PeaksBackupTests(PeaksCase):
    def test_everything_comes_back(self):
        activity = self.record()
        peak = self.peak(elevation=1200)
        run_pending_jobs()
        self.send('post', 'summits/', {'peak': peak['id'], 'date': '1998-07-12', 'notes': 'With dad'}, 201)
        self.send('post', 'traverses/', {'name': 'GR 11', 'activity_ids': [str(activity.pk)]}, 201)

        backup = self.client.get('/api/backup/export/')
        upload = SimpleUploadedFile('backup.zip', backup.content, content_type='application/zip')
        response = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)

        after = Peak.objects.get()
        self.assertNotEqual(str(after.pk), peak['id'])
        new, old = after.summits.all()
        self.assertEqual((new.activity.name, new.source, old.notes, old.activity), ('Ridge walk', 'track', 'With dad', None))
        self.assertEqual(Traverse.objects.get().activities.get(), new.activity)
