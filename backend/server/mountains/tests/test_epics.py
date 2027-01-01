import io
import json
import zipfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from adventures.models import Activity, ContentImage, Location, Visit
from adventures.tests.activities.factories import START
from adventures.tests.factories import PNG
from core.testing import make_user
from mountains.models import Epic, EpicPart
from mountains.tests.test_peaks import PeaksCase

DAY = timedelta(days=1)


class EpicTests(PeaksCase):
    def epic(self, *activities, status=201, **fields):
        return self.send('post', 'epics/', {'name': 'GR 11', 'activity_ids': [str(a.pk) for a in activities], **fields}, status)

    def photo(self, visit=None, **fields):
        return ContentImage.objects.create(
            user=self.user, content_object=visit or self.visit, image=SimpleUploadedFile('a.png', PNG), **fields,
        )

    def elsewhere(self, start=START + DAY):
        place = Location.objects.create(user=self.user, name='Hut')
        visit = Visit.objects.create(location=place, start_date=start, end_date=start)
        visit.travelers.set([self.user])
        return visit

    def test_activities_run_on_from_one_another(self):
        second = self.record(name='Day 2', start=START + DAY, distance=5000, elev_high=900, sport_type='ViaFerrata')
        first = self.record(name='Day 1', distance=5038, sport_type='Hike')
        made = self.epic(second, first)
        self.assertEqual([activity['name'] for activity in made['activities']], ['Day 1', 'Day 2'])
        self.assertEqual(made['activities'][0]['epic'], {'id': made['id'], 'name': 'GR 11'})
        self.assertEqual((made['totals']['distance'], made['totals']['highest'], made['totals']['count']), (10038, 900, 2))
        series = self.send('get', f"epics/{made['id']}/series/")
        self.assertEqual({len(series[name]) for name in ('latitude', 'distance', 'seconds', 'elevation')}, {len(series['speed'])})
        start = series['parts'][1]['start']
        self.assertEqual(series['distance'][start], 5038)
        self.assertAlmostEqual(series['distance'][-1], 10038, delta=1)
        self.assertEqual(series['seconds'][start], series['seconds'][start - 1])

    def test_days_follow_the_calendar_where_it_was(self):
        # 23:30 UTC is the next morning in Madrid. After a rest day comes day 3.
        late = self.record(name='Late', start=START.replace(hour=23, minute=30))
        rested = self.record(name='Rested', start=START + 3 * DAY, distance=7)
        undated = self.record(name='Undated', start=None)
        days = self.epic(undated, rested, late)['days']
        self.assertEqual([day['number'] for day in days], [1, 3, None])
        self.assertEqual(str(days[0]['date']), '2026-06-07')
        self.assertEqual(([str(pk) for pk in days[1]['activities']], days[1]['totals']['distance']), ([str(rested.pk)], 7))

    def test_a_trail_in_pieces_has_no_day_400(self):
        pieces = [self.record(name=str(n), start=START - n * 200 * DAY) for n in range(3)]
        self.assertEqual([day['number'] for day in self.epic(*pieces)['days']], [1, 2, 3])

    def test_many_long_days_stay_light(self):
        recordings = [self.record(name=str(n), start=START + n * DAY) for n in range(6)]
        made = self.epic(*recordings)
        series = self.send('get', f"epics/{made['id']}/series/")
        self.assertEqual(len(series['distance']), 6000)
        self.assertEqual([part['start'] for part in series['parts']], [0, 1000, 2000, 3000, 4000, 5000])

    def test_an_activity_is_part_of_one_epic(self):
        first, second = self.record(), self.record(name='Day 2', start=START + DAY)
        made = self.epic(first)
        answer = self.epic(first, second, name='Other', status=409)
        self.assertEqual((answer['code'], answer['epic']), ('epic.activity_taken', made['id']))
        self.assertEqual(Epic.objects.count(), 1)
        # Taken out of the one, it can go into another.
        self.send('patch', f"epics/{made['id']}/", {'activity_ids': [str(second.pk)]})
        self.epic(first, name='Other')
        self.assertEqual(self.send('patch', f"epics/{made['id']}/", {'name': 'New name'})['totals']['count'], 1)
        self.assertEqual(len(self.send('get', f'epics/?activity={second.pk}')), 1)

        self.client.delete(f"/api/epics/{made['id']}/")
        self.assertEqual(Activity.objects.count(), 2)

    def test_photos_and_the_cover(self):
        visit = self.elsewhere()
        second = self.record(name='Day 2', start=START + DAY)
        Activity.objects.filter(pk=second.pk).update(visit=visit)
        made = self.epic(self.record(), second)
        self.assertIsNone(made['cover'])
        one, two, three = self.photo(), self.photo(visit), self.photo(visit, is_primary=True)
        url = f"epics/{made['id']}/"
        self.assertEqual([p['activities'] == [str(second.pk)] for p in self.send('get', f'{url}photos/')], [False, True, True])
        self.assertEqual(self.send('get', url)['cover']['id'], str(three.pk))
        self.assertEqual(self.send('patch', url, {'cover_image': str(two.pk)})['cover']['id'], str(two.pk))
        other = self.photo(self.elsewhere())
        self.send('patch', url, {'cover_image': str(other.pk)}, 400)
        # Its activity leaves, and takes the cover with it.
        self.send('patch', url, {'activity_ids': [str(Activity.objects.exclude(pk=second.pk).get().pk)]})
        self.assertEqual(self.send('get', url)['cover']['id'], str(one.pk))

    def test_only_your_own(self):
        mine = self.record()
        made = self.epic(mine)
        self.client.force_authenticate(make_user('other'))
        self.epic(mine, status=400)
        self.send('get', f"epics/{made['id']}/", status=404)

    def test_no_tracks(self):
        self.send('get', f"epics/{self.epic()['id']}/series/", status=404)

    def test_the_log_shows_an_epic_once(self):
        alone = self.record(name='Alone', start=START - DAY, distance=1, sport_type='Hike')
        days = [self.record(name=f'Day {n}', start=START + n * DAY, distance=10, sport_type='Hike') for n in range(3)]
        self.epic(*days)
        log = self.send('get', 'activities/log/?group_epics=true')
        self.assertEqual([row['name'] for row in log['results']], ['Day 2', 'Alone'])
        self.assertEqual((log['count'], log['totals']['count'], log['totals']['distance']), (2, 4, 31))
        self.assertEqual(self.send('get', 'activities/log/')['count'], 4)
        # Narrowed down, what is left of it still stands for it.
        until = self.send('get', f'activities/log/?group_epics=true&until={(START + DAY).date()}')
        self.assertEqual([row['name'] for row in until['results']], ['Day 1', 'Alone'])
        since = self.send('get', f'activities/log/?since={START.date()}&until={START.date()}')
        self.assertEqual([row['name'] for row in since['results']], ['Day 0'])
        self.assertIsNone(self.send('get', f'activities/log/?until={alone.start_date.date()}')['results'][0]['epic'])

    def backup(self, change=None):
        content = self.client.get('/api/backup/export/').content
        if change:
            source, out = zipfile.ZipFile(io.BytesIO(content)), io.BytesIO()
            with zipfile.ZipFile(out, 'w') as target:
                for name in source.namelist():
                    target.writestr(name, json.dumps(change(json.loads(source.read(name)))) if name == 'data.json' else source.read(name))
            content = out.getvalue()
        upload = SimpleUploadedFile('backup.zip', content, content_type='application/zip')
        response = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)

    def test_a_backup_brings_everything_back(self):
        made = self.epic(self.record(), self.record(name='Day 2', start=START + DAY), notes='Rain')
        self.photo(source_url='https://example.com/1.png')
        chosen = self.photo(source_url='https://example.com/2.png')
        self.send('patch', f"epics/{made['id']}/", {'cover_image': str(chosen.pk)})
        self.backup()
        after = Epic.objects.get()
        self.assertEqual((after.notes, after.parts.count()), ('Rain', 2))
        self.assertEqual(after.cover_image.source_url, 'https://example.com/2.png')

    def test_a_backup_from_before_epics(self):
        self.epic(self.record())

        def older(data):
            rows = data.pop('epics')
            return {**data, 'traverses': [{k: row[k] for k in ('name', 'notes', 'activities')} for row in 2 * rows]}

        self.backup(older)
        self.assertEqual([epic.parts.count() for epic in Epic.objects.order_by('created_at')], [1, 0])


class CarryOverTests(TransactionTestCase):
    """What was a traverse is an epic afterwards."""

    def test_traverses_become_epics(self):
        user = make_user('walker')
        visit = Visit.objects.create(location=Location.objects.create(user=user, name='A'), start_date=START)
        activities = [Activity.objects.create(user=user, visit=visit, name=name).pk for name in 'ab']
        latest = MigrationExecutor(connection).loader.graph.leaf_nodes()
        before = [('mountains', '0002_peaks_and_traverses')]
        # Also when this fails: the other tests want today's tables.
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(latest))
        executor = MigrationExecutor(connection)
        executor.migrate(before)
        Traverse = executor.loader.project_state(before).apps.get_model('mountains', 'Traverse')
        first, second = (Traverse.objects.create(user_id=user.pk, name=name) for name in ('First', 'Second'))
        first.activities.set(activities)
        second.activities.set(activities[:1])

        MigrationExecutor(connection).migrate(latest)
        self.assertEqual(Epic.objects.get(pk=first.pk).name, 'First')
        self.assertEqual([part.epic_id for part in EpicPart.objects.all()], [first.pk, first.pk])
