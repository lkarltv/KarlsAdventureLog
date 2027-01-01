"""Carry the recordings of the traverses over. One that was in several goes with the oldest."""

from django.db import migrations


def carry_over(apps, schema_editor):
    Epic, EpicPart = apps.get_model('mountains', 'Epic'), apps.get_model('mountains', 'EpicPart')
    for epic in Epic.objects.order_by('created_at', 'pk'):
        for activity in epic.activities.all():
            EpicPart.objects.get_or_create(activity=activity, defaults={'epic': epic})


def carry_back(apps, schema_editor):
    for part in apps.get_model('mountains', 'EpicPart').objects.select_related('epic'):
        part.epic.activities.add(part.activity_id)


class Migration(migrations.Migration):

    dependencies = [('mountains', '0003_epics')]

    operations = [migrations.RunPython(carry_over, carry_back)]
