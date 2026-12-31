from django.test import SimpleTestCase

from core.zone_lookup import timezone_at


class TimezoneAtTests(SimpleTestCase):
    def test_on_land(self):
        self.assertEqual(timezone_at(46.5, 12.1), 'Europe/Rome')
        self.assertEqual(timezone_at(59.4, 24.7), 'Europe/Tallinn')

    def test_at_sea_there_is_none(self):
        self.assertIsNone(timezone_at(40.0, -30.0))
