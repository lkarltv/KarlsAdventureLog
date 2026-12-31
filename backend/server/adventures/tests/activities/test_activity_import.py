from datetime import datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APITestCase

from adventures.models import Activity, Location, Visit
from adventures.services.geocoding.reverse import ReverseGeocodeResult
from adventures.tests.activities.factories import START, make_fit, make_gpx, make_kml, make_tcx, walk
from core.geo import make_point
from core.testing import make_user

IMPORT = '/api/activities/import/'
LOG = '/api/activities/log/'


class ActivityImportTests(APITestCase):
    def setUp(self):
        self.user = make_user('climber')
        self.client.force_authenticate(self.user)
        lookup = patch(
            'adventures.services.activity_import.reverse_geocode',
            return_value=ReverseGeocodeResult(data={'city': 'Bad Hindelang'}, provider_used='osm'),
        )
        self.lookup = lookup.start()
        self.addCleanup(lookup.stop)

    def send(self, content=None, name='track.gpx', **fields):
        content = content if content is not None else make_gpx(walk(600))
        return self.client.post(IMPORT, {'file': SimpleUploadedFile(name, content), **fields}, format='multipart')

    def test_a_file_alone_makes_the_place_the_visit_and_the_activity(self):
        response = self.send(sport_type='ViaFerrata', grade='td', timezone='Europe/Berlin')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data['created_location'])
        self.assertTrue(response.data['created_visit'])
        activity = Activity.objects.get()
        self.assertEqual((activity.user, activity.sport_type), (self.user, 'ViaFerrata'))
        self.assertEqual((activity.grade, activity.grade_system), ('TD', 'french_via_ferrata'))
        self.assertTrue(activity.gpx_file.name.endswith('.gpx'))
        self.assertAlmostEqual(activity.start_point.y, 41.0, places=4)
        visit = activity.visit
        self.assertEqual((visit.start_date, visit.timezone), (START, 'Europe/Berlin'))
        self.assertEqual(list(visit.travelers.all()), [self.user])
        self.assertFalse(visit.location.is_public)
        self.assertEqual(visit.location.name, 'Morning Hike')

    def test_a_file_without_a_name_is_named_after_the_area(self):
        response = self.send(make_tcx(walk(600)), 'activity_123.tcx')
        self.assertEqual(response.data['activity']['name'], 'Run, Bad Hindelang')
        self.assertEqual(response.data['activity']['location']['name'], 'Bad Hindelang')

    def test_a_failed_lookup_falls_back_to_the_file_name(self):
        self.lookup.side_effect = OSError('offline')
        response = self.send(make_tcx(walk(600)), 'ostrach_ridge.tcx')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['activity']['location']['name'], 'Ostrach ridge')

    def test_the_same_recording_is_refused(self):
        first = self.send()
        again = self.send(make_tcx(walk(600)), 'same.tcx')
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.data['code'], 'activity.already_imported')
        self.assertEqual(again.data['activity'], first.data['activity']['id'])
        self.assertEqual((Activity.objects.count(), Location.objects.count(), Visit.objects.count()), (1, 1, 1))

    def test_a_nearby_place_and_that_days_visit_are_reused(self):
        place = Location.objects.create(user=self.user, name='Trailhead', coordinates=make_point(2.001, 41.0))
        visit = Visit.objects.create(location=place, start_date=START - timedelta(hours=2), end_date=START)
        visit.travelers.set([self.user])
        response = self.send()
        self.assertFalse(response.data['created_location'])
        self.assertFalse(response.data['created_visit'])
        self.assertEqual(Activity.objects.get().visit, visit)
        later = self.send(make_gpx(walk(600, start=86400 * 3)))
        self.assertTrue(later.data['created_visit'])
        self.assertEqual(Visit.objects.filter(location=place).count(), 2)

    def test_someone_elses_place_is_never_used(self):
        other = make_user('someone')
        theirs = Location.objects.create(
            user=other, name='Theirs', coordinates=make_point(2.0, 41.0), is_public=True
        )
        self.assertTrue(self.send().data['created_location'])
        response = self.send(make_gpx(walk(600, start=86400)), location=str(theirs.pk))
        self.assertEqual(response.status_code, 404)

    def test_what_cannot_be_logged_leaves_nothing_behind(self):
        future = (datetime.now(dt_timezone.utc) + timedelta(days=9)).isoformat()
        for case, response, code in (
            ('not a track', self.send(b'hello'), 'activity.unreadable_track'),
            ('no date', self.send(make_kml(walk(60)), 'a.kml'), 'activity.date_required'),
            ('future', self.send(make_kml(walk(60)), 'a.kml', start_date=future), 'visit_in_future'),
            ('bad grade', self.send(sport_type='RockClimbing', grade='T4'), 'activity.invalid_grade'),
        ):
            with self.subTest(case):
                self.assertEqual((response.status_code, response.data['code']), (400, code))
        self.assertFalse(Activity.objects.exists() or Location.objects.exists() or Visit.objects.exists())

    def test_a_file_without_times_takes_the_date_sent(self):
        response = self.send(make_kml(walk(60)), 'a.kml', start_date='2026-05-01T08:00:00Z')
        self.assertEqual(response.status_code, 201, response.data)

    def test_the_time_zone_is_the_mountains_not_the_browsers(self):
        # The Dolomites; the walk the builder makes is off the Spanish coast.
        track = make_gpx(walk(600)).replace(b'lat="41.', b'lat="46.').replace(b'lon="2.0"', b'lon="12.0"')
        self.assertEqual(self.send(track).status_code, 201)
        activity = Activity.objects.get()
        self.assertEqual((activity.timezone, activity.visit.timezone), ('Europe/Rome', 'Europe/Rome'))

    def test_a_recording_without_gps_needs_a_place(self):
        fit = self.indoor_fit()
        refused = self.send(fit, 'gym.fit')
        self.assertEqual((refused.status_code, refused.data['code']), (400, 'activity.place_required'))
        response = self.send(fit, 'gym.fit', location_name='Climbing hall')
        self.assertEqual(response.status_code, 201, response.data)
        activity = Activity.objects.get()
        self.assertEqual((activity.sport_type, activity.elapsed_time.total_seconds()), ('RockClimbing', 599))
        self.assertFalse(activity.gpx_file)
        self.assertIsNone(activity.visit.location.coordinates)

    def indoor_fit(self):
        samples = walk(600)
        with patch('adventures.tests.activities.factories._semicircles', return_value=0x7FFFFFFF):
            return make_fit(samples, sport=31, sub_sport=68, total_distance=0)

    def test_a_session_without_a_file(self):
        body = {
            'sport_type': 'Bouldering', 'start_date': '2026-03-04T17:00:00Z', 'location_name': 'Climbing hall',
            'elapsed_time': '02:00:00', 'grade': '6b+', 'timezone': 'Europe/Tallinn',
        }
        response = self.client.post('/api/activities/session/', body, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['activity']['name'], 'Bouldering, Climbing hall')
        self.assertEqual(response.data['activity']['grade_system'], 'font')
        again = self.client.post(
            '/api/activities/session/', {**body, 'start_date': '2026-03-11T17:00:00Z', 'location_name': 'climbing HALL'},
            format='json',
        )
        self.assertFalse(again.data['created_location'])
        self.assertEqual(Location.objects.count(), 1)
        for change, code in (({'location_name': ''}, 'activity.place_required'), ({'grade': 'E9'}, 'activity.invalid_grade')):
            refused = self.client.post(
                '/api/activities/session/', {**body, 'start_date': '2026-04-01T17:00:00Z', **change}, format='json'
            )
            self.assertEqual((refused.status_code, refused.data['code']), (400, code))

    def test_signed_out(self):
        self.client.force_authenticate(None)
        self.assertIn(self.send().status_code, (401, 403))
        self.assertIn(self.client.get(LOG).status_code, (401, 403))


class ActivityLogTests(APITestCase):
    def setUp(self):
        self.user = make_user('climber')
        self.client.force_authenticate(self.user)
        self.visit = Visit.objects.create(location=Location.objects.create(user=self.user, name='Hindelang'))
        self.make('Ridge', 'ViaFerrata', 2026, 5000, 900, grade='D', grade_system='french_via_ferrata')
        self.make('Lake', 'Hike', 2025, 8000, 300)
        self.make('Slab', 'RockClimbing', 2025, None, None, grade='VII', grade_system='uiaa')
        other = make_user('other')
        Activity.objects.create(user=other, visit=self.visit, name='Not mine')

    def make(self, name, sport, year, distance, gain, **more):
        return Activity.objects.create(
            user=self.user, visit=self.visit, name=name, sport_type=sport, distance=distance, elevation_gain=gain,
            moving_time=timedelta(hours=1), start_date=datetime(year, 6, 1, 8, tzinfo=dt_timezone.utc), **more
        )

    def names(self, **params):
        response = self.client.get(LOG, params)
        self.assertEqual(response.status_code, 200, response.data)
        return [row['name'] for row in response.data['results']]

    def test_only_yours_newest_first_with_totals(self):
        body = self.client.get(LOG).data
        self.assertEqual(body['results'][0]['name'], 'Ridge')
        self.assertEqual((body['count'], body['totals']['distance'], body['totals']['elevation_gain']), (3, 13000, 1200))
        self.assertEqual(body['totals']['moving_time'], '03:00:00')
        self.assertEqual(body['years'], [2026, 2025])
        self.assertNotIn('geojson', body['results'][0])

    def test_filters(self):
        self.assertEqual(self.names(sport_type=['Hike', 'ViaFerrata']), ['Ridge', 'Lake'])
        self.assertCountEqual(self.names(year=2025), ['Lake', 'Slab'])
        self.assertEqual(self.names(q='lak'), ['Lake'])
        self.assertEqual(self.names(q='vii'), ['Slab'])
        self.assertEqual(len(self.names(q='hindel')), 3)
        self.assertEqual(self.names(ordering='-distance'), ['Lake', 'Ridge', 'Slab'])
        narrowed = self.client.get(LOG, {'year': 2026, 'page_size': 1}).data
        self.assertEqual((narrowed['totals']['count'], narrowed['years']), (1, [2026, 2025]))
        self.assertEqual(self.client.get(LOG, {'sport_type': 'Chess'}).status_code, 400)

    def test_the_french_equivalent(self):
        rows = {row['name']: row for row in self.client.get(LOG).data['results']}
        self.assertEqual(rows['Slab']['grade_french'], '6b')
        self.assertIsNone(rows['Ridge']['grade_french'])

    def test_editing_a_grade(self):
        slab = Activity.objects.get(name='Slab')
        url = f'/api/activities/{slab.pk}/'
        changed = self.client.patch(url, {'grade': '7+'}).data
        self.assertEqual((changed['grade'], changed['grade_system']), ('VII+', 'uiaa'))
        changed = self.client.patch(url, {'grade': '6A', 'grade_system': 'french'}).data
        self.assertEqual((changed['grade'], changed['grade_system']), ('6a', 'french'))
        self.assertEqual(self.client.patch(url, {'grade': '9z'}).status_code, 400)
        cleared = self.client.patch(url, {'grade': ''}).data
        self.assertEqual((cleared['grade'], cleared['grade_system']), ('', ''))

    def test_the_number_of_queries_does_not_grow(self):
        with self.assertNumQueries(5):
            self.client.get(LOG)
        for number in range(5):
            self.make(f'More {number}', 'Hike', 2024, 1, 1)
        with self.assertNumQueries(5):
            self.client.get(LOG)
