from django.db import models
from django.contrib.auth import get_user_model
import uuid

User = get_user_model()

class ImmichIntegration(models.Model):
    server_url = models.CharField(max_length=255)
    api_key = models.CharField(max_length=255)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE)
    copy_locally = models.BooleanField(default=True, help_text="Copy image to local storage, instead of just linking to the remote URL.")
    id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, primary_key=True)

    def __str__(self):
        return self.user.username + ' - ' + self.server_url
    

class ImmichPhotoReview(models.Model):
    """A photo without a position that the user has dealt with, so the tray stops showing it."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    immich_id = models.CharField(max_length=200)
    # Until then; None is for good.
    snoozed_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'immich_id'], name='one_review_per_immich_photo')]


class StravaToken(models.Model):
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='strava_tokens')
    access_token = models.CharField(max_length=255)
    refresh_token = models.CharField(max_length=255)
    expires_at = models.BigIntegerField()  # Unix timestamp
    athlete_id = models.BigIntegerField(null=True, blank=True)
    scope = models.CharField(max_length=255, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

class WandererIntegration(models.Model):
    server_url = models.CharField(max_length=255)
    api_key = models.CharField(max_length=512)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='wanderer_integrations')
    id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, primary_key=True)

    def __str__(self):
        return self.user.username + ' - ' + self.server_url
    
    class Meta:
        verbose_name = "Wanderer Integration"
        verbose_name_plural = "Wanderer Integrations"


class EndurainIntegration(models.Model):
    server_url = models.CharField(max_length=255)
    api_key = models.CharField(max_length=512)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='endurain_integrations')
    id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, primary_key=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.username} - {self.server_url}'

    class Meta:
        verbose_name = 'Endurain Integration'
        verbose_name_plural = 'Endurain Integrations'


class GarminIntegration(models.Model):
    """A user's own Garmin Connect, read with the personal API key they made there."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='garmin_integration')
    id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, primary_key=True)
    api_key = models.CharField(max_length=2048)
    auto_sync = models.BooleanField(default=True, help_text='Look for new activities every hour.')
    sync_from = models.DateField(help_text='Activities from this day on are brought in.')
    # Keys of ``SPORT_CATEGORIES``.
    sports = models.JSONField(default=list, help_text='The kinds of sport to bring in.')
    # While a sync is running: when it last showed a sign of life, and how many are still to come.
    syncing_at = models.DateTimeField(null=True, blank=True)
    waiting = models.PositiveIntegerField(default=0)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    last_imported = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    last_error_code = models.CharField(max_length=64, blank=True)

    def __str__(self):
        return self.user.username


class GarminActivity(models.Model):
    """
    An activity of Garmin Connect that was dealt with, so no sync looks at it again. It outlives the
    activity made from it: one deleted here does not come back.
    """

    class Outcome(models.TextChoices):
        IMPORTED = 'imported'
        ALREADY_HERE = 'already_here'
        NO_GPS = 'no_gps'
        FAILED = 'failed'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    garmin_id = models.BigIntegerField()
    name = models.CharField(max_length=200, blank=True)
    start_date = models.DateTimeField(null=True, blank=True)
    outcome = models.CharField(max_length=16, choices=Outcome.choices)
    activity = models.ForeignKey('adventures.Activity', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'garmin_id'], name='one_row_per_garmin_activity')]
