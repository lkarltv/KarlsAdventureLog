from rest_framework.test import APITestCase

from users.models import CustomUser


class TrackPreferencesTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(username='walker', password='testpassword')
        self.client.force_authenticate(self.user)

    def save(self, **changes):
        return self.client.patch('/api/account/', changes, format='json')

    def test_photo_size_and_max_heart_rate(self):
        self.assertEqual(self.user.track_photo_size, 150)
        response = self.save(track_photo_size=500, max_heart_rate=188)
        self.assertEqual((response.data['track_photo_size'], response.data['max_heart_rate']), (500, 188))
        self.assertIsNone(self.save(max_heart_rate=None).data['max_heart_rate'])
        for changes in ({'track_photo_size': 99}, {'track_photo_size': 501}, {'max_heart_rate': 20}):
            with self.subTest(changes=changes):
                self.assertEqual(self.save(**changes).status_code, 400)

    def test_they_are_nobody_elses_business(self):
        self.user.profile_visibility = 'public'
        self.user.save()
        self.client.force_authenticate(CustomUser.objects.create_user(username='other', password='testpassword'))
        body = str(self.client.get('/api/users/walker/').data)
        self.assertIn('walker', body)
        self.assertNotIn('max_heart_rate', body)
