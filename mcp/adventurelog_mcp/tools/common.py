"""Argument types the tools share. Their descriptions are what the assistant reads."""

from __future__ import annotations

import base64
import binascii
import re
from typing import Annotated, Any
from uuid import UUID

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

Page = Annotated[int, Field(ge=1, description='1 is the first page.')]
PageSize = Annotated[int, Field(ge=1, le=200)]
Day = Annotated[str, Field(pattern=r'^\d{4}-\d{2}-\d{2}$', description='YYYY-MM-DD')]
Moment = Annotated[str, Field(description='A day (2026-08-09), or a time with its offset (2026-08-09T07:30:00+02:00).')]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
Content = Annotated[str, Field(description='The file, base64 encoded. GPX, TCX and KML may be sent as plain text.')]


def given(**fields: Any) -> dict:
    """Only what was said, so leaving something out never clears it. Ids become text."""
    return {
        name: str(value) if isinstance(value, UUID) else [str(item) if isinstance(item, UUID) else item for item in value]
        if isinstance(value, list) else value
        for name, value in fields.items() if value is not None
    }


def moment(value: str | None) -> str | None:
    """A day alone is an all-day date: midnight UTC, as AdventureLog keeps those."""
    if value and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value.strip()):
        return f'{value.strip()}T00:00:00Z'
    return value


def file_bytes(content: str) -> bytes:
    if content.lstrip().startswith('<'):
        return content.encode()
    try:
        return base64.b64decode(re.sub(r'\s+', '', content.partition('base64,')[2] or content), validate=True)
    except (binascii.Error, ValueError):
        raise ToolError('The file is neither base64 nor XML text.')


def _name(record: Any) -> Any:
    return record.get('name') if isinstance(record, dict) else record


def trim_place(place: dict) -> dict:
    """A place in a list: what tells it apart, and how much there is about it."""
    return {
        'id': place.get('id'), 'name': place.get('name'), 'address': place.get('location'),
        'latitude': place.get('latitude'), 'longitude': place.get('longitude'),
        'category': _name(place.get('category')), 'tags': place.get('tags'),
        'country': _name(place.get('country')), 'region': _name(place.get('region')),
        'is_visited': place.get('is_visited'), 'rating': place.get('rating'),
        'visits': [
            {'start': visit.get('start_date'), 'end': visit.get('end_date'), 'activities': len(visit.get('activities') or [])}
            for visit in place.get('visits') or []
        ],
        'photos': len(place.get('images') or []),
    }
