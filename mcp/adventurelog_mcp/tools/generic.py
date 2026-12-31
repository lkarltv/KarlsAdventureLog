"""Who is asking, and a way to everything the API can do that has no tool of its own."""

from __future__ import annotations

import re
import time
from typing import Annotated, Any, Literal
from uuid import UUID

from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from ..app import overwrites, reads
from ..client import call
from .common import Content, file_bytes

Method = Literal['GET', 'POST', 'PUT', 'PATCH', 'DELETE']

_schema: dict | None = None
_read_at = 0.0


async def schema(ctx: Context) -> dict:
    """The API as this AdventureLog describes it, so it always fits the version that is running."""
    global _schema, _read_at
    if _schema is None or time.monotonic() - _read_at > 3600:
        _schema = await call(ctx, 'GET', '/api/schema/', query={'format': 'json'})
        _read_at = time.monotonic()
    return _schema


def _operations(api: dict):
    for path, methods in api['paths'].items():
        # Sign-in is for browsers, and a key is signed in already.
        if path.startswith('/api/auth/'):
            continue
        for method, operation in methods.items():
            if method.upper() in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE'):
                yield method.upper(), path, operation


@reads
async def whoami(ctx: Context) -> Any:
    """The user, what this API key may do (read, edit or full), and the AdventureLog version."""
    account = (await call(ctx, 'GET', '/api/account/'))['user']
    key = await call(ctx, 'GET', '/api/account/api-keys/current/')
    info = await call(ctx, 'GET', '/api/server-info/')
    may = {
        'read': 'Only read. Nothing can be changed.',
        'edit': 'Read, add and change. No deleting, inviting people or account settings.',
        'full': 'Everything the user can do, deleting included.',
    }
    return {
        'username': account.get('username'), 'units': account.get('measurement_system'),
        'key': {'name': key.get('name'), 'scope': key.get('scope'), 'may': may.get(key.get('scope'))},
        'version': info.get('version'),
    }


@reads
async def find_endpoints(
    ctx: Context, words: Annotated[str, Field(description='Such as "checklist", "calendar" or "collection comments".')],
) -> Any:
    """Find REST endpoints by words in their path, title and description. Then use describe_endpoint and call_api."""
    wanted = [word for word in re.split(r'\W+', words.lower()) if word]
    found = []
    for method, path, operation in _operations(await schema(ctx)):
        title = operation.get('summary') or operation.get('operationId', '')
        near = f'{path} {title} {" ".join(operation.get("tags", []))}'.lower()
        far = operation.get('description', '').lower()
        # "summits" should find "summit" too.
        score = sum(3 if word.rstrip('s') in near else 1 if word.rstrip('s') in far else 0 for word in wanted)
        if score:
            found.append((score, {'method': method, 'path': path, 'title': title}))
    found.sort(key=lambda item: -item[0])
    return [item for _, item in found[:30]] or {'note': 'Nothing found. Try one word, such as the kind of record.'}


@reads
async def describe_endpoint(ctx: Context, method: Method, path: Annotated[str, Field(description='As find_endpoints gives it.')]) -> Any:
    """The parameters, body and answer of one REST endpoint."""
    api = await schema(ctx)
    operation = (api['paths'].get(path) or {}).get(method.lower())
    if operation is None:
        raise ToolError(f'There is no {method} {path}. Look with find_endpoints.')
    body = next(iter(operation.get('requestBody', {}).get('content', {}).values()), {}).get('schema')
    answers = {
        status: _shape(api, next(iter(item.get('content', {}).values()), {}).get('schema'), depth=2) or item.get('description')
        for status, item in operation.get('responses', {}).items() if status.startswith('2')
    }
    return {
        'title': operation.get('summary'), 'description': operation.get('description'),
        'parameters': [
            {
                'name': item['name'], 'in': item['in'], 'required': item.get('required'),
                'description': item.get('description'), **_shape(api, item.get('schema'), depth=1),
            }
            for item in operation.get('parameters', [])
        ],
        'body': _shape(api, body, depth=3), 'answer': answers,
    }


def _shape(api, schema, depth):
    """A schema with its references filled in, ``depth`` levels down, without what a caller does not need."""
    if not schema:
        return {}
    if '$ref' in schema:
        return _shape(api, api['components']['schemas'].get(schema['$ref'].rsplit('/', 1)[-1], {}), depth)
    for several in ('allOf', 'oneOf', 'anyOf'):
        if several in schema:
            parts = [_shape(api, part, depth) for part in schema[several]]
            parts = [part for part in parts if part.get('enum') not in ([''], [None])]
            kept = parts[0] if len(parts) == 1 else {several: parts}
            return {**kept, **({'description': schema['description']} if schema.get('description') else {})}
    kept = {name: schema[name] for name in ('type', 'format', 'description', 'default', 'maximum', 'minimum') if name in schema}
    if 'enum' in schema:
        values = schema['enum']
        kept['enum'] = values if len(values) <= 60 else [*values[:5], f'... {len(values)} in all']
    if 'items' in schema:
        kept['items'] = _shape(api, schema['items'], depth) if depth > 0 else {'type': 'object'}
    if 'properties' in schema:
        if depth <= 0:
            return {'type': 'object', 'fields': list(schema['properties'])}
        kept['properties'] = {name: _shape(api, item, depth - 1) for name, item in schema['properties'].items()}
        if schema.get('required'):
            kept['required'] = schema['required']
    return kept


async def _known(ctx, method, path) -> str:
    """``path`` when it is one of the API's, so this tool can reach nothing else on the server."""
    path = path if path.endswith('/') else f'{path}/'
    if re.search(r'[?#%\\\s]|\.\.|//', path):
        raise ToolError('Give the path alone, such as /api/notes/. Query parameters go in `query`.')
    for known_method, template, _ in _operations(await schema(ctx)):
        if known_method == method and re.fullmatch(re.sub(r'\\\{\w+\\\}', '[^/]+', re.escape(template)), path):
            return path
    raise ToolError(f'There is no {method} {path}. Look with find_endpoints.')


@overwrites
async def call_api(
    ctx: Context, method: Method, path: Annotated[str, Field(description='Such as /api/notes/ or /api/notes/<id>/.')],
    query: dict[str, Any] | None = None, body: dict[str, Any] | None = None,
) -> Any:
    """Call any REST endpoint of AdventureLog. Prefer a tool made for the job; PUT replaces a whole record, PATCH changes fields."""
    return await call(ctx, method, await _known(ctx, method, path), query=query, body=body)


@overwrites
async def upload_file(
    ctx: Context, path: Annotated[str, Field(description='An endpoint that takes a file, such as /api/attachments/.')],
    file_name: str, content: Content,
    field: Annotated[str, Field(description='The name of the file field: file, image or gpx_file.')] = 'file',
    fields: Annotated[dict[str, str] | None, Field(description='The other form fields.')] = None,
) -> Any:
    """Send a file to a REST endpoint. For a watch recording use import_recording, for a photo add_photo."""
    return await call(ctx, 'POST', await _known(ctx, 'POST', path), form=fields or {}, files={field: (file_name, file_bytes(content))})


_KINDS = {
    'place': 'locations', 'visit': 'visits', 'collection': 'collections', 'lodging': 'lodgings', 'transport': 'transportations',
    'note': 'notes', 'checklist': 'checklists', 'photo': 'images', 'attachment': 'attachments', 'activity': 'activities',
    'crag': 'climbing/crags', 'sector': 'climbing/sectors', 'route': 'climbing/routes', 'topo': 'climbing/topos',
    'ascent': 'climbing/ascents', 'peak': 'peaks', 'summit': 'summits', 'traverse': 'traverses',
}
Kind = Literal[
    'place', 'visit', 'collection', 'lodging', 'transport', 'note', 'checklist', 'photo', 'attachment', 'activity', 'crag',
    'sector', 'route', 'topo', 'ascent', 'peak', 'summit', 'traverse',
]


@overwrites
async def delete_record(ctx: Context, kind: Kind, record: UUID) -> Any:
    """Delete one record for good, with what belongs to it (a place's visits, a crag's routes and ascents). Ask the user first."""
    return await call(ctx, 'DELETE', f'/api/{_KINDS[kind]}/{record}/')
