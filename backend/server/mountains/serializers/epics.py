"""How epics look over the API."""

from django.db import transaction
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from adventures.models import Activity, ContentImage
from adventures.serializers.activity import ActivitySeriesSerializer, LoggedActivitySerializer
from adventures.serializers.media import ContentImageSerializer
from mountains.models import Epic
from mountains.services import epics

from .common import OwnedField

__all__ = ['EpicPhotoSerializer', 'EpicQuerySerializer', 'EpicSerializer', 'EpicSeriesSerializer']


class EpicTotalsSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    distance = serializers.FloatField(help_text='Meters.')
    elevation_gain = serializers.FloatField(help_text='Meters.')
    elevation_loss = serializers.FloatField(help_text='Meters.')
    moving_seconds = serializers.FloatField()
    calories = serializers.FloatField()
    highest = serializers.FloatField(allow_null=True, help_text='Meters.')
    start_date = serializers.DateTimeField(allow_null=True)
    end_date = serializers.DateTimeField(allow_null=True, help_text='When the last activity started.')


class EpicDaySerializer(serializers.Serializer):
    number = serializers.IntegerField(
        allow_null=True, help_text='By the calendar, so rest days leave a gap; counted one by one when they are months apart. Null for activities without a date.',
    )
    date = serializers.DateField(allow_null=True)
    activities = serializers.ListField(child=serializers.UUIDField())
    totals = EpicTotalsSerializer()


class EpicSerializer(serializers.ModelSerializer):
    activity_ids = OwnedField(
        queryset=Activity.objects.all(), many=True, source='chosen', write_only=True, required=False,
        help_text='The activities it is made of, all of them. Their dates decide the order. One that is part of '
        'another epic is refused (`epic.activity_taken`).',
    )
    cover_image = serializers.PrimaryKeyRelatedField(
        queryset=ContentImage.objects.all(), write_only=True, required=False, allow_null=True,
        help_text='One of its photos (`photos/`), or null to let it choose.',
    )
    activities = serializers.SerializerMethodField(help_text='In the order they were made.')
    days = serializers.SerializerMethodField()
    totals = serializers.SerializerMethodField()
    cover = serializers.SerializerMethodField(help_text='The photo it is shown with.')

    class Meta:
        model = Epic
        fields = ['id', 'name', 'notes', 'activity_ids', 'cover_image', 'cover', 'activities', 'days', 'totals']

    def validate_cover_image(self, value):
        if value and (self.instance is None or value.pk not in {photo.pk for photo in epics.photos(self.instance)}):
            raise serializers.ValidationError('This is not one of its photos.')
        return value

    def _save(self, write, data):
        chosen = data.pop('chosen', None)
        with transaction.atomic():
            epic = write(data)
            if chosen is not None:
                epics.set_activities(epic, chosen)
        # What was loaded before shows the activities from before.
        return Epic.objects.prefetch_related(*self.prefetches).get(pk=epic.pk)

    prefetches = (
        'parts__activity__visit__location', 'parts__activity__visit__images__user', 'parts__activity__day__collection',
        'parts__activity__collection', 'parts__activity__epic_part__epic',
    )

    def create(self, validated_data):
        return self._save(super().create, validated_data)

    def update(self, instance, validated_data):
        return self._save(lambda data: super(EpicSerializer, self).update(instance, data), validated_data)

    def get_activities(self, obj) -> LoggedActivitySerializer(many=True):
        return LoggedActivitySerializer(epics.ordered_activities(obj), many=True).data

    def get_days(self, obj) -> EpicDaySerializer(many=True):
        return EpicDaySerializer(epics.days(epics.ordered_activities(obj)), many=True).data

    def get_totals(self, obj) -> EpicTotalsSerializer:
        return EpicTotalsSerializer(epics.totals(epics.ordered_activities(obj))).data

    @extend_schema_field(ContentImageSerializer(allow_null=True))
    def get_cover(self, obj):
        cover = epics.cover(obj)
        return ContentImageSerializer(cover, context=self.context).data if cover else None


class EpicQuerySerializer(serializers.Serializer):
    activity = serializers.UUIDField(required=False, help_text='Only the epic this activity is part of.')


class EpicPhotoSerializer(ContentImageSerializer):
    activities = serializers.ListField(
        child=serializers.UUIDField(), source='epic_activities', read_only=True,
        help_text='The activities of the epic it belongs to: those of its visit.',
    )

    class Meta(ContentImageSerializer.Meta):
        fields = [*ContentImageSerializer.Meta.fields, 'activities']
        read_only_fields = [*ContentImageSerializer.Meta.read_only_fields, 'activities']


class EpicTrackSerializer(serializers.Serializer):
    activity = serializers.UUIDField()
    name = serializers.CharField()
    start = serializers.IntegerField(help_text='Its first position in the columns.')


class EpicSeriesSerializer(ActivitySeriesSerializer):
    """The tracks of an epic one after another. Distance and time run on; the nights between do not count."""

    parts = EpicTrackSerializer(many=True)
