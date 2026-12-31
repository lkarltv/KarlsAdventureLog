"""
Records other apps add to a whole-account backup.

``adventures`` does not know the apps above it, so an app registers a section when it starts
(``AppConfig.ready``). Its rows hang off places and activities: ``export`` finds their numbers in the
exporter's ``export_ids``, ``image_refs`` and ``activity_refs``, and ``restore`` finds the new records in
the restorer's ``locations``, ``images`` and ``activities``. A section without rows is left out of the
file, and one missing from it (an older backup) is not restored.
"""

from dataclasses import dataclass
from typing import Callable

_sections = {}


@dataclass(frozen=True)
class BackupSection:
    # Given the exporter, the section's JSON; empty when the user has nothing in it.
    export: Callable
    # Given the restorer and that JSON, creates the records.
    restore: Callable
    # Given the user, deletes what a restore is about to replace and no place takes with it.
    clear: Callable | None = None


def register_backup_section(name, section):
    _sections[name] = section


def exported_extensions(exporter):
    found = {name: section.export(exporter) for name, section in _sections.items()}
    return {name: data for name, data in found.items() if data}


def restore_extensions(restorer):
    if restorer.data.get('archive_kind'):  # a collection to pass around, not an account
        return
    for name, section in _sections.items():
        if restorer.data.get(name):
            section.restore(restorer, restorer.data[name])


def clear_extensions(user):
    for section in _sections.values():
        if section.clear is not None:
            section.clear(user)
