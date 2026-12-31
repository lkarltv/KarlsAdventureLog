"""
An AdventureLog that checks every request against the API's own schema and answers in its shape.

So a tool that calls a route that was renamed, or sends a field that no longer exists, fails here.
"""

import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qsl

import httpx
import pytest
import yaml
from mcp import Client

os.environ.setdefault('ADVENTURELOG_URL', 'http://adventurelog.test')

from adventurelog_mcp import client  # noqa: E402
from adventurelog_mcp.app import build_server  # noqa: E402
from adventurelog_mcp.tools import load  # noqa: E402

load()
API = yaml.load(
    (Path(__file__).parents[2] / 'backend/server/openapi/schema.yaml').read_text(), getattr(yaml, 'CSafeLoader', yaml.SafeLoader),
)
ID = '11111111-1111-4111-8111-111111111111'


def resolve(schema):
    while '$ref' in schema:
        schema = API['components']['schemas'][schema['$ref'].rsplit('/', 1)[-1]]
    return schema


def example(schema, name='', depth=0):
    """Some value of the shape a schema describes."""
    schema = resolve(schema)
    for several in ('allOf', 'oneOf', 'anyOf'):
        if several in schema:
            return example(schema[several][0], name, depth)
    if 'enum' in schema:
        return schema['enum'][0]
    kind = schema.get('type')
    if kind == 'object' or 'properties' in schema:
        if depth > 6:
            return {}
        return {field: example(item, field, depth + 1) for field, item in schema.get('properties', {}).items()}
    if kind == 'array':
        return [example(schema['items'], name, depth + 1)] if depth <= 6 else []
    if kind in ('integer', 'number'):
        return 1
    if kind == 'boolean':
        return True
    return {'uuid': ID, 'date': '2026-08-09', 'date-time': '2026-08-09T07:30:00Z'}.get(schema.get('format'), name or 'text')


class FakeAdventureLog(httpx.AsyncBaseTransport):
    def __init__(self):
        self.requests = []
        self.problems = []
        self.reply = None

    async def handle_async_request(self, request):
        body = await request.aread()
        path, method = request.url.path, request.method.lower()
        self.requests.append((request.method, path, request))
        if self.reply is not None:
            return self.reply
        if path == '/api/schema/':
            return httpx.Response(200, json=API)
        operation = self._operation(method, path)
        if operation is None:
            self.problems.append(f'{request.method} {path} does not exist')
            return httpx.Response(404, json={'detail': 'Not found.', 'code': 'not_found'})
        self._check(operation, request, body)
        for status, answer in operation['responses'].items():
            content = answer.get('content', {}).get('application/json')
            if status.startswith('2') and content:
                return httpx.Response(int(status), json=example(content['schema']))
        return httpx.Response(204)

    def _operation(self, method, path):
        if method in API['paths'].get(path, {}):
            return API['paths'][path][method]
        for template, methods in API['paths'].items():
            if method in methods and re.fullmatch(re.sub(r'\\\{\w+\\\}', '[^/]+', re.escape(template)), path):
                return methods[method]
        return None

    def _check(self, operation, request, body):
        where = f'{request.method} {request.url.path}'
        known = {item['name'] for item in operation.get('parameters', []) if item['in'] == 'query'}
        sent = {name for name, _ in parse_qsl(request.url.query.decode())}
        self.problems += [f'{where}: no query parameter {name}' for name in sent - known]
        media = request.headers.get('content-type', '').split(';')[0]
        if media != 'application/json':
            fields = {item.decode() for item in re.findall(rb'; name="([^"]+)"', body)}
            values = {name: '' for name in fields}
        else:
            values = json.loads(body)
        content = operation.get('requestBody', {}).get('content', {})
        if not content:
            if values:
                self.problems.append(f'{where}: takes no body')
            return
        if media not in content:
            self.problems.append(f'{where}: takes {list(content)}, not {media}')
            return
        self._check_object(where, content[media]['schema'], values, partial=request.method == 'PATCH')

    def _check_object(self, where, schema, values, partial=False):
        schema = resolve(schema)
        if 'allOf' in schema or 'oneOf' in schema:
            schema = resolve((schema.get('allOf') or schema['oneOf'])[0])
        if isinstance(values, list):
            for value in values:
                self._check_object(where, schema.get('items', {}), value)
            return
        if not isinstance(values, dict) or 'properties' not in schema:
            if 'enum' in schema and values not in schema['enum']:
                self.problems.append(f'{where}: {values!r} is not one of {schema["enum"][:8]}')
            return
        self.problems += [f'{where}: no field {name}' for name in set(values) - set(schema['properties'])]
        if not partial:
            self.problems += [f'{where}: {name} is missing' for name in set(schema.get('required', [])) - set(values)]
        for name, value in values.items():
            if name in schema['properties'] and value != '':
                self._check_object(f'{where}: {name}', schema['properties'][name], value)


@pytest.fixture
def adventurelog(monkeypatch):
    fake = FakeAdventureLog()
    client.use_transport(fake)
    monkeypatch.setenv('ADVENTURELOG_API_KEY', 'al_test')
    return fake


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
async def assistant(adventurelog):
    async with Client(build_server()) as connected:
        yield connected
