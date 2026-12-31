import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from PIL import Image
from rest_framework.test import APITestCase

from adventures.models import Activity, ContentImage, Location, Visit
from core.testing import make_user
from mountains.grades import GradeError, ladder, read_grade
from mountains.models import Ascent, ClimbingRoute, Crag, Topo

BASE = '/api/climbing/'


class ReadGradeTests(SimpleTestCase):
    def test_french_unless_it_can_only_be_another_system(self):
        self.assertEqual(read_grade('6A+', '', 'sport'), ('6a+', 'french'))
        self.assertEqual(read_grade('6a+', '', 'boulder'), ('6A+', 'font'))
        self.assertEqual(read_grade('4+', '', 'sport'), ('4+', 'french'))
        self.assertEqual(read_grade('5.10a', '', 'sport'), ('5.10a', 'yds'))
        self.assertEqual(read_grade('v5', '', 'boulder'), ('V5', 'v_scale'))
        self.assertEqual(read_grade('VII+', '', 'trad'), ('VII+', 'uiaa'))
        self.assertEqual(read_grade('TD-', '', 'alpine'), ('TD-', 'french_alpine'))
        self.assertEqual(read_grade('', 'yds', 'sport'), ('', ''))
        with self.assertRaises(GradeError):
            read_grade('hard', '', 'sport')

    def test_other_systems_stand_on_the_french_ladder(self):
        self.assertEqual(ladder('5.12a', 'yds')[:2], ('french', '7a+'))
        self.assertEqual(ladder('V5', 'v_scale')[:2], ('font', '6C'))
        self.assertGreater(ladder('5.12a', 'yds')[2], ladder('7a', 'french')[2])


class ClimbingCase(APITestCase):
    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=media)
        override.enable()
        self.addCleanup(override.disable)
        self.user = make_user('climber')
        self.client.force_authenticate(self.user)

    def send(self, method, path, body=None, status=200):
        response = getattr(self.client, method)(f'{BASE}{path}', body, **({} if method == 'get' else {'format': 'json'}))
        self.assertEqual(response.status_code, status, getattr(response, 'data', None))
        return response.data

    def crag(self, **fields):
        return self.send('post', 'crags/', {'name': 'Kalymnos', 'latitude': 36.99, 'longitude': 26.94, **fields}, 201)

    def routes(self, crag, *rows):
        body = {'crag': crag['id'], 'routes': [dict(zip(('name', 'grade', 'length'), row)) for row in rows]}
        return self.send('post', 'routes/add-many/', body, 201)

    def climb(self, route, style, date='2026-05-01', **fields):
        return self.send('post', 'ascents/', {'route': route['id'], 'style': style, 'date': date, **fields}, 201)

    def photo(self, location):
        file = io.BytesIO()
        Image.new('RGB', (60, 40), 'gray').save(file, 'JPEG')
        response = self.client.post('/api/images/', {
            'image': SimpleUploadedFile('wall.jpg', file.getvalue(), content_type='image/jpeg'),
            'content_type': 'location', 'object_id': str(location),
        }, format='multipart')
        self.assertEqual(response.status_code, 201, response.data)
        return response.data['id']


class CragTests(ClimbingCase):
    def test_a_crag_is_a_place(self):
        crag = self.crag(approach='Up the scree.', aspect='W')
        place = Location.objects.get(pk=crag['location']['id'])
        self.assertEqual((place.name, place.user, crag['location']['latitude']), ('Kalymnos', self.user, 36.99))
        self.send('post', 'crags/', {'location': str(place.pk)}, 409)
        self.assertEqual(len(self.send('get', f'crags/?location={place.pk}')), 1)

    def test_the_list_counts(self):
        crag = self.crag()
        first, second, _ = self.routes(crag, ('One', '6a'), ('Two', '6b'), ('Three', '7a'))
        self.climb(first, 'onsight'), self.climb(first, 'redpoint', '2026-05-03'), self.climb(second, 'attempt')
        self.send('patch', f"routes/{second['id']}/", {'is_project': True})
        row = self.send('get', 'crags/?q=thre')[0]
        self.assertEqual((row['route_count'], row['sent_count'], row['project_count']), (3, 1, 1))
        self.assertEqual(str(row['last_climbed']), '2026-05-03')
        self.assertEqual(self.send('get', 'crags/?q=elsewhere'), [])

    def test_strangers_see_and_touch_nothing(self):
        crag = self.crag()
        route = self.routes(crag, ('One', '6a'))[0]
        ascent = self.climb(route, 'flash')
        other = make_user('other')
        mine = Location.objects.create(user=self.user, name='Home')
        self.client.force_authenticate(other)
        for path in (f"crags/{crag['id']}/", f"routes/{route['id']}/", f"ascents/{ascent['id']}/"):
            self.send('get', path, status=404)
            self.send('delete', path, status=404)
        self.assertEqual(self.send('get', 'crags/'), [])
        self.send('post', 'crags/', {'location': str(mine.pk)}, 400)
        self.send('post', 'routes/', {'crag': crag['id'], 'name': 'X'}, 400)
        self.send('post', 'ascents/', {'route': route['id'], 'style': 'flash', 'date': '2026-05-01'}, 400)
        self.client.force_authenticate(None)
        self.send('get', 'crags/', status=401)

    def test_deleting_a_crag_keeps_the_place(self):
        crag = self.crag()
        self.send('delete', f"crags/{crag['id']}/", status=204)
        self.assertTrue(Location.objects.filter(pk=crag['location']['id']).exists())


class RouteTests(ClimbingCase):
    def test_a_list_is_added_whole_or_not_at_all(self):
        crag = self.crag()
        routes = self.routes(crag, ('One', '6A', 20), ('Two', '5.11a'))
        self.assertEqual([(r['grade'], r['grade_system'], r['grade_french']) for r in routes], [
            ('6a', 'french', None), ('5.11a', 'yds', '6c'),
        ])
        self.send('post', 'routes/add-many/', {'crag': crag['id'], 'routes': [{'name': 'A', 'grade': '6a'}, {'name': 'B', 'grade': '??'}]}, 400)
        self.assertEqual(ClimbingRoute.objects.count(), 2)

    def test_a_sector_belongs_to_the_crag(self):
        crag, other = self.crag(), self.crag(name='Leonidio')
        sector = self.send('post', 'sectors/', {'crag': other['id'], 'name': 'Mars'}, 201)
        self.send('post', 'routes/', {'crag': crag['id'], 'name': 'X', 'sector': sector['id']}, 400)
        route = self.send('post', 'routes/', {'crag': other['id'], 'name': 'X', 'sector': sector['id']}, 201)
        self.send('delete', f"sectors/{sector['id']}/", status=204)
        self.assertIsNone(self.send('get', f"routes/{route['id']}/")['sector'])

    def test_a_changed_grade_is_read_again(self):
        route = self.routes(self.crag(), ('One', '6a'))[0]
        changed = self.send('patch', f"routes/{route['id']}/", {'grade': 'VII'})
        self.assertEqual((changed['grade'], changed['grade_system']), ('VII', 'uiaa'))
        self.assertEqual(self.send('patch', f"routes/{route['id']}/", {'name': 'New'})['grade_system'], 'uiaa')


class LogbookTests(ClimbingCase):
    def test_a_project_that_goes_is_no_longer_one(self):
        route = self.routes(self.crag(), ('One', '7a'))[0]
        self.send('patch', f"routes/{route['id']}/", {'is_project': True})
        self.climb(route, 'attempt')
        self.assertTrue(self.send('get', f"routes/{route['id']}/")['is_project'])
        self.climb(route, 'redpoint', tries=5, partner='Mari')
        after = self.send('get', f"routes/{route['id']}/")
        self.assertEqual((after['is_project'], after['best_style'], len(after['ascents'])), (False, 'redpoint', 2))

    def test_filters_and_the_recording_of_a_session(self):
        route = self.routes(self.crag(), ('One', '7a'))[0]
        visit = Visit.objects.create(location=Location.objects.get(), start_date='2026-05-01T08:00Z')
        session = Activity.objects.create(user=self.user, visit=visit, name='Day out')
        self.climb(route, 'attempt', activity=str(session.pk))
        self.climb(route, 'flash', '2025-05-01')
        self.assertEqual(self.send('get', f'ascents/?activity={session.pk}')['count'], 1)
        self.assertEqual(self.send('get', 'ascents/?year=2025')['results'][0]['route_name'], 'One')
        self.send('post', 'ascents/', {'route': route['id'], 'style': 'flash', 'date': '2099-01-01'}, 400)

    def test_numbers(self):
        easy, hard, yds, boulder = self.routes(self.crag(), ('E', '6a', 20), ('H', '7a', 30), ('Y', '5.10a', 25), ('B', '5'))
        self.send('patch', f"routes/{boulder['id']}/", {'discipline': 'boulder', 'grade': '6A', 'grade_system': 'font'})
        self.climb(easy, 'redpoint', '2025-04-01'), self.climb(easy, 'onsight', '2026-04-01')
        self.climb(yds, 'flash'), self.climb(boulder, 'flash'), self.climb(hard, 'attempt')
        self.climb(hard, 'redpoint', '2026-05-02')
        stats = self.send('get', 'stats/')
        self.assertEqual((stats['ascents'], stats['days'], stats['routes_sent'], stats['meters']), (6, 4, 4, 95))
        french, font = stats['pyramids']
        self.assertEqual([(s['grade'], s['onsight'], s['flash'], s['redpoint']) for s in french['grades']],
                         [('7a', 0, 0, 1), ('6a', 1, 1, 0)])
        self.assertEqual((french['hardest']['name'], str(french['hardest']['date'])), ('H', '2026-05-02'))
        self.assertEqual(font['system'], 'font')
        self.assertEqual([year['year'] for year in stats['years']], [2026, 2025])
        last = self.send('get', 'stats/?year=2025&discipline=sport')
        self.assertEqual((last['ascents'], last['pyramids'][0]['grades'][0]['redpoint'], len(last['years'])), (1, 1, 2))


class TopoTests(ClimbingCase):
    def setUp(self):
        super().setUp()
        self.wall = self.crag()
        self.route, self.other_route = self.routes(self.wall, ('One', '6a'), ('Two', '6b'))
        self.topo = self.send('post', 'topos/', {'crag': self.wall['id'], 'image': self.photo(self.wall['location']['id'])}, 201)
        self.line = {
            'route': self.route['id'], 'points': [[0.2, 0.9], [0.25, 0.123456]], 'markers': [{'type': 'bolt', 'x': 0.2, 'y': 0.5}],
        }

    def draw(self, *lines, status=200):
        return self.send('put', f"topos/{self.topo['id']}/lines/", {'lines': list(lines)}, status)

    def test_drawing_replaces_what_was_there(self):
        drawn = self.draw(self.line, {'route': self.other_route['id'], 'points': [[0, 0], [1, 1]]})
        self.assertEqual(len(drawn['lines']), 2)
        self.assertEqual(drawn['lines'][0]['points'][1], [0.25, 0.12346])
        self.assertIn('/media/images/', drawn['photo']['image'])
        self.assertEqual(len(self.draw(self.line)['lines']), 1)

    def test_what_cannot_be_drawn(self):
        self.draw(self.line, self.line, status=400)
        self.draw({**self.line, 'points': [[1.2, 0]]}, status=400)
        stranger = self.routes(self.crag(name='B'), ('X', '6a'))[0]
        self.draw({**self.line, 'route': stranger['id']}, status=400)

    def test_the_photo_is_one_of_the_crag_and_used_once(self):
        elsewhere = Location.objects.create(user=self.user, name='Other')
        self.send('post', 'topos/', {'crag': self.wall['id'], 'image': self.photo(elsewhere.pk)}, 400)
        self.send('post', 'topos/', {'crag': self.wall['id'], 'image': self.topo['image']}, 409)

    def test_a_deleted_topo_keeps_the_photo_and_a_deleted_photo_takes_the_topo(self):
        self.send('delete', f"topos/{self.topo['id']}/", status=204)
        self.assertEqual(ContentImage.objects.count(), 1)
        self.send('post', 'topos/', {'crag': self.wall['id'], 'image': self.topo['image']}, 201)
        ContentImage.objects.get().delete()
        self.assertFalse(Topo.objects.exists())


class ClimbingBackupTests(ClimbingCase):
    def test_everything_comes_back(self):
        crag = self.crag(approach='Up the scree.')
        sector = self.send('post', 'sectors/', {'crag': crag['id'], 'name': 'Main'}, 201)
        one, two = self.routes(crag, ('One', '6a', 20), ('Two', '6b'))
        self.send('patch', f"routes/{two['id']}/", {'sector': sector['id'], 'is_project': True})
        place = Location.objects.get()
        visit = Visit.objects.create(location=place, start_date='2026-05-01T08:00Z')
        visit.travelers.set([self.user])
        for name in ('Morning', 'Evening'):
            session = Activity.objects.create(user=self.user, visit=visit, name=name)
        self.climb(one, 'flash', activity=str(Activity.objects.get(name='Evening').pk), partner='Mari')
        topo = self.send('post', 'topos/', {'crag': crag['id'], 'image': self.photo(place.pk), 'sector': sector['id']}, 201)
        self.send('put', f"topos/{topo['id']}/lines/", {'lines': [{'route': two['id'], 'points': [[0.1, 0.9], [0.1, 0.2]]}]})

        backup = self.client.get('/api/backup/export/')
        upload = SimpleUploadedFile('backup.zip', backup.content, content_type='application/zip')
        response = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)

        after = Crag.objects.get()
        self.assertNotEqual(str(after.pk), crag['id'])
        self.assertEqual((after.location.name, after.approach), ('Kalymnos', 'Up the scree.'))
        ascent = Ascent.objects.get()
        self.assertEqual((ascent.route.name, ascent.partner, ascent.activity.name), ('One', 'Mari', 'Evening'))
        line = Topo.objects.get().lines.get()
        self.assertEqual((line.route.name, line.route.sector.name, line.route.is_project), ('Two', 'Main', True))
        self.assertEqual(line.points, [[0.1, 0.9], [0.1, 0.2]])
        self.assertIsNotNone(session)
