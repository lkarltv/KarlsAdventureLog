from django.test import SimpleTestCase
from django.urls import get_resolver
from rest_framework.test import APITestCase

from adventures.models import Collection, Location
from core.testing import make_user
from users.key_scopes import KeyScopeDenied, ensure_key_allows
from users.models import APIKey


class ScopeRuleTests(SimpleTestCase):
    def allowed(self, scope, method, path):
        try:
            ensure_key_allows(scope, method, path)
        except KeyScopeDenied:
            return False
        return True

    def test_what_an_edit_key_may_write(self):
        for method, path, expected in (
            ('POST', '/api/locations/', True), ('PATCH', '/api/collections/1/', True),
            ('PUT', '/api/climbing/topos/1/lines/', True), ('POST', '/api/integrations/immich/track-photos/', True),
            ('POST', '/api/integrations/immich/untagged/place/', True), ('POST', '/api/collections/1/itinerary-items/', True),
            ('DELETE', '/api/locations/1/', False), ('PATCH', '/api/account/', False), ('PATCH', '/api/account.json', False),
            ('POST', '/api/account/api-keys/', False), ('POST', '/api/account/api-keys/current/', False),
            ('POST', '/api/backup/import/', False), ('POST', '/api/integrations/immich/', False),
            ('POST', '/api/integrations/wanderer/', False), ('POST', '/api/collections/1/guest-links/', False),
            ('POST', '/api/collections/1/guest-links.json', False), ('POST', '/api/collections/1/invites/', False),
            ('POST', '/api/collections/1/leave/', False), ('POST', '/api/visits/1/undo/', False),
        ):
            with self.subTest(method=method, path=path):
                self.assertEqual(self.allowed('edit', method, path), expected)
                self.assertFalse(self.allowed('read', method, path))
                self.assertTrue(self.allowed('full', method, path))

    def test_what_a_limited_key_may_not_read(self):
        for path, expected in (
            ('/api/locations/', True), ('/api/account/', True), ('/api/account/api-keys/current/', True),
            ('/api/account/api-keys/', False), ('/api/account/api-keys/current/../', False), ('/api/backup/export/', False),
            ('/api/collections/1/sharing/', False), ('/api/collections/1/sharing.json', False),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.allowed('read', 'GET', path), expected)
                self.assertEqual(self.allowed('edit', 'GET', path), expected)

    def test_the_rules_name_routes_that_exist(self):
        # A renamed route must not slip out of the rules unseen.
        for path in ('/api/account/api-keys/', '/api/backup/import/', '/api/integrations/immich/', '/api/visits/1/undo/',
                     '/api/collections/1/sharing/', '/api/collections/1/guest-links/', '/api/collections/1/members/1/',
                     '/api/collections/1/leave/', '/api/collections/1/share-link/reset/'):
            get_resolver().resolve(path)


class ScopedKeyTests(APITestCase):
    def setUp(self):
        self.user = make_user('climber')
        self.place = Location.objects.create(user=self.user, name='Ridge')

    def use(self, scope):
        _, raw = APIKey.generate(self.user, scope, scope)
        self.client.credentials(HTTP_X_API_KEY=raw)

    def test_a_read_key(self):
        self.use('read')
        self.assertEqual(self.client.get('/api/locations/').data['count'], 1)
        self.assertEqual(self.client.get('/api/account/api-keys/current/').data['scope'], 'read')
        response = self.client.patch(f'/api/locations/{self.place.pk}/', {'name': 'X'}, format='json')
        self.assertEqual((response.status_code, response.data['code']), (403, 'api_key_scope'))

    def test_an_edit_key(self):
        self.use('edit')
        self.assertEqual(self.client.patch(f'/api/locations/{self.place.pk}/', {'name': 'X'}, format='json').status_code, 200)
        self.assertEqual(self.client.delete(f'/api/locations/{self.place.pk}/').status_code, 403)
        collection = Collection.objects.create(user=self.user, name='Trip')
        self.assertEqual(self.client.get(f'/api/collections/{collection.pk}/sharing/').status_code, 403)
        self.assertEqual(self.client.post('/api/account/api-keys/', {'name': 'more'}, format='json').status_code, 403)
        self.assertTrue(Location.objects.exists())

    def test_keys_from_before_and_new_ones(self):
        self.use('full')
        made = self.client.post('/api/account/api-keys/', {'name': 'plain'}, format='json')
        self.assertEqual((made.status_code, made.data['scope']), (201, 'full'))
        made = self.client.post('/api/account/api-keys/', {'name': 'agent', 'scope': 'edit'}, format='json')
        self.assertEqual(made.data['scope'], 'edit')
        self.assertEqual(self.client.delete(f'/api/locations/{self.place.pk}/').status_code, 204)

    def test_a_session_has_no_key(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get('/api/account/api-keys/current/').status_code, 404)
