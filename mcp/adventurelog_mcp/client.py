"""
Talking to AdventureLog's REST API with the key of whoever is asking.

The server keeps no keys. Over HTTP every request carries its own; over stdio there is one person, whose
key is in ``ADVENTURELOG_API_KEY``. What a key may do is decided by AdventureLog, not here.
"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

BASE_URL = os.environ.get('ADVENTURELOG_URL', 'http://app:80').rstrip('/')
PUBLIC_URL = os.environ.get('ADVENTURELOG_PUBLIC_URL', '').rstrip('/') or BASE_URL
TIMEOUT = httpx.Timeout(90, connect=5)
# About 15,000 tokens. More than that in one answer crowds out what the assistant was doing.
MAX_ANSWER = 60_000

_http: httpx.AsyncClient | None = None


def http() -> httpx.AsyncClient:
    global _http
    if _http is None:
        _http = httpx.AsyncClient(base_url=BASE_URL, timeout=TIMEOUT, headers={'Origin': PUBLIC_URL})
    return _http


def use_transport(transport: httpx.AsyncBaseTransport) -> None:
    """For tests: answer requests without a network."""
    global _http
    _http = httpx.AsyncClient(base_url=BASE_URL, transport=transport)


def api_key(ctx: Context) -> str:
    headers = ctx.headers
    if headers is None:  # stdio
        key = os.environ.get('ADVENTURELOG_API_KEY', '')
        missing = 'Set ADVENTURELOG_API_KEY for this server.'
    else:
        scheme, _, token = headers.get('authorization', '').partition(' ')
        key = headers.get('x-api-key', '') or (token if scheme.lower() in ('bearer', 'api-key') else '')
        missing = 'Send it as "Authorization: Bearer al_..." from the MCP settings of your assistant.'
    key = key.strip()
    if not key:
        raise ToolError(f'No AdventureLog API key was sent. {missing} Keys are made in AdventureLog under Settings > Security.')
    return key


async def call(
    ctx: Context, method: str, path: str, *, query: dict | None = None, body: Any = None, form: dict | None = None,
    files: dict | None = None,
) -> Any:
    """One API request. Returns the decoded answer; anything but success becomes a ``ToolError`` that says why."""
    query = {name: value for name, value in (query or {}).items() if value not in (None, '')}
    query = {name: str(value).lower() if isinstance(value, bool) else value for name, value in query.items()}
    try:
        response = await http().request(
            method, path, params=query, json=body, data=form, files=files, headers={'X-API-Key': api_key(ctx)},
        )
    except httpx.TimeoutException:
        raise ToolError('AdventureLog took too long to answer. The change may still have been made: check before trying again.')
    except httpx.HTTPError as error:
        raise ToolError(f'Could not reach AdventureLog at {BASE_URL} ({type(error).__name__}).')
    if response.is_redirect:
        raise ToolError(f'AdventureLog sent this request elsewhere ({response.headers.get("location")}). Check ADVENTURELOG_URL.')
    if response.is_error:
        raise ToolError(_explain(response))
    if response.status_code == 204 or not response.content:
        return {'ok': True}
    if 'json' not in response.headers.get('content-type', ''):
        kind = response.headers.get('content-type', 'unknown')
        if kind.startswith('text/') and 'html' not in kind:
            return response.text
        return {'note': f'This answer is a file ({kind}, {len(response.content)} bytes), which cannot be shown here.'}
    return response.json()


def _explain(response: httpx.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {'detail': str(data)}
    detail = data.get('detail') or f'AdventureLog answered {response.status_code}.'
    extra = {name: value for name, value in data.items() if name not in ('detail', 'code') and value}
    text = f'{detail} [{response.status_code} {data.get("code", "")}]'.replace(' ]', ']')
    return f'{text} {json.dumps(extra, ensure_ascii=False, default=str)[:2000]}' if extra else text


# Left out of every answer: whole tracks as map shapes, thousands of numbers no assistant reads, and the
# secret in the address of an unlisted collection.
_LEFT_OUT = {'geojson', 'share_secret'}


def compact(value: Any) -> Any:
    """``value`` without empty fields and bulk, which only cost tokens. ``0`` and ``false`` stay."""
    if isinstance(value, dict):
        cleaned = {name: compact(item) for name, item in value.items() if name not in _LEFT_OUT}
        return {name: item for name, item in cleaned.items() if item not in (None, '', [], {})}
    if isinstance(value, list):
        return [compact(item) for item in value]
    return value


def answer(value: Any) -> str:
    """What a tool returns: compact JSON, and never more than fits, saying so when something was left out."""
    value = compact(value)
    text = _dump(value)
    if len(text) <= MAX_ANSWER:
        return text
    rows = value.get('results') if isinstance(value, dict) else value
    if isinstance(rows, list) and len(rows) > 1:
        kept, size = [], 500
        for row in rows:
            size += len(_dump(row)) + 1
            if size > MAX_ANSWER:
                break
            kept.append(row)
        if kept:
            left_out = len(rows) - len(kept)
            note = f'{left_out} more were left out to keep this short. Narrow it down, or ask for a smaller page.'
            whole = {**value, 'results': kept} if isinstance(value, dict) else {'results': kept}
            return _dump({**whole, 'left_out': note})
    return f'{text[:MAX_ANSWER]}\n[cut off here: the answer is {len(text)} characters long. Ask for less at once.]'


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), default=str)
