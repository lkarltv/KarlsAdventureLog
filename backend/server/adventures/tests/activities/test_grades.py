from django.test import SimpleTestCase

from adventures.services.activities import normalize_sport_type
from adventures.utils.grades import (
    _EQUIVALENTS,
    GRADE_SYSTEM_CHOICES,
    GRADES,
    SPORT_GRADE_SYSTEMS,
    default_system,
    french_equivalent,
    normalize_grade,
)
from adventures.utils.sports_types import SPORT_CATEGORIES, SPORT_TYPE_CHOICES


class GradeTests(SimpleTestCase):
    def test_a_grade_is_written_as_its_system_writes_it(self):
        for system, raw, written in (
            ('french', '6A+', '6a+'),
            ('font', '6a+', '6A+'),
            ('uiaa', 'vi+', 'VI+'),
            ('uiaa', '6+', 'VI+'),
            ('uiaa', '7\u2212', 'VII-'),
            ('yds', '5.10A', '5.10a'),
            ('v_scale', 'v5', 'V5'),
            ('via_ferrata', 'c/d', 'C/D'),
            ('french_via_ferrata', 'td-', 'TD-'),
            ('sac_hiking', 't4', 'T4'),
            ('ice', 'wi 4+', 'WI4+'),
            ('other', '  E1   5b ', 'E1 5b'),
        ):
            with self.subTest(system=system, raw=raw):
                self.assertEqual(normalize_grade(system, raw), written)

    def test_a_grade_of_another_system_is_refused(self):
        for system, raw in (('french', '5.10a'), ('uiaa', '13'), ('sac_hiking', 'T7'), ('other', ' '), ('other', 'x' * 21)):
            with self.subTest(system=system, raw=raw):
                self.assertIsNone(normalize_grade(system, raw))

    def test_french_systems_are_the_defaults(self):
        self.assertEqual(default_system('RockClimbing'), 'french')
        self.assertEqual(default_system('Bouldering'), 'font')
        self.assertEqual(default_system('ViaFerrata'), 'french_via_ferrata')
        self.assertEqual(default_system('Mountaineering'), 'french_alpine')
        self.assertEqual(default_system('Golf'), 'french')

    def test_the_tables_only_name_grades_and_sports_that_exist(self):
        self.assertEqual(set(GRADES), {key for key, _ in GRADE_SYSTEM_CHOICES})
        sports = {key for key, _ in SPORT_TYPE_CHOICES}
        self.assertLessEqual(set(SPORT_GRADE_SYSTEMS), sports)
        self.assertEqual({sport for group in SPORT_CATEGORIES.values() for sport in group}, sports)
        for system, table in _EQUIVALENTS.items():
            target = 'font' if system == 'v_scale' else 'french'
            self.assertLessEqual(set(table), set(GRADES[system]))
            self.assertLessEqual(set(table.values()), set(GRADES[target]))
            # Harder in one scale is never easier in the other.
            ranks = [GRADES[target].index(table[grade]) for grade in GRADES[system] if grade in table]
            self.assertEqual(ranks, sorted(ranks), system)

    def test_equivalents(self):
        self.assertEqual(french_equivalent('yds', '5.10a'), '6a')
        self.assertEqual(french_equivalent('uiaa', 'VII'), '6b')
        self.assertIsNone(french_equivalent('french', '6a'))

    def test_watches_name_the_mountain_sports(self):
        self.assertEqual(normalize_sport_type('generic', 'mountaineering'), 'Mountaineering')
        self.assertEqual(normalize_sport_type('bouldering', 'rock_climbing'), 'Bouldering')
        self.assertEqual(normalize_sport_type('Via Ferrata'), 'ViaFerrata')
