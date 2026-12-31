"""How peaks, summits and traverses look over the API."""

from rest_framework import serializers

from adventures.models import Activity
from adventures.serializers.activity import ActivitySeriesSerializer, LoggedActivitySerializer
from adventures.serializers.geo_fields import CoordinateSerializerMixin
from mountains.models import Peak, Summit, Traverse
from mountains.services.traverses import ordered_activities, traverse_totals

from .common import OwnedField, not_in_the_future

__all__ = [
    'LogPeaksSerializer', 'PeakListSerializer', 'PeakOnTrackSerializer', 'PeakSerializer', 'PeaksOnTrackQuerySerializer',
    'SummitQuerySerializer', 'SummitSerializer', 'TraverseSerializer', 'TraverseSeriesSerializer',
]


class SummitSerializer(serializers.ModelSerializer):
    peak = OwnedField(queryset=Peak.objects.all())
    activity = OwnedField(queryset=Activity.objects.all(), required=False, allow_null=True)
    peak_name = serializers.CharField(source='peak.name', read_only=True)
    elevation = serializers.IntegerField(source='peak.elevation', read_only=True, allow_null=True)
    activity_name = serializers.CharField(source='activity.name', read_only=True, allow_null=True, default=None)

    class Meta:
        model = Summit
        fields = ['id', 'peak', 'peak_name', 'elevation', 'date', 'time', 'source', 'notes', 'activity', 'activity_name']
        read_only_fields = ['source']
        # The model's rule on (peak, activity) must not make ``activity`` required.
        validators = []

    def validate_date(self, value):
        return not_in_the_future(value)

    def validate(self, attrs):
        peak = attrs.get('peak') or self.instance.peak
        activity = attrs.get('activity', self.instance.activity if self.instance else None)
        same = Summit.objects.filter(peak=peak, activity=activity) if activity else Summit.objects.none()
        if same.exclude(pk=self.instance.pk if self.instance else None).exists():
            raise serializers.ValidationError({'activity': 'This summit is already logged for that recording.'})
        return attrs


class PeakSerializer(CoordinateSerializerMixin, serializers.ModelSerializer):
    summits = SummitSerializer(many=True, read_only=True)

    class Meta:
        model = Peak
        fields = ['id', 'name', 'elevation', 'latitude', 'longitude', 'osm_id', 'notes', 'summits']
        read_only_fields = ['osm_id']


class PeakListSerializer(CoordinateSerializerMixin, serializers.ModelSerializer):
    summit_count = serializers.IntegerField(read_only=True)
    first_summit = serializers.DateField(read_only=True, allow_null=True)
    last_summit = serializers.DateField(read_only=True, allow_null=True)

    class Meta:
        model = Peak
        fields = [
            'id', 'name', 'elevation', 'latitude', 'longitude', 'osm_id', 'notes', 'summit_count', 'first_summit',
            'last_summit',
        ]


class PeaksOnTrackQuerySerializer(serializers.Serializer):
    activity = OwnedField(queryset=Activity.objects.all())


class LogPeaksSerializer(PeaksOnTrackQuerySerializer):
    osm_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=200)


class PeakOnTrackSerializer(serializers.Serializer):
    osm_id = serializers.IntegerField()
    name = serializers.CharField()
    elevation = serializers.IntegerField(allow_null=True, help_text='Meters.')
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
    off_track = serializers.FloatField(help_text='Meters between the peak and the track.')
    distance = serializers.FloatField(help_text='Meters from the start of the track.')
    time = serializers.DateTimeField(allow_null=True)
    peak = serializers.UUIDField(source='peak.pk', allow_null=True, default=None, help_text='Yours, if you keep it.')
    logged = serializers.BooleanField(help_text='This recording already counts as a summit of it.')


class SummitQuerySerializer(serializers.Serializer):
    activity = serializers.UUIDField(required=False)
    peak = serializers.UUIDField(required=False)
    year = serializers.IntegerField(required=False, min_value=1800, max_value=2200)


class TraverseTotalsSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    distance = serializers.FloatField(help_text='Meters.')
    elevation_gain = serializers.FloatField(help_text='Meters.')
    elevation_loss = serializers.FloatField(help_text='Meters.')
    moving_seconds = serializers.FloatField()
    highest = serializers.FloatField(allow_null=True, help_text='Meters.')
    start_date = serializers.DateTimeField(allow_null=True)
    end_date = serializers.DateTimeField(allow_null=True, help_text='When the last recording started.')


class TraverseSerializer(serializers.ModelSerializer):
    activity_ids = OwnedField(
        queryset=Activity.objects.all(), many=True, source='activities', write_only=True, required=False,
        help_text='The recordings it is made of. Their dates decide the order.',
    )
    activities = serializers.SerializerMethodField(help_text='In the order they were made.')
    totals = serializers.SerializerMethodField()

    class Meta:
        model = Traverse
        fields = ['id', 'name', 'notes', 'activity_ids', 'activities', 'totals']

    def get_activities(self, obj) -> LoggedActivitySerializer(many=True):
        return LoggedActivitySerializer(ordered_activities(obj), many=True).data

    def get_totals(self, obj) -> TraverseTotalsSerializer:
        return TraverseTotalsSerializer(traverse_totals(ordered_activities(obj))).data


class TraversePartSerializer(serializers.Serializer):
    activity = serializers.UUIDField()
    name = serializers.CharField()
    start = serializers.IntegerField(help_text='Its first position in the columns.')


class TraverseSeriesSerializer(ActivitySeriesSerializer):
    """The tracks of a traverse one after another. Distance and time run on; the nights between do not count."""

    parts = TraversePartSerializer(many=True)
