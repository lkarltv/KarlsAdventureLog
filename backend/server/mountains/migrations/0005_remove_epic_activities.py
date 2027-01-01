from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [('mountains', '0004_epic_parts')]

    operations = [migrations.RemoveField(model_name='epic', name='activities')]
