import base64
import json

import httpx
import pytest

from adventurelog_mcp.app import TOOLS
from adventurelog_mcp.client import MAX_ANSWER, answer

from .conftest import ID

pytestmark = pytest.mark.anyio
GPX = '<?xml version="1.0"?><gpx/>'
MOMENT = '2026-08-09T07:30:00+02:00'

# Every tool, called with everything it takes.
CALLS = {
    'whoami': {}, 'find_endpoints': {'words': 'checklists'},
    'describe_endpoint': {'method': 'POST', 'path': '/api/checklists/'},
    'call_api': {'method': 'GET', 'path': f'/api/notes/{ID}/'},
    'upload_file': {'path': '/api/attachments/', 'file_name': 'a.pdf', 'content': 'YQ==', 'fields': {'content_type': 'location', 'object_id': ID}},
    'delete_record': {'kind': 'crag', 'record': ID},
    'search': {'words': 'hut', 'limit': 5},
    'list_places': {'words': 'hut', 'category': 'general', 'visited': True, 'country': 'DE', 'newest_first': False},
    'get_place': {'place': ID},
    'add_place': {
        'name': 'Hut', 'latitude': 47, 'longitude': 10, 'description': 'x', 'address': 'x', 'category': 'name', 'tags': ['a'],
        'link': 'https://a.example', 'rating': 4, 'visited_from': '2026-08-09', 'collections': [ID], 'even_if_similar': True,
    },
    'update_place': {'place': ID, 'name': 'x', 'latitude': 47, 'longitude': 10, 'category': 'name', 'tags': []},
    'list_categories': {}, 'add_visit': {'place': ID, 'start': '2026-08-09', 'notes': 'x', 'timezone': 'UTC', 'trip': ID, 'rating': 4},
    'add_photo': {'target': ID, 'kind': 'visit', 'content': 'YQ=='}, 'find_on_map': {'words': 'Zugspitze'},
    'set_cover': {'photo': ID, 'place': ID},
    'suggest_nearby': {'category': 'food', 'latitude': 47, 'longitude': 10}, 'world_travel': {'country': 'de'},
    'mark_region_visited': {'region': 'DE-BY'},
    'list_collections': {'kind': 'trip', 'archived': False}, 'get_collection': {'collection': ID}, 'get_plan': {'trip': ID},
    'add_collection': {'name': 'x', 'start': '2026-08-09', 'end': '2026-08-10', 'description': 'x', 'day_count': 2},
    'update_collection': {'collection': ID, 'name': 'x', 'start': '2026-08-09', 'end': '2026-08-10', 'archived': True},
    'add_place_to_collection': {'collection': ID, 'place': ID},
    'add_to_plan': {'trip': ID, 'kind': 'location', 'item': ID, 'day': 2, 'start_time': '10:00', 'end_time': '11:00'},
    'add_lodging': {
        'name': 'x', 'trip': ID, 'kind': 'cabin', 'check_in': '2026-08-09', 'check_out': '2026-08-10', 'timezone': 'UTC', 'address': 'x',
        'latitude': 47, 'longitude': 10, 'reservation_number': 'x', 'description': 'x', 'link': 'https://a.example',
    },
    'add_transport': {
        'name': 'x', 'kind': 'train', 'trip': ID, 'start': MOMENT, 'end': MOMENT, 'from_place': 'x', 'to_place': 'x', 'flight_number': 'x',
        'description': 'x', 'start_timezone': 'UTC', 'end_timezone': 'UTC',
    },
    'add_note': {'name': 'x', 'content': 'x', 'trip': ID, 'day': '2026-08-09', 'links': ['https://a.example']},
    'add_checklist': {'name': 'x', 'items': ['Rope'], 'trip': ID}, 'calendar': {'start': '2026-08-09', 'end': '2026-08-10'},
    'list_activities': {'words': 'x', 'sport': 'Hike', 'year': 2026, 'order': 'highest'}, 'get_activity': {'activity': ID},
    'import_recording': {'file_name': 'a.gpx', 'content': GPX, 'name': 'x', 'sport': 'Hike', 'grade': 'T3', 'place': ID, 'place_name': 'x'},
    'garmin_status': {}, 'sync_garmin': {},
    'log_activity': {
        'sport': 'Bouldering', 'start': MOMENT, 'place': ID, 'place_name': 'x', 'name': 'x', 'duration': '01:30:00', 'distance': 1,
        'elevation_gain': 1, 'grade': '6A',
    },
    'update_activity': {'activity': ID, 'name': 'x', 'sport': 'Hike', 'grade': 'T3', 'grade_system': 'sac_hiking'},
    'find_activity_photos': {'activity': ID, 'clock_offset_minutes': 60}, 'add_activity_photos': {'activity': ID, 'photo_ids': ['a']},
    'list_unplaced_photos': {'cursor': 'x'},
    'place_photos': {'photo_ids': ['a'], 'latitude': 47, 'longitude': 10, 'place': ID, 'place_name': 'x', 'also_in_immich': True},
    'list_peaks': {}, 'summit_log': {'year': 2026, 'peak': ID},
    'add_peak': {'name': 'x', 'latitude': 47, 'longitude': 10, 'elevation': 2962, 'notes': 'x'},
    'log_summit': {'peak': ID, 'date': '2026-08-09', 'notes': 'x', 'activity': ID}, 'find_peaks_on_activity': {'activity': ID},
    'log_peaks_on_activity': {'activity': ID, 'osm_ids': [1]}, 'list_epics': {}, 'get_epic': {'epic': ID},
    'add_epic': {'name': 'x', 'activities': [ID], 'notes': 'x'},
    'update_epic': {'epic': ID, 'name': 'x', 'notes': 'x', 'activities': [ID], 'cover_photo': ID},
    'list_crags': {'words': 'x'}, 'get_crag': {'crag': ID},
    'add_crag': {
        'name': 'x', 'place': ID, 'latitude': 47, 'longitude': 10, 'approach': 'x', 'approach_minutes': 5, 'aspect': 'S', 'rock': 'x', 'descent': 'x',
    },
    'add_sector': {'crag': ID, 'name': 'x', 'notes': 'x'},
    'add_routes': {'crag': ID, 'routes': [{
        'name': 'x', 'grade': '6a', 'discipline': 'trad', 'length': 25, 'pitches': 1, 'bolts': 9, 'stars': 3, 'notes': 'x', 'is_project': True,
        'sector': ID,
    }]},
    'update_route': {
        'route': ID, 'name': 'x', 'grade': '6a', 'discipline': 'boulder', 'length': 5, 'pitches': 1, 'bolts': 1, 'stars': 3, 'notes': 'x',
        'is_project': False, 'sector': ID,
    },
    'list_routes': {'words': 'x', 'crag': ID, 'discipline': 'sport', 'only_projects': True},
    'log_ascent': {
        'route': ID, 'date': '2026-08-09', 'style': 'flash', 'tries': 1, 'partner': 'x', 'felt_grade': '6a', 'rating': 4, 'notes': 'x', 'activity': ID,
    },
    'climbing_logbook': {'year': 2026, 'crag': ID, 'route': ID, 'style': 'flash'}, 'climbing_stats': {'year': 2026},
    'add_topo': {'crag': ID, 'photo': ID, 'name': 'x', 'sector': ID},
    'draw_topo': {'topo': ID, 'lines': [{'route': ID, 'points': [[0.1, 0.9], [0.1, 0.1]], 'markers': [{'type': 'bolt', 'x': 0.1, 'y': 0.5}]}]},
}


def text(result):
    return result.content[0].text


def test_every_tool_is_tried_here():
    assert set(CALLS) == set(TOOLS)


@pytest.mark.parametrize('name', CALLS)
async def test_a_tool_asks_what_the_api_offers(name, assistant, adventurelog):
    result = await assistant.call_tool(name, CALLS[name])
    assert not adventurelog.problems
    assert not result.is_error, text(result)
    assert all(request.headers['x-api-key'] == 'al_test' for _, _, request in adventurelog.requests)


async def test_the_definitions_are_plain(assistant):
    listed = (await assistant.list_tools()).tools
    written = json.dumps([tool.model_dump(mode='json', by_alias=True, exclude_none=True) for tool in listed])
    for word in ('$ref', '$defs', 'anyOf', 'prefixItems', '"null"'):
        assert word not in written
    # They are sent with every request the assistant makes.
    assert len(written) < 40_000
    for tool in listed:
        assert tool.description and len(tool.name) <= 40
        assert tool.annotations.read_only_hint in (True, False)


async def test_reading_tools_only_read(assistant, adventurelog):
    for tool in (await assistant.list_tools()).tools:
        if tool.annotations.read_only_hint:
            adventurelog.requests.clear()
            await assistant.call_tool(tool.name, CALLS[tool.name])
            assert {method for method, _, _ in adventurelog.requests} <= {'GET'}, tool.name


@pytest.mark.parametrize('path', [
    '/api/../admin/', '/admin/', 'http://elsewhere.example/api/notes/', '/api/notes/?x=1', '/api/auth/browser/v1/config', '//elsewhere/api/notes/',
    '/api/notes/%2e%2e/account/', '/media/images/a.jpg',
])
async def test_call_api_reaches_nothing_but_the_api(path, assistant, adventurelog):
    result = await assistant.call_tool('call_api', {'method': 'GET', 'path': path})
    assert result.is_error
    assert {asked for _, asked, _ in adventurelog.requests} <= {'/api/schema/'}


async def test_a_refusal_says_why(assistant, adventurelog):
    adventurelog.reply = httpx.Response(403, json={'detail': 'This API key cannot delete anything.', 'code': 'api_key_scope'})
    result = await assistant.call_tool('delete_record', {'kind': 'note', 'record': ID})
    assert result.is_error
    assert 'cannot delete anything' in text(result) and 'api_key_scope' in text(result)


async def test_a_wrong_argument_never_reaches_the_api(assistant, adventurelog):
    result = await assistant.call_tool('log_ascent', {'route': 'the hard one', 'date': 'yesterday', 'style': 'flash'})
    assert result.is_error
    assert not adventurelog.requests


async def test_a_place_that_is_there_is_not_added_twice(assistant, adventurelog):
    result = await assistant.call_tool('add_place', {'name': 'Hut', 'latitude': 47, 'longitude': 10})
    assert json.loads(text(result))['added'] is False
    assert [path for _, path, _ in adventurelog.requests] == ['/api/locations/check-duplicates/']


async def test_files_arrive_whole(assistant, adventurelog):
    data = bytes(range(256))
    await assistant.call_tool('import_recording', {'file_name': 'a.fit', 'content': base64.b64encode(data).decode()})
    assert data in adventurelog.requests[-1][2].content
    result = await assistant.call_tool('import_recording', {'file_name': 'a.fit', 'content': 'not a file!'})
    assert result.is_error


def test_long_answers_are_cut_and_say_so():
    rows = [{'id': number, 'notes': 'x' * 500, 'geojson': {'a': 1}, 'empty': None} for number in range(1000)]
    cut = json.loads(answer({'count': 1000, 'results': rows}))
    assert 100 < len(cut['results']) < 1000 and 'left out' in cut['left_out']
    assert set(cut['results'][0]) == {'id', 'notes'}
    assert len(answer({'text': 'x' * 200_000})) < MAX_ANSWER + 200
    assert answer({'zero': 0, 'no': False, 'none': None}) == '{"zero":0,"no":false}'
