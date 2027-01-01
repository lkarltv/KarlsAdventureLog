from datetime import timedelta

from django.core.files.base import ContentFile
from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from adventures.models import Activity, Location, Visit
from adventures.services.activities.line import MAX_POINTS, line_of, speeds
from adventures.services.activities.track import Track
from adventures.tests.activities.factories import START, hill, make_gpx, points, walk
from core.testing import make_user


class TrackLineTests(SimpleTestCase):
    def line(self, samples):
        return line_of(Track(segments=[points(samples)]))

    def test_a_long_track_is_thinned_and_keeps_its_length(self):
        line = self.line(walk(20_000))
        self.assertLessEqual(len(line), MAX_POINTS + 1)
        self.assertAlmostEqual(line.distance[-1], 19_999 * 1.4, delta=20)
        self.assertEqual(line.end, START + timedelta(seconds=19_999))

    def test_where_it_was_at_a_time(self):
        line = self.line(walk(3600))
        self.assertAlmostEqual(line.at(START + timedelta(minutes=10))[2], 840, delta=1)
        self.assertIsNone(line.at(START - timedelta(minutes=1)))
        self.assertEqual(line.at(START - timedelta(minutes=1), timedelta(minutes=5))[2], 0)

    def test_speed(self):
        line = self.line(walk(600))
        self.assertAlmostEqual(speeds(line)[300], 1.4, places=1)


class SeriesEndpointTests(APITestCase):
    def test_columns_line_up_and_strangers_see_nothing(self):
        user = make_user('climber')
        visit = Visit.objects.create(location=Location.objects.create(user=user, name='A'), start_date=START)
        visit.travelers.set([user])
        activity = Activity.objects.create(
            user=user, visit=visit, name='A', gpx_file=ContentFile(make_gpx(walk(300, ele=hill, hr=lambda i: 120)), 'a.gpx'),
        )
        url = f'/api/activities/{activity.pk}/series/'
        self.client.force_authenticate(user)
        body = self.client.get(url).data
        self.assertEqual({len(column) for column in body.values() if isinstance(column, list)}, {300})
        self.assertEqual((body['heart_rate'][5], body['seconds'][5]), (120, 5))
        # Heart rate zones: the highest ever recorded, without the strap's nonsense, unless one is set.
        self.assertIsNone(body['max_heart_rate'])
        for beats in (182, 255):
            Activity.objects.create(user=user, visit=visit, name='B', max_heart_rate=beats)
        self.assertEqual(self.client.get(url).data['max_heart_rate'], 182)
        user.max_heart_rate = 190
        user.save()
        self.assertEqual(self.client.get(url).data['max_heart_rate'], 190)
        # The watch's own total wins over what adds up between the points, about 419 m.
        Activity.objects.update(distance=400)
        self.assertEqual(self.client.get(url).data['distance'][-1], 400)
        Activity.objects.update(distance=5000)
        self.assertAlmostEqual(self.client.get(url).data['distance'][-1], 419, delta=2)
        self.client.force_authenticate(make_user('other'))
        self.assertEqual(self.client.get(url).status_code, 404)
