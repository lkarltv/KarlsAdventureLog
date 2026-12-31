from django.apps import AppConfig


class MountainsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'mountains'

    def ready(self):
        from adventures.services.backup.extensions import register_backup_section

        from .services import backup

        register_backup_section('climbing', backup.CLIMBING)
