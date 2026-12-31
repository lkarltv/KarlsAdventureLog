"""
Crags, the routes on them, topos and the ascents logged.

A crag is one of the user's places (a ``Location``) with climbing on it, so its position, photos,
visits and tags are the place's own. All of it belongs to the place's owner and is seen by them only.
"""

import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from adventures.models import Activity, ContentImage, Location
from adventures.utils.grades import GRADE_SYSTEM_CHOICES


class Row(models.Model):
    id = models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Crag(Row):
    class Aspect(models.TextChoices):
        N = 'N', 'North'
        NE = 'NE', 'Northeast'
        E = 'E', 'East'
        SE = 'SE', 'Southeast'
        S = 'S', 'South'
        SW = 'SW', 'Southwest'
        W = 'W', 'West'
        NW = 'NW', 'Northwest'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='crags')
    location = models.OneToOneField(Location, on_delete=models.CASCADE, related_name='crag')
    approach = models.TextField(blank=True)
    approach_minutes = models.PositiveIntegerField(null=True, blank=True)
    descent = models.TextField(blank=True)
    aspect = models.CharField(max_length=2, choices=Aspect.choices, blank=True)
    rock = models.CharField(max_length=60, blank=True)

    def __str__(self):
        return self.location.name


class Sector(Row):
    crag = models.ForeignKey(Crag, on_delete=models.CASCADE, related_name='sectors')
    name = models.CharField(max_length=200)
    notes = models.TextField(blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ('position', 'created_at', 'pk')

    def __str__(self):
        return self.name


class ClimbingRoute(Row):
    class Discipline(models.TextChoices):
        SPORT = 'sport', 'Sport'
        TRAD = 'trad', 'Trad'
        MULTI_PITCH = 'multi_pitch', 'Multi-pitch'
        BOULDER = 'boulder', 'Boulder'
        VIA_FERRATA = 'via_ferrata', 'Via ferrata'
        ALPINE = 'alpine', 'Alpine'
        ICE = 'ice', 'Ice'

    crag = models.ForeignKey(Crag, on_delete=models.CASCADE, related_name='routes')
    sector = models.ForeignKey(Sector, on_delete=models.SET_NULL, null=True, blank=True, related_name='routes')
    name = models.CharField(max_length=200)
    discipline = models.CharField(max_length=20, choices=Discipline.choices, default=Discipline.SPORT)
    grade = models.CharField(max_length=20, blank=True)
    grade_system = models.CharField(max_length=20, choices=GRADE_SYSTEM_CHOICES, blank=True)
    length = models.PositiveIntegerField(null=True, blank=True, help_text='Meters.')
    pitches = models.PositiveIntegerField(null=True, blank=True)
    bolts = models.PositiveIntegerField(null=True, blank=True)
    stars = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(5)])
    notes = models.TextField(blank=True)
    is_project = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ('position', 'created_at', 'pk')

    def __str__(self):
        return f'{self.name} {self.grade}'.strip()


class Topo(Row):
    """A photo of the crag that routes are drawn on. The photo is one of the place's own."""

    crag = models.ForeignKey(Crag, on_delete=models.CASCADE, related_name='topos')
    sector = models.ForeignKey(Sector, on_delete=models.SET_NULL, null=True, blank=True, related_name='topos')
    image = models.OneToOneField(ContentImage, on_delete=models.CASCADE, related_name='topo')
    name = models.CharField(max_length=200, blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ('position', 'created_at', 'pk')


class TopoLine(models.Model):
    """
    A route on a topo. Positions are parts of the photo's width and height (0 to 1), from its top left
    corner, so they hold at any size.
    """

    class Marker(models.TextChoices):
        BOLT = 'bolt', 'Bolt'
        ANCHOR = 'anchor', 'Anchor or belay'
        START = 'start', 'Start'
        TOP = 'top', 'Top'
        CRUX = 'crux', 'Crux'

    topo = models.ForeignKey(Topo, on_delete=models.CASCADE, related_name='lines')
    route = models.ForeignKey(ClimbingRoute, on_delete=models.CASCADE, related_name='lines')
    points = models.JSONField(default=list)   # [[x, y], ...]
    markers = models.JSONField(default=list)  # [{"type": "bolt", "x": ..., "y": ...}, ...]

    class Meta:
        ordering = ('pk',)
        constraints = [models.UniqueConstraint(fields=['topo', 'route'], name='one_line_per_route_on_a_topo')]


class Ascent(Row):
    class Style(models.TextChoices):
        ONSIGHT = 'onsight', 'Onsight'
        FLASH = 'flash', 'Flash'
        REDPOINT = 'redpoint', 'Redpoint'
        TOP_ROPE = 'top_rope', 'Top rope'
        HUNG = 'hung', 'With rests'
        ATTEMPT = 'attempt', 'Attempt'

    route = models.ForeignKey(ClimbingRoute, on_delete=models.CASCADE, related_name='ascents')
    date = models.DateField()
    style = models.CharField(max_length=20, choices=Style.choices)
    tries = models.PositiveIntegerField(null=True, blank=True)
    partner = models.CharField(max_length=200, blank=True)
    felt_grade = models.CharField(max_length=20, blank=True)
    rating = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    notes = models.TextField(blank=True)
    # The recording of that session.
    activity = models.ForeignKey(Activity, on_delete=models.SET_NULL, null=True, blank=True, related_name='ascents')

    class Meta:
        ordering = ('-date', '-created_at', 'pk')
        indexes = [models.Index(fields=['route', 'date'])]


# The ways of climbing a route clean on lead, or a boulder to its top: these count as done.
SENDS = (Ascent.Style.ONSIGHT, Ascent.Style.FLASH, Ascent.Style.REDPOINT)
# Best first.
STYLE_ORDER = tuple(Ascent.Style.values)
