"""Traverses become epics: an activity is part of one at most, and an epic has a cover."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('adventures', '0113_location_cover_image'),
        ('mountains', '0002_peaks_and_traverses'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RenameModel('Traverse', 'Epic'),
        migrations.AlterField(
            model_name='epic',
            name='user',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE, related_name='epics', to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name='epic',
            name='cover_image',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+',
                to='adventures.contentimage',
            ),
        ),
        migrations.CreateModel(
            name='EpicPart',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('activity', models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE, related_name='epic_part', to='adventures.activity',
                )),
                ('epic', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name='parts', to='mountains.epic',
                )),
            ],
        ),
    ]
