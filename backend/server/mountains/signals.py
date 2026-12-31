from django.db.models.signals import post_save
from django.dispatch import receiver

from adventures.models import Activity

from .models import Peak


@receiver(post_save, sender=Activity)
def look_for_peaks(sender, instance, created, raw=False, **kwargs):
    """A new recording may have gone over a peak the user keeps."""
    if raw or not created or not instance.gpx_file or not Peak.objects.filter(user=instance.user_id).exists():
        return
    from .tasks import match_activity

    match_activity.defer(activity_id=str(instance.pk))
