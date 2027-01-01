"""
What an API key may do.

A key acts as its owner, for as long as nobody revokes it, often in the hands of a program or an AI
assistant. So a key can be given less than its owner has:

- ``read`` only looks;
- ``edit`` also adds and changes records, but deletes nothing;
- ``full`` does everything, as every key could before keys had a scope.

``read`` and ``edit`` keys also stay away from what would let them out of their scope or reach other
people: account settings and API keys, invites and guest links, connections to other services, and
restoring a backup. An ``edit`` key can still make a record public, as that is a field like any other.
"""

import re

from django.db import models
from rest_framework.exceptions import PermissionDenied


class KeyScope(models.TextChoices):
    READ = 'read', 'Read only'
    EDIT = 'edit', 'Read, add and change'
    FULL = 'full', 'Everything, deleting included'


_SAFE_METHODS = frozenset({'GET', 'HEAD', 'OPTIONS'})
_ID = r'[^/]+'
# The router also answers ``sharing.json``, so a segment may end in a dot.
_END = r'(?=[/.]|$)'

# Answers that hold a secret (a guest link lets its holder edit), or a GET that changes something.
_NEVER_READ = re.compile(
    rf'^/api/(account/api-keys(?!/current/$)|collections/{_ID}/sharing|backup|integrations/strava/(authorize|callback)){_END}'
)
_NEVER_WRITTEN = re.compile(
    rf'^/api/(account|auth|backup|billing){_END}'
    rf'|^/api/integrations/(?!(immich/(track-photos|untagged)|garmin/sync){_END})'
    rf'|^/api/collections/{_ID}/(guest-links|invites|invitation|members|share-link|add-travelers|leave|merge-duplicates'
    rf'|make-locations-private|locations/unlink){_END}'
    rf'|^/api/visits/{_ID}/(leave|undo){_END}|^/api/notifications/{_ID}/leave-visits{_END}'
)


class KeyScopeDenied(PermissionDenied):
    default_code = 'api_key_scope'


def ensure_key_allows(scope, method, path):
    """Raise ``KeyScopeDenied`` when a key of ``scope`` may not make this request."""
    if scope == KeyScope.FULL:
        return
    if method in _SAFE_METHODS:
        if _NEVER_READ.match(path):
            raise KeyScopeDenied('This API key cannot read this. It takes a key with full access.')
        return
    if scope != KeyScope.EDIT:
        raise KeyScopeDenied('This API key is read only.')
    if method == 'DELETE':
        raise KeyScopeDenied('This API key cannot delete anything.')
    if _NEVER_WRITTEN.match(path):
        raise KeyScopeDenied('This API key cannot change this. It takes a key with full access.')
