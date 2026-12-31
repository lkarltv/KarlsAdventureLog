"""Fields every record here uses."""

from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers


class OwnedField(serializers.PrimaryKeyRelatedField):
    """The id of one of the user's own records; anyone else's does not exist."""

    def __init__(self, owner='user', **kwargs):
        self.owner = owner
        super().__init__(**kwargs)

    def get_queryset(self):
        request = self.context.get('request')
        rows = super().get_queryset()
        return rows.filter(**{self.owner: request.user}) if request else rows.none()


def not_in_the_future(day):
    # A day ahead of UTC is already today somewhere.
    if day > timezone.now().date() + timedelta(days=1):
        raise serializers.ValidationError('This day is still to come.')
    return day
