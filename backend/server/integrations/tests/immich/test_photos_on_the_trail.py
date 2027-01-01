from datetime import timedelta

from django.core.cache import cache
from django.core.files.base import ContentFile
from rest_framework.test import APITestCase

from adventures.models import Activity, ContentImage, Location, Visit
from adventures.tests.activities.factories import START, make_gpx, make_kml, walk
from core.geo import make_point
from core.testing import make_user
from integrations.models import ImmichIntegration

from .fake import VIDEO, FakeImmich, asset

BASE = '/api/integrations/immich/'


def at(minutes):
    return (START + timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%S.000Z')


class ImmichCase(APITestCase):
    version = (4, 0, 1)

    def setUp(self):
        cache.clear()
        self.user = make_user('climber')
        self.client.force_authenticate(self.user)
        self.integration = ImmichIntegration.objects.create(
            user=self.user, server_url='http://immich.lan:2283/api', api_key='key', copy_locally=False,
        )
        self.immich = FakeImmich(version=self.version)
        patches = self.immich.patch()
        patches.start()
        self.addCleanup(patches.stop)
        # An hour north at 1.4 m/s from 41 N, 2 E: about five kilometers.
        self.place = Location.objects.create(user=self.user, name='Ridge', coordinates=make_point(2.0, 41.0))
        self.visit = Visit.objects.create(location=self.place, start_date=START)
        self.visit.travelers.set([self.user])
        self.activity = self.record(make_gpx(walk(3600)))

    def record(self, content):
        return Activity.objects.create(
            user=self.user, visit=self.visit, name='Ridge walk', start_date=START, elapsed_time=timedelta(hours=1),
            gpx_file=ContentFile(content, name='a.gpx'),
        )


class TrackPhotoTests(ImmichCase):
    def find(self, **params):
        response = self.client.get(f'{BASE}track-photos/', {'activity': str(self.activity.pk), **params})
        self.assertEqual(response.status_code, 200, response.data)
        return {photo['id']: photo for photo in response.data}

    def test_photos_belong_by_position_or_by_time(self):
        self.immich.assets = [
            asset('on-track', at(30), lat=41.02, lon=2.0005),
            asset('elsewhere', at(30), lat=41.02, lon=2.1),
            asset('no-gps', at(30)),
            asset('no-fix', at(31), lat=0, lon=0),
            asset('beer', at(70)),
            asset('dinner', at(180)),
            asset('clip', at(10), kind='VIDEO'),
            asset('voice', at(10), kind='AUDIO'),
        ]
        photos = self.find()
        self.assertEqual(list(photos), ['clip', 'on-track', 'no-gps', 'no-fix', 'beer'])
        self.assertEqual(photos['on-track']['position_from'], 'photo')
        self.assertAlmostEqual(photos['on-track']['off_track'], 42, delta=3)
        placed = photos['no-gps']
        self.assertEqual(placed['position_from'], 'track')
        self.assertAlmostEqual(placed['distance'], 2520, delta=10)
        self.assertAlmostEqual(placed['latitude'], 41 + 2520 / 111195, places=4)
        self.assertTrue(photos['clip']['is_video'])

    def test_a_bad_position_is_let_through_when_asked_and_corrected_by_time(self):
        # 0.03 degrees of longitude here is about two and a half kilometers.
        self.immich.assets = [asset('near', at(30), lat=41.02, lon=2.0005), asset('far', at(30), lat=41.02, lon=2.03)]
        self.assertEqual(list(self.find()), ['near'])
        self.assertEqual(list(self.find(max_off_track=10)), [])
        self.assertEqual(list(self.find(max_off_track=2000)), ['near'])
        photo = self.find(max_off_track=5000)['far']
        self.assertEqual((photo['position_from'], photo['longitude']), ('track', 2.0))
        self.assertAlmostEqual(photo['off_track'], 2517, delta=15)
        body = {'activity': str(self.activity.pk), 'asset_ids': ['far']}
        self.assertEqual(self.client.post(f'{BASE}track-photos/', body, format='json').data, {'added': 0})
        body['max_off_track'] = 5000
        self.assertEqual(self.client.post(f'{BASE}track-photos/', body, format='json').data, {'added': 1})
        self.assertAlmostEqual(ContentImage.objects.get().coordinates.x, 2.0, places=5)

    def test_a_wrong_camera_clock_is_corrected(self):
        self.immich.assets = [asset('late', at(90))]
        self.assertEqual(self.find(), {})
        photo = self.find(clock_offset_minutes=60)['late']
        self.assertAlmostEqual(photo['distance'], 2520, delta=10)

    def test_every_page_is_read(self):
        self.immich.assets = [asset(f'p{number}', at(number / 10)) for number in range(600)]
        self.assertEqual(len(self.find()), 600)

    def test_adding_puts_them_on_the_visit_once(self):
        self.immich.assets = [asset('one', at(10)), asset('two', at(20)), asset('clip', at(30), kind='VIDEO')]
        body = {'activity': str(self.activity.pk), 'asset_ids': ['one', 'clip', 'unknown']}
        self.assertEqual(self.client.post(f'{BASE}track-photos/', body, format='json').data, {'added': 2})
        self.assertEqual(self.client.post(f'{BASE}track-photos/', body, format='json').data, {'added': 0})
        images = {image.immich_id: image for image in ContentImage.objects.all()}
        self.assertEqual(set(images), {'one', 'clip'})
        self.assertEqual(images['one'].content_object, self.visit)
        self.assertAlmostEqual(images['one'].coordinates.y, 41 + 840 / 111195, places=4)
        self.assertEqual([images['one'].is_video, images['clip'].is_video], [False, True])
        self.assertEqual([photo['added'] for photo in self.find().values()], [True, False, True])

    def test_copies_are_kept_when_the_user_copies_and_not_offered_again(self):
        # A home server often has a bare name, which Django does not take for an address.
        ImmichIntegration.objects.update(copy_locally=True, server_url='http://homeserver:2283/api')
        self.immich.assets = [asset('one', at(10)), asset('clip', at(30), kind='VIDEO')]
        body = {'activity': str(self.activity.pk), 'asset_ids': ['one', 'clip']}
        self.assertEqual(self.client.post(f'{BASE}track-photos/', body, format='json').data, {'added': 2})
        self.assertEqual(self.client.get(f'{BASE}untagged/').data['results'], [])
        copied = ContentImage.objects.get(is_video=False)
        self.assertTrue(copied.image)
        self.assertEqual(ContentImage.objects.get(is_video=True).immich_id, 'clip')
        self.assertTrue(all(photo['added'] for photo in self.find().values()))

    def test_an_activity_photos_cannot_be_matched_with(self):
        for content, code in ((make_kml(walk(60)), 'activity.no_timestamps'), (None, 'activity.no_track')):
            Activity.objects.all().delete()
            self.activity = self.record(content or b'broken')
            response = self.client.get(f'{BASE}track-photos/', {'activity': str(self.activity.pk)})
            self.assertEqual((response.status_code, response.data['code']), (400, code))
        self.client.force_authenticate(make_user('other'))
        self.assertEqual(
            self.client.get(f'{BASE}track-photos/', {'activity': str(self.activity.pk)}).status_code, 404
        )


class TrackPhotosOnImmich3Tests(TrackPhotoTests):
    version = (3, 4, 3)


class TrackPhotosOnOldImmichTests(TrackPhotoTests):
    version = (2, 5, 0)


class SearchPagingTests(ImmichCase):
    def test_next_leads_through_every_photo_on_every_version(self):
        for version in ((4, 0, 1), (3, 4, 0), (2, 0, 0)):
            with self.subTest(version=version):
                cache.clear()
                self.immich.version = version
                self.immich.assets = [asset(f'p{number}', at(number)) for number in range(60)]
                url, seen = f'{BASE}search/?date={START.date()}', []
                while url:
                    answer = self.client.get(url)
                    self.assertEqual(answer.status_code, 200, answer.data)
                    seen += [photo['id'] for photo in answer.data['results']]
                    url = answer.data['next']
                self.assertEqual(len(seen), len(set(seen)))
                self.assertEqual(len(seen), 60)


class VideoTests(ImmichCase):
    def setUp(self):
        super().setUp()
        self.immich.assets = [asset('clip', at(10), kind='VIDEO')]
        self.url = f'{BASE}assets/{self.integration.pk}/clip/video/'

    def test_a_video_is_linked_and_played_in_parts(self):
        created = self.client.post(
            '/api/images/', {'content_type': 'visit', 'object_id': str(self.visit.pk), 'immich_id': 'clip'}, format='json'
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertTrue(created.data['video'].endswith(self.url))
        whole = self.client.get(self.url)
        self.assertEqual((whole.status_code, b''.join(whole.streaming_content)), (200, VIDEO))
        part = self.client.get(self.url, headers={'Range': 'bytes=10-19'})
        self.assertEqual((part.status_code, b''.join(part.streaming_content)), (206, VIDEO[10:20]))
        self.assertEqual(part['Content-Range'], f'bytes 10-19/{len(VIDEO)}')

    def test_only_for_who_may_see_it(self):
        self.client.force_authenticate(make_user('other'))
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url).status_code, 404)


class GeotagTrayTests(ImmichCase):
    def setUp(self):
        super().setUp()
        self.immich.assets = [
            asset('on-the-ridge', at(30)), asset('unknown-day', at(-60 * 24 * 30)),
            asset('tagged', at(5), lat=41.0, lon=2.0), asset('screenshot', at(6), make=None),
        ]

    def tray(self):
        response = self.client.get(f'{BASE}untagged/')
        self.assertEqual(response.status_code, 200, response.data)
        return {photo['id']: photo for photo in response.data['results']}

    def put(self, **changes):
        body = {'photos': [{'id': 'on-the-ridge'}], 'latitude': 41.0226, 'longitude': 2.0, **changes}
        return self.client.post(f'{BASE}untagged/place/', body, format='json')

    def test_camera_photos_without_a_position_with_a_suggestion(self):
        tray = self.tray()
        self.assertEqual(list(tray), ['on-the-ridge', 'unknown-day'])
        suggestion = tray['on-the-ridge']['suggestion']
        self.assertEqual((suggestion['activity_name'], suggestion['location']), ('Ridge walk', str(self.place_id)))
        self.assertAlmostEqual(suggestion['latitude'], 41.0226, places=3)
        self.assertIsNone(tray['unknown-day']['suggestion'])

    @property
    def place_id(self):
        return Location.objects.get(name='Ridge').pk

    def test_placing(self):
        response = self.put(location=str(self.place_id))
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(ContentImage.objects.get().object_id, self.place_id)
        self.assertEqual(list(self.tray()), ['unknown-day'])
        # Nothing is written to Immich unless asked.
        self.assertNotIn('PATCH', [method for method, *_ in self.immich.calls])

    def test_a_new_place_is_made_far_from_the_others(self):
        self.assertEqual(self.put(location_name='Summit').data['location_name'], 'Summit')

    def test_writing_the_position_to_immich(self):
        for version, method in (((4, 0, 1), 'PATCH'), ((3, 4, 0), 'PUT')):
            cache.clear()
            self.immich.version, self.immich.calls = version, []
            self.assertEqual(self.put(write_back=True).status_code, 201)
            self.assertIn((method, '/api/assets/on-the-ridge', {'latitude': 41.0226, 'longitude': 2.0}), self.immich.calls)

    def test_a_key_that_may_not_write_changes_nothing(self):
        self.immich.may_write = False
        response = self.put(write_back=True)
        self.assertEqual((response.status_code, response.data['code']), (403, 'immich.write_forbidden'))
        self.assertFalse(ContentImage.objects.exists())
        self.assertIn('on-the-ridge', self.tray())

    def test_a_photo_added_to_an_activity_has_a_place(self):
        before = {photo['id'] for photo in self.client.get(f'{BASE}untagged/').data['results']}
        found = self.client.get(f'{BASE}track-photos/', {'activity': str(self.activity.pk)}).data
        added = next(photo['id'] for photo in found if photo['id'] in before)
        self.client.post(f'{BASE}track-photos/', {'activity': str(self.activity.pk), 'asset_ids': [added]}, format='json')
        after = {photo['id'] for photo in self.client.get(f'{BASE}untagged/').data['results']}
        self.assertEqual(before - after, {added})

    def test_snoozing_and_dismissing(self):
        for body in ({'asset_ids': ['on-the-ridge'], 'days': 7}, {'asset_ids': ['unknown-day']}):
            self.assertEqual(self.client.post(f'{BASE}untagged/put-away/', body, format='json').status_code, 204)
        self.assertEqual(self.tray(), {})
        from integrations.models import ImmichPhotoReview
        ImmichPhotoReview.objects.filter(immich_id='on-the-ridge').update(snoozed_until=START)
        self.assertEqual(list(self.tray()), ['on-the-ridge'])
