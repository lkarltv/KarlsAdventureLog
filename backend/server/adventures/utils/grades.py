"""
Grades: how hard a climb, a via ferrata, a mountain route or a hike is.

A grade is stored as it was given, with the system it is in. French systems are the default:
French sport grades for rock, Fontainebleau for boulders, and the French scales for via ferrata
and alpine routes. ``french_equivalent`` is only ever a rough guide: scales do not line up exactly.
"""

from __future__ import annotations

import re

FRENCH = 'french'
OTHER = 'other'
OTHER_MAX_LENGTH = 20


def _with_signs(*bases):
    return tuple(base + sign for base in bases for sign in ('-', '', '+'))


_ALPINE = ('F', 'F+', *_with_signs('PD', 'AD', 'D', 'TD'), 'ED-', 'ED', 'ED+')
_FRENCH = (
    # Guidebooks also give easy routes a number alone.
    '1', '2', '3', '3+', '4', '4a', '4b', '4+', '4c', '5', '5a', '5a+', '5b', '5b+', '5+', '5c', '5c+',
    *(f'{number}{letter}{sign}' for number in (6, 7, 8, 9) for letter in 'abc' for sign in ('', '+')),
)
_FONT = (
    '3', '4', '4+', '5', '5+',
    *(f'{number}{letter}{sign}' for number in (6, 7, 8) for letter in 'ABC' for sign in ('', '+')), '9A',
)
_ROMAN = ('I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII')
_YDS = (
    *(f'5.{number}' for number in range(0, 10)),
    *(f'5.{number}{letter}' for number in range(10, 16) for letter in 'abcd'),
)

# Easiest to hardest within each system. ``other`` takes any short text.
GRADES = {
    FRENCH: _FRENCH,
    'font': _FONT,
    'french_alpine': (*_ALPINE, 'ABO'),
    'french_via_ferrata': _ALPINE,
    'uiaa': _with_signs(*_ROMAN),
    'yds': _YDS,
    'v_scale': ('VB', *(f'V{number}' for number in range(0, 18))),
    'via_ferrata': ('A', 'A/B', 'B', 'B/C', 'C', 'C/D', 'D', 'D/E', 'E', 'E/F', 'F'),
    'sac_hiking': ('T1', 'T2', 'T3', 'T4', 'T5', 'T6'),
    'ice': tuple(f'WI{number}{sign}' for number in range(1, 8) for sign in ('', '+')),
    OTHER: (),
}

GRADE_SYSTEM_CHOICES = [
    (FRENCH, 'French'),
    ('font', 'Fontainebleau'),
    ('french_alpine', 'French alpine (F to ABO)'),
    ('french_via_ferrata', 'French via ferrata (F to ED)'),
    ('uiaa', 'UIAA'),
    ('yds', 'Yosemite (YDS)'),
    ('v_scale', 'V-scale'),
    ('via_ferrata', 'Via ferrata A to F'),
    ('sac_hiking', 'SAC hiking (T1 to T6)'),
    ('ice', 'Water ice (WI)'),
    (OTHER, 'Other'),
]

# The systems that make sense for a sport, its default first. Any system is accepted for any sport.
SPORT_GRADE_SYSTEMS = {
    'RockClimbing': (FRENCH, 'uiaa', 'yds', 'french_alpine', OTHER),
    'Bouldering': ('font', 'v_scale', OTHER),
    'ViaFerrata': ('french_via_ferrata', 'via_ferrata', OTHER),
    'Mountaineering': ('french_alpine', FRENCH, 'uiaa', 'yds', 'sac_hiking', OTHER),
    'IceClimbing': ('ice', 'french_alpine', OTHER),
    'Hike': ('sac_hiking', OTHER),
    'TrailRun': ('sac_hiking', OTHER),
}

_CANONICAL = {system: {grade.lower(): grade for grade in grades} for system, grades in GRADES.items()}
_ARABIC_UIAA = {str(number): roman for number, roman in enumerate(_ROMAN, start=1)}

_YDS_TO_FRENCH = {
    '5.0': '1', '5.1': '2', '5.2': '2', '5.3': '3', '5.4': '4a', '5.5': '4b', '5.6': '4c', '5.7': '5a',
    '5.8': '5b', '5.9': '5c', '5.10a': '6a', '5.10b': '6a+', '5.10c': '6b', '5.10d': '6b+', '5.11a': '6c',
    '5.11b': '6c', '5.11c': '6c+', '5.11d': '7a', '5.12a': '7a+', '5.12b': '7b', '5.12c': '7b+',
    '5.12d': '7c', '5.13a': '7c+', '5.13b': '8a', '5.13c': '8a+', '5.13d': '8b', '5.14a': '8b+',
    '5.14b': '8c', '5.14c': '8c+', '5.14d': '9a', '5.15a': '9a+', '5.15b': '9b', '5.15c': '9b+', '5.15d': '9c',
}
_UIAA_TO_FRENCH = {
    'I': '1', 'II': '2', 'III': '3', 'IV': '4a', 'IV+': '4b', 'V-': '4c', 'V': '5a', 'V+': '5a', 'VI-': '5b',
    'VI': '5c', 'VI+': '6a', 'VII-': '6a+', 'VII': '6b', 'VII+': '6b+', 'VIII-': '6c+', 'VIII': '7a',
    'VIII+': '7a+', 'IX-': '7b+', 'IX': '7c', 'IX+': '8a', 'X-': '8a+', 'X': '8b', 'X+': '8b+',
    'XI-': '8c+', 'XI': '9a', 'XI+': '9a+', 'XII-': '9b+', 'XII': '9c',
}
_V_TO_FONT = {
    'VB': '3', 'V0': '4', 'V1': '5', 'V2': '5+', 'V3': '6A', 'V4': '6B', 'V5': '6C', 'V6': '7A', 'V7': '7A+',
    'V8': '7B', 'V9': '7C', 'V10': '7C+', 'V11': '8A', 'V12': '8A+', 'V13': '8B', 'V14': '8B+', 'V15': '8C',
    'V16': '8C+', 'V17': '9A',
}
_EQUIVALENTS = {'yds': _YDS_TO_FRENCH, 'uiaa': _UIAA_TO_FRENCH, 'v_scale': _V_TO_FONT}


def default_system(sport_type):
    """The system a grade is read in when none is named: the sport's, else French."""
    return SPORT_GRADE_SYSTEMS.get(sport_type, (FRENCH,))[0]


def normalize_grade(system, raw):
    """``raw`` as the system writes it ("6A+" is "6a+" in French), or None when it is not one of its grades."""
    text = ' '.join(str(raw).split())
    if system == OTHER:
        return text if 0 < len(text) <= OTHER_MAX_LENGTH else None
    text = text.replace(' ', '').replace('\u2212', '-').replace('\u2013', '-')
    if system == 'uiaa':
        arabic = re.fullmatch(r'(\d+)([+-]?)', text)
        if arabic and arabic.group(1) in _ARABIC_UIAA:
            text = _ARABIC_UIAA[arabic.group(1)] + arabic.group(2)
    return _CANONICAL.get(system, {}).get(text.lower())


def french_equivalent(system, grade):
    """About what a rock or boulder grade is in French or Fontainebleau grades; None when it has none."""
    return _EQUIVALENTS.get(system, {}).get(grade)
