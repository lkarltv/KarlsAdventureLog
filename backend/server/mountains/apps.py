from django.apps import AppConfig


class MountainsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'mountains'

    def ready(self):
        from adventures.services.backup.extensions import register_backup_section

        from . import signals  # noqa: F401  (registers the signal handlers)
        from .services import backup

        register_backup_section('climbing', backup.CLIMBING)
        register_backup_section('peaks', backup.PEAKS)
        register_backup_section('epics', backup.EPICS)
        register_backup_section('traverses', backup.TRAVERSES)
