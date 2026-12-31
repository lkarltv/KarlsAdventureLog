"""Over HTTP, as assistants connect: each with a key of its own, and none kept here."""

import json

import httpx
import pytest

from adventurelog_mcp.__main__ import http_app

pytestmark = pytest.mark.anyio
HEADERS = {'Accept': 'application/json, text/event-stream', 'Content-Type': 'application/json'}


@pytest.fixture
async def web(adventurelog):
    app = http_app()
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://mcp.test') as client:
            yield client


async def call(web, method, params=None, **headers):
    return await web.post(
        '/mcp', headers={**HEADERS, **headers}, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}},
    )


async def test_health(web):
    assert (await web.get('/health')).json() == {'status': 'ok'}


@pytest.mark.parametrize('version', ['2024-11-05', '2025-03-26', '2025-06-18', '2025-11-25'])
async def test_assistants_of_every_age_can_start(version, web):
    params = {'protocolVersion': version, 'capabilities': {}, 'clientInfo': {'name': 'old', 'version': '1'}}
    answer = (await call(web, 'initialize', params)).json()['result']
    assert answer['protocolVersion'] == version
    listed = (await call(web, 'tools/list', **{'MCP-Protocol-Version': version})).json()['result']['tools']
    assert any(tool['name'] == 'whoami' for tool in listed)


@pytest.mark.parametrize('headers', [
    {'Authorization': 'Bearer al_one'}, {'Authorization': 'Api-Key al_one'}, {'X-API-Key': 'al_one'},
])
async def test_the_key_is_passed_on(headers, web, adventurelog):
    answer = await call(web, 'tools/call', {'name': 'list_peaks', 'arguments': {}}, **{'MCP-Protocol-Version': '2025-06-18'}, **headers)
    assert not answer.json()['result'].get('isError')
    assert adventurelog.requests[-1][2].headers['x-api-key'] == 'al_one'


async def test_without_a_key_nothing_is_asked(web, adventurelog):
    # The key of the machine it runs on is for stdio, never for whoever finds this address.
    answer = await call(web, 'tools/call', {'name': 'list_peaks', 'arguments': {}}, **{'MCP-Protocol-Version': '2025-06-18'})
    result = answer.json()['result']
    assert result['isError'] and 'No AdventureLog API key' in json.dumps(result)
    assert not adventurelog.requests
