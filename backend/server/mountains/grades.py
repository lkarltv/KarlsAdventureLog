"""Grades of routes: which system a kind of climbing uses, and one ladder to compare them on."""

from __future__ import annotations

import re

from adventures.utils.grades import FRENCH, GRADES, OTHER, french_equivalent, normalize_grade
from core.errors import ServiceError

DISCIPLINE_SYSTEMS = {
    'sport': FRENCH, 'trad': FRENCH, 'multi_pitch': FRENCH, 'boulder': 'font',
    'via_ferrata': 'french_via_ferrata', 'alpine': 'french_alpine', 'ice': 'ice',
}
_LADDER = {'yds': FRENCH, 'uiaa': FRENCH, 'v_scale': 'font'}
# Written so that no other system could be meant. "4+" could be any of three, so it stays French.
_UNMISTAKABLE = (('yds', r'5\.\d+[a-d]?'), ('v_scale', r'V(B|\d+)'), ('ice', r'WI\d[+-]?'), ('uiaa', r'[IVX]+[+-]?'))


class GradeError(ServiceError):
    code = 'climbing.unknown_grade'


def read_grade(grade, system, discipline):
    """``(grade, system)`` as stored. Without a system: the discipline's, unless the grade names another by itself."""
    grade = (grade or '').strip()
    if not grade:
        return '', ''
    tried = system or DISCIPLINE_SYSTEMS.get(discipline, FRENCH)
    found = normalize_grade(tried, grade)
    if found is None and not system:
        for other, pattern in _UNMISTAKABLE:
            if re.fullmatch(pattern, grade, re.IGNORECASE) and normalize_grade(other, grade):
                return normalize_grade(other, grade), other
    if found is None:
        raise GradeError(
            f'"{grade}" is not a grade in this system ({tried}). Use "{OTHER}" to keep it as written.',
        )
    return found, tried


def ladder(grade, system):
    """``(system, grade, position)`` on the scale it is compared on: French for ropes, Fontainebleau for boulders."""
    if system in _LADDER:
        equivalent = french_equivalent(system, grade)
        if equivalent:
            system, grade = _LADDER[system], equivalent
    known = GRADES.get(system, ())
    return system, grade, known.index(grade) if grade in known else -1
