"""
Plainer JSON schemas for the tools.

Python's generated schemas use references, ``null`` alternatives and tuples. Not every model provider
accepts those, and all of them cost tokens on every request. This says the same without them; the
server still checks every call against the full types.
"""

from __future__ import annotations

from typing import Any


def plain(schema: dict) -> dict:
    return _plain(schema, schema.get('$defs', {}))


def _plain(node: Any, definitions: dict) -> Any:
    if isinstance(node, list):
        return [_plain(item, definitions) for item in node]
    if not isinstance(node, dict):
        return node
    if '$ref' in node:
        target = definitions[node['$ref'].rsplit('/', 1)[-1]]
        return _plain({**target, **{name: value for name, value in node.items() if name != '$ref'}}, definitions)
    options = [option for option in node.get('anyOf', []) if option != {'type': 'null'}]
    if len(options) == 1 and len(node['anyOf']) == 2:
        # Something that may be left out: say only what it is when it is there.
        return _plain({**options[0], **{name: value for name, value in node.items() if name != 'anyOf'}}, definitions)
    if 'prefixItems' in node:
        node = {**{name: value for name, value in node.items() if name != 'prefixItems'}, 'items': node['prefixItems'][0]}
    kept = {}
    for name, value in node.items():
        if name == '$defs' or (name == 'title' and isinstance(value, str)) or (name == 'default' and value is None):
            continue
        # Below ``properties`` the names are the tool's own: an argument may be called "title".
        kept[name] = (
            {field: _plain(item, definitions) for field, item in value.items()} if name == 'properties' else _plain(value, definitions)
        )
    return kept
