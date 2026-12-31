"""How crags, routes, topos and ascents look over the API."""

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from adventures.models import Activity, ContentImage, Location
from adventures.serializers.media import ContentImageSerializer
from adventures.utils.grades import GRADE_SYSTEM_CHOICES, french_equivalent
from mountains.models import Ascent, ClimbingRoute, Crag, Sector, Topo, TopoLine
from mountains.services.climbing import best_style, grade_fields

__all__ = [
    'AscentQuerySerializer', 'AscentSerializer', 'ClimbingRouteSerializer', 'ClimbingStatsQuerySerializer',
    'ClimbingStatsSerializer', 'CragCreateSerializer', 'CragListQuerySerializer', 'CragListSerializer', 'CragSerializer',
    'RouteQuerySerializer', 'RoutesAddSerializer', 'SectorSerializer', 'TopoLinesSerializer', 'TopoSerializer',
]


class OwnedField(serializers.PrimaryKeyRelatedField):
    """The id of one of the user's own records; anyone else's does not exist."""

    def __init__(self, owner='user', **kwargs):
        self.owner = owner
        super().__init__(**kwargs)

    def get_queryset(self):
        request = self.context.get('request')
        rows = super().get_queryset()
        return rows.filter(**{self.owner: request.user}) if request else rows.none()


class SameCragMixin:
    """A record stays at its crag, and its sector is one of that crag's."""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        crag = attrs.get('crag') or getattr(self.instance, 'crag', None)
        if self.instance is not None and crag != self.instance.crag:
            raise serializers.ValidationError({'crag': 'This cannot move to another crag.'})
        if attrs.get('sector') and crag and attrs['sector'].crag_id != crag.pk:
            raise serializers.ValidationError({'sector': 'This sector is at another crag.'})
        return attrs


class SectorSerializer(SameCragMixin, serializers.ModelSerializer):
    crag = OwnedField(queryset=Crag.objects.all())

    class Meta:
        model = Sector
        fields = ['id', 'crag', 'name', 'notes', 'position']


class AscentSerializer(serializers.ModelSerializer):
    route = OwnedField(queryset=ClimbingRoute.objects.all(), owner='crag__user')
    activity = OwnedField(
        queryset=Activity.objects.all(), required=False, allow_null=True, help_text='The recording of that session.',
    )
    route_name = serializers.CharField(source='route.name', read_only=True)
    route_grade = serializers.CharField(source='route.grade', read_only=True)
    grade_system = serializers.CharField(source='route.grade_system', read_only=True)
    discipline = serializers.ChoiceField(
        source='route.discipline', choices=ClimbingRoute.Discipline.choices, read_only=True,
    )
    crag = serializers.UUIDField(source='route.crag_id', read_only=True)
    crag_name = serializers.CharField(source='route.crag.location.name', read_only=True)

    class Meta:
        model = Ascent
        fields = [
            'id', 'route', 'date', 'style', 'tries', 'partner', 'felt_grade', 'rating', 'notes', 'activity',
            'route_name', 'route_grade', 'grade_system', 'discipline', 'crag', 'crag_name',
        ]

    def validate_date(self, value):
        # A day ahead somewhere on earth is still today there.
        if value > timezone.now().date() + timezone.timedelta(days=1):
            raise serializers.ValidationError('An ascent cannot be in the future.')
        return value

    def validate_route(self, value):
        if self.instance is not None and value != self.instance.route:
            raise serializers.ValidationError('An ascent cannot move to another route.')
        return value


class RouteFieldsSerializer(serializers.ModelSerializer):
    """What someone writes about a route."""

    grade = serializers.CharField(
        max_length=20, required=False, allow_blank=True,
        help_text='Read in `grade_system`. Without one: in the French system of the discipline, or in the '
        'system only this grade could be in, such as 5.10a, V5, WI4 or VII+.',
    )
    grade_system = serializers.ChoiceField(choices=GRADE_SYSTEM_CHOICES, required=False, allow_blank=True)

    class Meta:
        model = ClimbingRoute
        fields = [
            'sector', 'name', 'discipline', 'grade', 'grade_system', 'length', 'pitches', 'bolts', 'stars', 'notes',
            'is_project', 'position',
        ]
        extra_kwargs = {'position': {'required': False}}

    def validate(self, attrs):
        return grade_fields(super().validate(attrs), self.instance)


class ClimbingRouteSerializer(SameCragMixin, RouteFieldsSerializer):
    crag = OwnedField(queryset=Crag.objects.all())
    crag_name = serializers.CharField(source='crag.location.name', read_only=True)
    grade_french = serializers.SerializerMethodField(
        help_text='About the same grade in the French or Fontainebleau system, for one given in another.'
    )
    best_style = serializers.SerializerMethodField(help_text='The best way you climbed it; null if you never tried it.')
    ascents = AscentSerializer(many=True, read_only=True)

    class Meta(RouteFieldsSerializer.Meta):
        fields = ['id', 'crag', 'crag_name', *RouteFieldsSerializer.Meta.fields, 'grade_french', 'best_style', 'ascents']

    def get_grade_french(self, obj) -> str | None:
        return french_equivalent(obj.grade_system, obj.grade) if obj.grade else None

    @extend_schema_field(serializers.ChoiceField(choices=Ascent.Style.choices, allow_null=True))
    def get_best_style(self, obj):
        return best_style(obj.ascents.all())


class RoutesAddSerializer(serializers.Serializer):
    crag = OwnedField(queryset=Crag.objects.all())
    routes = RouteFieldsSerializer(many=True, allow_empty=False, max_length=300)

    def validate(self, attrs):
        for row in attrs['routes']:
            if row.get('sector') and row['sector'].crag_id != attrs['crag'].pk:
                raise serializers.ValidationError({'routes': 'This sector is at another crag.'})
        return attrs


class PointField(serializers.ListField):
    """``[x, y]``, each a part (0 to 1) of the photo's width and height."""

    child = serializers.FloatField(min_value=0, max_value=1)

    def __init__(self, **kwargs):
        super().__init__(min_length=2, max_length=2, **kwargs)

    def to_internal_value(self, data):
        return [round(value, 5) for value in super().to_internal_value(data)]


class TopoMarkerSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=TopoLine.Marker.choices)
    x = serializers.FloatField(min_value=0, max_value=1)
    y = serializers.FloatField(min_value=0, max_value=1)


class TopoLineSerializer(serializers.ModelSerializer):
    route = OwnedField(queryset=ClimbingRoute.objects.all(), owner='crag__user')
    points = serializers.ListField(
        child=PointField(), max_length=500,
        help_text='The line from bottom to top: [x, y] pairs, 0 to 1, from the top left corner of the photo.',
    )
    markers = TopoMarkerSerializer(many=True, required=False, max_length=200)

    class Meta:
        model = TopoLine
        fields = ['route', 'points', 'markers']


class TopoLinesSerializer(serializers.Serializer):
    lines = TopoLineSerializer(many=True, max_length=200)


class TopoSerializer(SameCragMixin, serializers.ModelSerializer):
    crag = OwnedField(queryset=Crag.objects.all())
    image = OwnedField(
        queryset=ContentImage.objects.all(), help_text="One of the photos on the crag's location (`/api/images/`)."
    )
    photo = ContentImageSerializer(
        source='image', read_only=True, allow_null=True, help_text='Null when its Immich connection is gone.',
    )
    lines = TopoLineSerializer(many=True, read_only=True)

    class Meta:
        model = Topo
        fields = ['id', 'crag', 'sector', 'image', 'photo', 'name', 'position', 'lines']
        extra_kwargs = {'position': {'required': False}}

    def validate_image(self, value):
        if self.instance is not None and value != self.instance.image:
            raise serializers.ValidationError('Another photo is another topo. Make a new one.')
        return value


class CragPlaceSerializer(serializers.ModelSerializer):
    latitude = serializers.FloatField(source='coordinates.y', allow_null=True, read_only=True, default=None)
    longitude = serializers.FloatField(source='coordinates.x', allow_null=True, read_only=True, default=None)

    class Meta:
        model = Location
        fields = ['id', 'name', 'latitude', 'longitude']
        read_only_fields = fields


CRAG_NOTES = ['approach', 'approach_minutes', 'descent', 'aspect', 'rock']


class CragListSerializer(serializers.ModelSerializer):
    location = CragPlaceSerializer(read_only=True)
    route_count = serializers.IntegerField(read_only=True)
    sent_count = serializers.IntegerField(read_only=True, help_text='Routes climbed clean at least once.')
    project_count = serializers.IntegerField(read_only=True)
    last_climbed = serializers.DateField(read_only=True, allow_null=True)
    photo = serializers.SerializerMethodField()

    class Meta:
        model = Crag
        fields = [
            'id', 'location', 'route_count', 'sent_count', 'project_count', 'last_climbed', 'photo', 'aspect', 'rock',
            'approach_minutes',
        ]

    @extend_schema_field(ContentImageSerializer(allow_null=True))
    def get_photo(self, obj):
        images = sorted(obj.location.images.all(), key=lambda image: (not image.is_primary, str(image.pk)))
        return ContentImageSerializer(images[0], context=self.context).data if images else None


class CragSerializer(serializers.ModelSerializer):
    location = CragPlaceSerializer(read_only=True)
    sectors = SectorSerializer(many=True, read_only=True)
    routes = ClimbingRouteSerializer(many=True, read_only=True)
    topos = TopoSerializer(many=True, read_only=True)

    class Meta:
        model = Crag
        fields = ['id', 'location', *CRAG_NOTES, 'sectors', 'routes', 'topos']


class CragCreateSerializer(serializers.ModelSerializer):
    location = OwnedField(
        queryset=Location.objects.all(), required=False, help_text='One of your places. Without it, a new one is made.'
    )
    name = serializers.CharField(max_length=200, required=False, help_text='For a new place.')
    latitude = serializers.FloatField(min_value=-90, max_value=90, required=False, allow_null=True)
    longitude = serializers.FloatField(min_value=-180, max_value=180, required=False, allow_null=True)

    class Meta:
        model = Crag
        fields = ['location', 'name', 'latitude', 'longitude', *CRAG_NOTES]

    def validate(self, attrs):
        if not attrs.get('location') and not attrs.get('name', '').strip():
            raise serializers.ValidationError({'name': 'Choose one of your places, or name a new one.'})
        if (attrs.get('latitude') is None) != (attrs.get('longitude') is None):
            raise serializers.ValidationError({'latitude': 'Latitude and longitude are needed together.'})
        return attrs


class CragListQuerySerializer(serializers.Serializer):
    location = serializers.UUIDField(required=False, help_text='Only the crag at this place.')
    q = serializers.CharField(required=False, allow_blank=True, help_text='Part of the name of a crag or one of its routes.')


class RouteQuerySerializer(serializers.Serializer):
    crag = serializers.UUIDField(required=False)
    discipline = serializers.ChoiceField(choices=ClimbingRoute.Discipline.choices, required=False)
    projects = serializers.BooleanField(required=False, default=False, help_text='Only projects.')
    q = serializers.CharField(required=False, allow_blank=True, help_text='Part of the name, or a grade.')


class AscentQuerySerializer(serializers.Serializer):
    route = serializers.UUIDField(required=False)
    crag = serializers.UUIDField(required=False)
    activity = serializers.UUIDField(required=False)
    year = serializers.IntegerField(required=False, min_value=1900, max_value=2200)
    style = serializers.ChoiceField(choices=Ascent.Style.choices, required=False)


class ClimbingStatsQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(required=False, min_value=1900, max_value=2200)
    discipline = serializers.MultipleChoiceField(choices=ClimbingRoute.Discipline.choices, required=False)


class ClimbingTotalsSerializer(serializers.Serializer):
    ascents = serializers.IntegerField(help_text='Attempts included.')
    days = serializers.IntegerField()
    routes_sent = serializers.IntegerField(help_text='Different routes climbed onsight, flash or redpoint.')
    meters = serializers.IntegerField(help_text='The length of what was climbed, attempts left out.')


class ClimbingYearSerializer(ClimbingTotalsSerializer):
    year = serializers.IntegerField()


class PyramidStepSerializer(serializers.Serializer):
    grade = serializers.CharField()
    onsight = serializers.IntegerField()
    flash = serializers.IntegerField()
    redpoint = serializers.IntegerField()
    top_rope = serializers.IntegerField()
    hung = serializers.IntegerField()


class HardestSendSerializer(serializers.Serializer):
    route = serializers.UUIDField()
    name = serializers.CharField()
    grade = serializers.CharField()
    grade_system = serializers.CharField()
    crag = serializers.UUIDField()
    crag_name = serializers.CharField()
    date = serializers.DateField()
    style = serializers.ChoiceField(choices=Ascent.Style.choices)


class PyramidSerializer(serializers.Serializer):
    system = serializers.ChoiceField(choices=GRADE_SYSTEM_CHOICES)
    grades = PyramidStepSerializer(many=True, help_text='Hardest first. Every route counts once, at its best style.')
    hardest = HardestSendSerializer(allow_null=True)


class ClimbingStatsSerializer(ClimbingTotalsSerializer):
    projects = serializers.IntegerField()
    pyramids = PyramidSerializer(many=True)
    years = ClimbingYearSerializer(many=True)
