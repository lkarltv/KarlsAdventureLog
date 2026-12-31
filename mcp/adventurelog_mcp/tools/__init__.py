"""
The tools, in groups. ``MCP_TOOLSETS=trips,climbing`` offers only those groups, for an assistant that takes
few tools or a model that gets lost among many. ``generic`` is always there and reaches everything.
"""

import importlib
import os

GROUPS = ('places', 'trips', 'activities', 'climbing')


def load():
    wanted = [name.strip() for name in os.environ.get('MCP_TOOLSETS', '').split(',') if name.strip()] or GROUPS
    unknown = set(wanted) - set(GROUPS)
    if unknown:
        raise SystemExit(f'MCP_TOOLSETS: there is no {", ".join(sorted(unknown))}. There are: {", ".join(GROUPS)}.')
    for name in ('generic', *(group for group in GROUPS if group in wanted)):
        importlib.import_module(f'{__name__}.{name}')
