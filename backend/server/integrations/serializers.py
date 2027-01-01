from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from adventures.utils.sports_types import SPORT_CATEGORIES

from core.timezones import validate_timezone
from integrations.services.garmin_sync import is_running

from .models import EndurainIntegration, GarminActivity, GarminIntegration, ImmichIntegration, WandererIntegration


class WandererIntegrationSerializer(serializers.ModelSerializer):
    api_key = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = WandererIntegration
        fields = ['id', 'server_url', 'api_key']
        read_only_fields = ['id']

    def to_representation(self, instance):
        return {
            'id': str(instance.id),
            'server_url': instance.server_url,
        }


class EndurainIntegrationSerializer(serializers.ModelSerializer):
    # Sent as a header, so nothing a header can't carry.
    api_key = serializers.RegexField(
        r'^[!-~]+$', max_length=512, write_only=True,
        error_messages={'invalid': "This API key contains spaces or characters it can't have. Copy it again."},
        help_text='An Endurain API key with the `activities:read` scope.',
    )

    class Meta:
        model = EndurainIntegration
        fields = ['id', 'server_url', 'api_key']
        read_only_fields = ['id']
        extra_kwargs = {'server_url': {'help_text': 'Your Endurain address.'}}


# What a diary of outings has little use for.
_NOT_BY_DEFAULT = {'fitness_gym', 'racket_sports', 'team_sports'}


def _a_month_ago():
    return timezone.now().date() - timedelta(days=30)


class GarminIntegrationSerializer(serializers.ModelSerializer):
    api_key = serializers.RegexField(
        r'^[!-~]+$', max_length=2048, write_only=True,
        error_messages={'invalid': "This API key contains spaces or characters it can't have. Copy it again."},
        help_text='From Garmin Connect on the web: Settings > Personal API Key.',
    )
    sync_from = serializers.DateField(
        default=_a_month_ago, help_text='Activities from this day on are brought in. A month ago by default.',
    )
    sports = serializers.MultipleChoiceField(
        choices=list(SPORT_CATEGORIES), default=lambda: [key for key in SPORT_CATEGORIES if key not in _NOT_BY_DEFAULT],
        help_text='The kinds of sport to bring in.',
    )
    syncing = serializers.SerializerMethodField()

    class Meta:
        model = GarminIntegration
        fields = [
            'id', 'api_key', 'auto_sync', 'sync_from', 'sports', 'syncing', 'waiting', 'last_synced_at', 'last_imported',
            'last_error', 'last_error_code',
        ]
        read_only_fields = ['id', 'waiting', 'last_synced_at', 'last_imported', 'last_error', 'last_error_code']

    def get_syncing(self, obj) -> bool:
        return is_running(obj)

    def validate_sports(self, value):
        return [key for key in SPORT_CATEGORIES if key in value]

    def to_representation(self, instance):
        # A list in the order of the categories, not a set.
        return {**super().to_representation(instance), 'sports': instance.sports}


class GarminLeftOutSerializer(serializers.ModelSerializer):
    class Meta:
        model = GarminActivity
        fields = ['garmin_id', 'name', 'start_date', 'outcome', 'message']
        read_only_fields = fields


class ImmichIntegrationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImmichIntegration
        fields = ['id', 'server_url', 'api_key', 'copy_locally']
        read_only_fields = ['id']
        # The key is accepted on create/update but never sent back to the client.
        extra_kwargs = {
            'api_key': {'write_only': True},
            'server_url': {'help_text': 'Your Immich address, e.g. `https://photos.example.com`. `/api` is found.'},
        }


class ImmichSearchQuerySerializer(serializers.Serializer):
    query = serializers.CharField(required=False, help_text='Smart (CLIP) search text.')
    date = serializers.DateField(required=False, help_text='Photos taken on this day.')
    tz = serializers.CharField(
        required=False, validators=[validate_timezone],
        help_text=(
            "The IANA zone `date` is a day in, e.g. the trip's. An unknown zone is refused. "
            'Without it the day runs midnight to midnight UTC.'
        ),
    )

    def validate(self, attrs):
        if not attrs.get('query') and not attrs.get('date'):
            raise serializers.ValidationError('Send query or date.')
        return attrs


class ImmichAssetQuerySerializer(serializers.Serializer):
    size = serializers.ChoiceField(
        choices=['preview', 'thumbnail'], default='preview',
        help_text='`thumbnail` is small, for grids; `preview` is large enough to view.',
    )


class ImmichAssetSerializer(serializers.Serializer):
    """An Immich asset as Immich returns it, plus the address to show it through AdventureLog."""

    id = serializers.CharField()
    image_url = serializers.URLField(help_text=(
        'A small thumbnail served through this server, usable in `<img>`. Drop `size` for a larger preview.'
    ))
    originalFileName = serializers.CharField(required=False)
    fileCreatedAt = serializers.DateTimeField(required=False)
    exifInfo = serializers.DictField(required=False)


class ClockOffsetMixin(serializers.Serializer):
    clock_offset_minutes = serializers.IntegerField(
        default=0, min_value=-1440, max_value=1440,
        help_text="How far the camera's clock was ahead of the real time; negative when it was behind.",
    )


class TrackPhotoQuerySerializer(ClockOffsetMixin):
    activity = serializers.UUIDField(help_text='One of your activities, with a track that has times.')
    max_off_track = serializers.IntegerField(
        min_value=0, max_value=21_000_000, default=300,
        help_text="How many meters a photo's own position may be from the track. Raise it for photos with a bad "
        'position; the largest value takes every photo from during the activity. Those over 300 meters off are '
        'put where the track was at that moment.',
    )


class TrackPhotoAddSerializer(TrackPhotoQuerySerializer):
    asset_ids = serializers.ListField(
        child=serializers.CharField(max_length=200), min_length=1, max_length=500, help_text='Immich asset ids to add.'
    )


class TrackPhotoSerializer(serializers.Serializer):
    id = serializers.CharField(help_text='The Immich asset id.')
    file_name = serializers.CharField()
    is_video = serializers.BooleanField()
    taken = serializers.DateTimeField()
    latitude = serializers.FloatField(source='lat')
    longitude = serializers.FloatField(source='lon')
    distance = serializers.FloatField(help_text='Meters along the track.')
    off_track = serializers.FloatField(help_text="Meters between the photo's own position and the track; 0 without a position.")
    position_from = serializers.ChoiceField(
        choices=['photo', 'track'], help_text="`photo`: its own GPS. `track`: worked out from when it was taken."
    )
    added = serializers.BooleanField(help_text='Already on the visit.')
    image_url = serializers.URLField(help_text='A thumbnail through this server.')


class TrackPhotosAddedSerializer(serializers.Serializer):
    added = serializers.IntegerField()


class UntaggedPhotoQuerySerializer(serializers.Serializer):
    cursor = serializers.CharField(required=False, help_text='From the previous answer.')


class PhotoSuggestionSerializer(serializers.Serializer):
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
    activity = serializers.UUIDField()
    activity_name = serializers.CharField()
    location = serializers.UUIDField(allow_null=True)


class UntaggedPhotoSerializer(serializers.Serializer):
    id = serializers.CharField(help_text='The Immich asset id.')
    file_name = serializers.CharField()
    taken = serializers.DateTimeField(allow_null=True)
    is_video = serializers.BooleanField()
    suggestion = PhotoSuggestionSerializer(allow_null=True, help_text='Where your recording was at that moment.')
    image_url = serializers.URLField(help_text='A thumbnail through this server.')


class UntaggedPhotosSerializer(serializers.Serializer):
    results = UntaggedPhotoSerializer(many=True)
    cursor = serializers.CharField(allow_null=True, help_text='Send it back for more; null when there are none.')


class PlacePhotoSerializer(serializers.Serializer):
    id = serializers.CharField(max_length=200)
    is_video = serializers.BooleanField(default=False)


class PlacePhotosSerializer(serializers.Serializer):
    photos = PlacePhotoSerializer(many=True, allow_empty=False, max_length=200)
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)
    location = serializers.UUIDField(
        required=False, allow_null=True, help_text='One of your places. By default the one there, or a new one.'
    )
    location_name = serializers.CharField(required=False, allow_blank=True, max_length=200, help_text='For a new place.')
    write_back = serializers.BooleanField(
        default=False, help_text='Also save the position in Immich. The key needs `asset.update`.'
    )


class PhotosPlacedSerializer(serializers.Serializer):
    location = serializers.UUIDField()
    location_name = serializers.CharField()


class PutAwayPhotosSerializer(serializers.Serializer):
    asset_ids = serializers.ListField(child=serializers.CharField(max_length=200), min_length=1, max_length=500)
    days = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=365, help_text='Show them again after this long. Leave out: never.'
    )


class IntegrationStatusSerializer(serializers.Serializer):
    immich = serializers.DictField(
        help_text='`{exists, copy_locally, web_url}`: `web_url` is the Immich web app, or null.'
    )
    google_maps = serializers.BooleanField(help_text='Whether the server has a Google Maps key.')
    strava = serializers.DictField(help_text='`{global, user}`: the server can use Strava; you connected it.')
    wanderer = serializers.DictField(help_text='`{exists}`')
    endurain = serializers.DictField(help_text='`{exists}`')
    garmin = serializers.DictField(help_text='`{exists}`')


class IntegrationTestResultSerializer(serializers.Serializer):
    ok = serializers.BooleanField(help_text='Whether the saved connection works right now.')
    code = serializers.CharField(allow_null=True, help_text='Why not, as a machine-readable code; null when `ok`.')
    message = serializers.CharField(allow_null=True, help_text='Why not, in words; null when `ok`.')
