from datetime import datetime, time, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers, status, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.utils.urls import remove_query_param, replace_query_param
from integrations.serializers import (
    ImmichAssetQuerySerializer, ImmichAssetSerializer, ImmichIntegrationSerializer, ImmichSearchQuerySerializer,
    PhotosPlacedSerializer, PlacePhotosSerializer, PutAwayPhotosSerializer, TrackPhotoAddSerializer,
    TrackPhotoQuerySerializer, TrackPhotosAddedSerializer, TrackPhotoSerializer, UntaggedPhotoQuerySerializer,
    UntaggedPhotosSerializer,
)
from integrations.errors import IntegrationError
from integrations.services import server_urls
from integrations.services import geotag, track_photos
from integrations.services.immich import REQUEST_TIMEOUT, ImmichError, immich_get, search_assets
from integrations.models import ImmichIntegration
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
import requests
from adventures.models import Activity, ContentImage, Location
from adventures.access.audience import has_guest_token
from adventures.access.file_permissions import can_read_content_image
from adventures.services.places.photos import SAFE_CONTENT_TYPES
from adventures.throttling import ImageProxyThrottle
from django.http import HttpResponse, StreamingHttpResponse
from core.exceptions import APIError
from core.net import streaming_self_hosted_session
from core.pagination import StandardResultsSetPagination
from core.parsing import as_uuid
from core.public_url import get_public_url
from core.serializers import validated
import logging

logger = logging.getLogger(__name__)

# What a browser plays. Like pictures, nothing it could run goes through.
PLAYABLE_TYPES = {'video/mp4', 'video/webm', 'video/quicktime', 'video/ogg', 'video/x-matroska', 'video/3gpp'}

IMMICH_REQUEST_TIMEOUT = REQUEST_TIMEOUT

def _server_down():
    return APIError('The Immich server is down or unreachable.', code='immich.server_down', status=503)


def _no_items(code='immich.no_items_found'):
    return APIError('No items found.', code=code, status=status.HTTP_404_NOT_FOUND)


_ASSET_PAGE = inline_serializer('PaginatedImmichAssetList', fields={
    'count': serializers.IntegerField(
        allow_null=True, help_text='How many there are, or null while Immich has more pages (it does not say).',
    ),
    'next': serializers.URLField(allow_null=True),
    'previous': serializers.URLField(allow_null=True),
    'results': ImmichAssetSerializer(many=True),
})


def _paginated_assets():
    return OpenApiResponse(_ASSET_PAGE, description='A page of assets. Follow `next` for more; `?page_size=` sets how many.')


_NOT_CONNECTED = OpenApiResponse(description='You have not connected Immich (`immich.integration_missing`).')
_DOWN = OpenApiResponse(description='Your Immich server is unreachable (`immich.server_down`).')


class ImmichViewSet(viewsets.GenericViewSet):
    """
    Your connection to an Immich photo server, and browsing it.

    Routed as a singleton: there is one connection per user, at `/api/integrations/immich/`.
    """

    openapi_tags = ['Integrations']
    serializer_class = ImmichIntegrationSerializer
    queryset = ImmichIntegration.objects.all()
    pagination_class = StandardResultsSetPagination
    # Actions that page their results set this (see core.openapi.AutoSchema._get_paginator).
    paginate_action = False

    def get_integration(self):
        integration = ImmichIntegration.objects.filter(user=self.request.user).first()
        if integration is None:
            raise APIError(
                'Connect an Immich server first.', code='immich.integration_missing', status=status.HTTP_404_NOT_FOUND
            )
        return integration

    # -- The connection ------------------------------------------------------------------

    @extend_schema(responses={200: ImmichIntegrationSerializer, 404: _NOT_CONNECTED})
    def retrieve(self, request):
        """Get your Immich connection"""
        return Response(self.get_serializer(self.get_integration()).data)

    @extend_schema(
        request=ImmichIntegrationSerializer,
        responses={
            201: ImmichIntegrationSerializer,
            400: OpenApiResponse(description='The server could not be reached with these details '
                                 '(`immich.connection_failed`, with `details`).'),
            409: OpenApiResponse(description='Already connected (`immich.integration_exists`). Use PATCH.'),
        },
    )
    def create(self, request):
        """
        Connect Immich

        Checks the address and API key against the server before saving. The key is never
        returned.
        """
        if ImmichIntegration.objects.filter(user=request.user).exists():
            raise APIError(
                'You already have an Immich connection. Change it instead.',
                code='immich.integration_exists', status=status.HTTP_409_CONFLICT,
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        server_url = self._checked_server_url(
            serializer.validated_data.get('server_url'), serializer.validated_data.get('api_key')
        )
        serializer.save(user=request.user, server_url=server_url)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request=ImmichIntegrationSerializer,
        responses={200: ImmichIntegrationSerializer, 404: _NOT_CONNECTED,
                   400: OpenApiResponse(description='`immich.connection_failed`.')},
    )
    def partial_update(self, request):
        """
        Change your Immich connection

        Send what changes. Leave out `api_key`, or send it blank, to keep the current one.
        Checked again before saving.
        """
        integration = self.get_integration()
        data = request.data.copy()
        api_key = data.get('api_key') if hasattr(data, 'get') else None
        # The settings form leaves the key blank unless the user types a new one.
        if api_key is not None and not str(api_key).strip():
            if getattr(data, '_mutable', True) is False:
                data._mutable = True
            data.pop('api_key')
        serializer = self.get_serializer(integration, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        server_url = self._checked_server_url(
            serializer.validated_data.get('server_url', integration.server_url),
            serializer.validated_data.get('api_key', integration.api_key),
        )
        serializer.save(server_url=server_url)
        return Response(serializer.data)

    @extend_schema(responses={204: OpenApiResponse(description='Disconnected.'), 404: _NOT_CONNECTED})
    def destroy(self, request):
        """
        Disconnect Immich

        Photos already copied into AdventureLog stay; linked ones stop loading.
        """
        self.get_integration().delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _checked_server_url(self, server_url, api_key):
        is_valid, corrected_server_url, error_message = self._validate_immich_connection(server_url, api_key)
        if not is_valid:
            raise APIError(
                f'Cannot connect to Immich server: {error_message}',
                code='immich.connection_failed', details=error_message,
            )
        return corrected_server_url

    def _validate_immich_connection(self, server_url, api_key):
        """
        Validate connection to Immich server before saving integration.
        Returns tuple: (is_valid, corrected_server_url, error_message)
        """
        if not server_url or not api_key:
            return False, server_url, "Server URL and API key are required"
        
        # Ensure server_url has proper format
        if not server_url.startswith(('http://', 'https://')):
            server_url = f"https://{server_url}"
        
        # Reject addresses that must never be called (credentials, cloud metadata) before trying them.
        try:
            original_server_url = server_urls.normalize_server_url(server_url, 'Immich', IntegrationError)
        except IntegrationError as exc:
            return False, server_url.rstrip('/'), exc.user_message
        
        # Try both with and without /api prefix
        test_configs = [
            (original_server_url, f"{original_server_url}/users/me"),
            (f"{original_server_url}/api", f"{original_server_url}/api/users/me")
        ]
        
        headers = {
            'X-API-Key': api_key,
            'Content-Type': 'application/json'
        }
        
        for corrected_url, test_endpoint in test_configs:
            try:
                response = immich_get(
                    test_endpoint, 
                    headers=headers, 
                    timeout=10,  # 10 second timeout
                    verify=True  # SSL verification
                )
                
                if response.status_code == 200:
                    try:
                        json_response = response.json()
                        # Validate expected Immich user response structure
                        required_fields = ['id', 'email', 'name', 'isAdmin', 'createdAt']
                        if all(field in json_response for field in required_fields):
                            return True, corrected_url, None
                        else:
                            continue  # Try next endpoint
                    except (ValueError, KeyError):
                        continue  # Try next endpoint
                elif response.status_code == 401:
                    return False, original_server_url, "Invalid API key or unauthorized access"
                elif response.status_code == 403:
                    return False, original_server_url, "Access forbidden - check API key permissions"
                # Continue to next endpoint for 404 errors
                    
            except requests.exceptions.ConnectTimeout:
                return False, original_server_url, "Connection timeout - server may be unreachable"
            except requests.exceptions.ConnectionError:
                return False, original_server_url, "Cannot connect to server - check URL and network connectivity"
            except requests.exceptions.SSLError:
                return False, original_server_url, "SSL certificate error - check server certificate"
            except requests.exceptions.RequestException as e:
                logger.error(f"RequestException during Immich connection validation: {str(e)}")
                return False, original_server_url, "Connection failed due to a network error."
            except Exception as e:
                logger.error(f"Unexpected error during Immich connection validation: {str(e)}")
                return False, original_server_url, "An unexpected error occurred while validating the connection."
        
        # If we get here, none of the endpoints worked
        return False, original_server_url, "Immich server endpoint not found - check server URL"

    # -- Browsing ------------------------------------------------------------------------

    @staticmethod
    def _day_bounds(selected_date, tz_name=None):
        """
        The day ``selected_date`` as aware datetimes: local midnight to the next local midnight in
        ``tz_name`` (a daylight-saving day is 23 or 25 hours), or UTC.
        """
        zone = ZoneInfo(tz_name) if tz_name else dt_timezone.utc
        return tuple(
            datetime.combine(day, time.min, tzinfo=zone) for day in (selected_date, selected_date + timedelta(days=1))
        )

    @staticmethod
    def _add_image_urls(integration, items):
        public_url = get_public_url()
        for item in items:
            item['image_url'] = (
                f'{public_url}/api/integrations/immich/assets/{integration.id}/{item["id"]}/?size=thumbnail'
            )

    def _paginate_immich_assets(self, integration, request, items):
        paginator = self.pagination_class()
        result_page = paginator.paginate_queryset(items, request)
        self._add_image_urls(integration, result_page)
        return paginator.get_paginated_response(result_page)

    def _search_page(self, integration, request, not_found_code='immich.no_items_found', **wanted):
        """
        One page of a search. ``next`` carries Immich's own cursor. A ``page`` number still works, on
        servers that page that way.
        """
        paginator = self.pagination_class()
        size = paginator.get_page_size(request)
        cursor = request.query_params.get('cursor') or None
        number = None if cursor else request.query_params.get(paginator.page_query_param)
        if number is not None and (not number.isdigit() or int(number) < 1):
            raise NotFound('Invalid page.')
        try:
            found = search_assets(
                integration, size=size, cursor=cursor, page=int(number) if number and int(number) > 1 else None, **wanted,
            )
        except ImmichError as error:
            if error.code == 'immich.search_failed':
                raise _no_items(not_found_code)
            raise
        if not found.items:
            raise _no_items(not_found_code)
        self._add_image_urls(integration, found.items)
        first = cursor is None and number in (None, '1')
        url = remove_query_param(request.build_absolute_uri(), paginator.page_query_param)
        return Response({
            'count': len(found.items) if first and not found.cursor else None,
            'next': replace_query_param(url, 'cursor', found.cursor) if found.cursor else None,
            'previous': None,
            'results': found.items,
        })

    @extend_schema(
        parameters=[ImmichSearchQuerySerializer],
        responses={200: _paginated_assets(), 404: OpenApiResponse(description='Nothing found, or not connected.'),
                   503: _DOWN},
    )
    @action(detail=False, methods=['get'], url_path='search', paginate_action=True)
    def search(self, request):
        """
        Search your photos

        Smart search by `query`, or the photos taken on a `date` (a day in `tz`, else UTC).
        """
        integration = self.get_integration()
        params = validated(ImmichSearchQuerySerializer, request.query_params)
        after, before = self._day_bounds(params['date'], params.get('tz')) if params.get('date') else (None, None)
        return self._search_page(integration, request, query=params.get('query'), after=after, before=before)

    @extend_schema(
        responses={200: OpenApiResponse({'type': 'array', 'items': {'type': 'object'}},
                                        description="Immich's album objects, as Immich returns them."),
                   404: _NOT_CONNECTED, 503: _DOWN},
    )
    @action(detail=False, methods=['get'], pagination_class=None)
    def albums(self, request):
        """List your albums"""
        integration = self.get_integration()
        try:
            response = immich_get(f'{integration.server_url}/albums', headers={'x-api-key': integration.api_key},
                                  timeout=IMMICH_REQUEST_TIMEOUT)
            return Response(response.json())
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            raise _server_down()

    @extend_schema(
        parameters=[OpenApiParameter('album_id', str, OpenApiParameter.PATH, description='The Immich album id.')],
        responses={200: _paginated_assets(), 404: OpenApiResponse(description='Empty album, or not connected.'),
                   503: _DOWN},
    )
    @action(detail=False, methods=['get'], url_path=r'albums/(?P<album_id>[^/.]+)', paginate_action=True)
    def album(self, request, album_id=None):
        """List an album's photos"""
        integration = self.get_integration()
        try:
            response = immich_get(f'{integration.server_url}/albums/{album_id}',
                                  headers={'x-api-key': integration.api_key}, timeout=IMMICH_REQUEST_TIMEOUT)
            res = response.json()
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            raise _server_down()

        album_assets = res.get('assets') if isinstance(res, dict) else None
        if isinstance(album_assets, list) and album_assets:
            return self._paginate_immich_assets(integration, request, album_assets)
        return self._search_page(integration, request, album=album_id, not_found_code='immich.no_assets_found')

    # -- Photos and the outings they are from ------------------------------------------------

    def _thumbnail(self, integration, asset_id):
        return f'{get_public_url()}/api/integrations/immich/assets/{integration.id}/{asset_id}/?size=thumbnail'

    def _own_activity(self, pk):
        activity = Activity.objects.filter(user=self.request.user, pk=pk).select_related('visit__location').first()
        if activity is None:
            raise NotFound('Activity not found.')
        return activity

    @extend_schema(
        methods=['GET'], parameters=[TrackPhotoQuerySerializer],
        responses={
            200: TrackPhotoSerializer(many=True),
            400: OpenApiResponse(description='`activity.no_track` or `activity.no_timestamps`.'),
            404: _NOT_CONNECTED, 503: _DOWN,
        },
    )
    @extend_schema(
        methods=['POST'], request=TrackPhotoAddSerializer,
        responses={
            201: TrackPhotosAddedSerializer,
            400: OpenApiResponse(description='`activity.no_track`, `activity.no_timestamps` or `activity.no_visit`.'),
            404: _NOT_CONNECTED, 503: _DOWN,
        },
    )
    @action(detail=False, methods=['get', 'post'], url_path='track-photos', pagination_class=None)
    def track_photos(self, request):
        """
        Photos taken on an activity

        GET finds the photos and videos in your Immich library from during an activity: ones taken close to
        its track, and ones without a position, placed where the track was at that moment. POST adds the
        ones you choose to the activity's visit; ones already there are left alone.
        """
        integration = self.get_integration()
        adding = request.method == 'POST'
        params = validated(
            TrackPhotoAddSerializer if adding else TrackPhotoQuerySerializer,
            request.data if adding else request.query_params,
        )
        activity = self._own_activity(params['activity'])
        offset = timedelta(minutes=params['clock_offset_minutes'])
        if adding:
            added = track_photos.add_track_photos(integration, activity, params['asset_ids'], offset, params['max_off_track'])
            return Response({'added': len(added)}, status=status.HTTP_201_CREATED)
        photos = track_photos.find_track_photos(integration, activity, offset, params['max_off_track'])
        for photo in photos:
            photo.image_url = self._thumbnail(integration, photo.id)
        return Response(TrackPhotoSerializer(photos, many=True).data)

    @extend_schema(
        parameters=[UntaggedPhotoQuerySerializer],
        responses={200: UntaggedPhotosSerializer, 404: _NOT_CONNECTED, 503: _DOWN},
    )
    @action(detail=False, methods=['get'], url_path='untagged', pagination_class=None)
    def untagged(self, request):
        """
        Photos without a position

        Camera photos and videos in your Immich library that have no location, newest first, without the ones
        you put away. Each comes with the spot on your own recording from that moment, when there is one. A page
        can be short, or empty, before the last one: go on while `cursor` is not null.
        """
        integration = self.get_integration()
        params = validated(UntaggedPhotoQuerySerializer, request.query_params)
        photos, cursor = geotag.untagged_photos(integration, cursor=params.get('cursor'))
        for photo in photos:
            photo['image_url'] = self._thumbnail(integration, photo['id'])
        return Response(UntaggedPhotosSerializer({'results': photos, 'cursor': cursor}).data)

    @extend_schema(
        request=PlacePhotosSerializer,
        responses={
            201: PhotosPlacedSerializer,
            403: OpenApiResponse(description='`immich.write_forbidden`: the key may not change photos.'),
            404: OpenApiResponse(description='Not connected, or not one of your places.'), 503: _DOWN,
        },
    )
    @action(detail=False, methods=['post'], url_path='untagged/place')
    def place_untagged(self, request):
        """
        Say where photos were taken

        Adds the photos to one of your places at a position, and takes them out of the list of photos without one.
        """
        integration = self.get_integration()
        params = validated(PlacePhotosSerializer, request.data)
        location = None
        if params.get('location'):
            location = Location.objects.filter(user=request.user, pk=params['location']).first()
            if location is None:
                raise NotFound('Location not found.')
        place = geotag.place_photos(
            integration, [(photo['id'], photo['is_video']) for photo in params['photos']],
            lat=params['latitude'], lon=params['longitude'], location=location,
            location_name=params.get('location_name', '').strip(), write_back=params['write_back'],
        )
        return Response({'location': place.pk, 'location_name': place.name}, status=status.HTTP_201_CREATED)

    @extend_schema(request=PutAwayPhotosSerializer, responses={204: OpenApiResponse(description='Put away.')})
    @action(detail=False, methods=['post'], url_path='untagged/put-away')
    def put_away_untagged(self, request):
        """
        Snooze or dismiss photos without a position

        They leave the list for `days`, or for good. Nothing changes in Immich.
        """
        self.get_integration()
        params = validated(PutAwayPhotosSerializer, request.data)
        geotag.put_away(request.user, params['asset_ids'], params.get('days'))
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        parameters=[
            OpenApiParameter('integration_id', OpenApiTypes.UUID, OpenApiParameter.PATH,
                             description='The Immich connection the photo comes from.'),
            OpenApiParameter('asset_id', str, OpenApiParameter.PATH, description='The Immich asset id.'),
            ImmichAssetQuerySerializer,
        ],
        responses={
            (200, 'image/*'): OpenApiResponse(response=bytes, description='The image, in the size asked for.'),
            400: OpenApiResponse(description='Unknown `size`.'),
            403: OpenApiResponse(description='The photo is on records you cannot see (`immich.permission_denied`).'),
            404: OpenApiResponse(description='Unknown connection, or the photo is not on any record (`immich.not_found`).'),
            502: OpenApiResponse(description='Immich did not return an image (`immich.invalid_content`).'),
            503: _DOWN,
            504: OpenApiResponse(description='Immich was too slow (`immich.timeout`).'),
        },
    )
    @action(
        detail=False, methods=['get'], url_path=r'assets/(?P<integration_id>[^/.]+)/(?P<asset_id>[^/.]+)',
        permission_classes=[AllowAny], throttle_classes=[ImageProxyThrottle],
    )
    def asset(self, request, integration_id=None, asset_id=None):
        """
        Show an Immich photo

        Serves a photo from the owner's Immich server. Anyone who can see a record the photo
        is on can load it, also without signing in for public records; the owner can load
        any photo from their server.
        """
        size = validated(ImmichAssetQuerySerializer, request.query_params)['size']
        integration, user = self._readable_asset(request, integration_id, asset_id)

        try:
            immich_response = immich_get(
                f'{integration.server_url}/assets/{asset_id}/thumbnail?size={size}',
                headers={'x-api-key': integration.api_key},
                timeout=5,
            )
        except requests.exceptions.ConnectionError:
            raise _server_down()
        except requests.exceptions.Timeout:
            raise APIError('The Immich server took too long.', code='immich.timeout', status=504)

        # The user picks the server, and this is served from the app's own address: only plain picture
        # types go through, never SVG or anything else a browser could run.
        content_type = immich_response.headers.get('Content-Type', 'image/jpeg').split(';')[0].strip().lower()
        if content_type not in SAFE_CONTENT_TYPES:
            raise APIError('Immich did not return an image.', code='immich.invalid_content', status=502)
        response = HttpResponse(immich_response.content, content_type=content_type, status=200)
        response['X-Content-Type-Options'] = 'nosniff'
        response['Content-Security-Policy'] = "default-src 'none'; sandbox"
        # A shared cache may keep it only when the request needed no sign-in or link to pass.
        visibility = 'public' if user is None and not has_guest_token(request) else 'private'
        response['Cache-Control'] = f'{visibility}, max-age=86400, stale-while-revalidate=3600'
        return response

    @extend_schema(
        parameters=[
            OpenApiParameter('integration_id', OpenApiTypes.UUID, OpenApiParameter.PATH,
                             description='The Immich connection the video comes from.'),
            OpenApiParameter('asset_id', str, OpenApiParameter.PATH, description='The Immich asset id.'),
        ],
        responses={
            (200, 'video/*'): OpenApiResponse(response=bytes, description='The video.'),
            (206, 'video/*'): OpenApiResponse(response=bytes, description='The part asked for with `Range`.'),
            403: OpenApiResponse(description='The video is on records you cannot see (`immich.permission_denied`).'),
            404: OpenApiResponse(description='Unknown connection or video.'),
            502: OpenApiResponse(description='Immich did not return a video (`immich.invalid_content`).'),
            503: _DOWN,
        },
    )
    @action(
        detail=False, methods=['get'], url_path=r'assets/(?P<integration_id>[^/.]+)/(?P<asset_id>[^/.]+)/video',
        permission_classes=[AllowAny], throttle_classes=[ImageProxyThrottle],
    )
    def video(self, request, integration_id=None, asset_id=None):
        """
        Play an Immich video

        Streams a video from the owner's Immich server, to the same people who can see its still picture.
        """
        integration, _ = self._readable_asset(request, integration_id, asset_id)
        headers = {'x-api-key': integration.api_key}
        if request.headers.get('Range'):
            headers['Range'] = request.headers['Range']
        # Not a ``with``: the session has to outlive this function while the video is read.
        session = streaming_self_hosted_session()
        try:
            source = session.get(
                f'{integration.server_url}/assets/{asset_id}/video/playback', headers=headers, stream=True, timeout=(5, 60),
            )
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            session.close()
            raise _server_down()
        content_type = source.headers.get('Content-Type', '').split(';')[0].strip().lower()
        if source.status_code not in (200, 206) or content_type not in PLAYABLE_TYPES:
            source.close()
            session.close()
            raise APIError('Immich did not return a video.', code='immich.invalid_content', status=502)

        def chunks():
            try:
                yield from source.raw.stream(256 * 1024)
            finally:
                source.close()
                session.close()

        response = StreamingHttpResponse(chunks(), status=source.status_code, content_type=content_type)
        for name in ('Content-Length', 'Content-Range', 'Accept-Ranges'):
            if source.headers.get(name):
                response[name] = source.headers[name]
        response['X-Content-Type-Options'] = 'nosniff'
        response['Content-Security-Policy'] = "default-src 'none'; sandbox"
        response['Cache-Control'] = 'private, max-age=3600'
        return response

    def _readable_asset(self, request, integration_id, asset_id):
        """The connection an asset is served through and who is asking, or an error when they may not see it."""
        integration = ImmichIntegration.objects.filter(id=as_uuid(integration_id)).first() \
            if as_uuid(integration_id) else None
        if integration is None:
            raise NotFound('Immich connection not found.')
        owner = integration.user

        # Every photo of this Immich asset that the integration's owner has added somewhere
        image_entries = list(
            ContentImage.objects.filter(immich_id=asset_id, user=owner).select_related('content_type')
        )
        user = request.user if request.user.is_authenticated else None
        if user is None or user != owner:
            # The same rule as the rest of the app serves files by: members and guest links of
            # a collection, readers of its public story, and a place's own public flag.
            if not any(can_read_content_image(entry, user, request) for entry in image_entries):
                if image_entries:
                    raise APIError('This photo is private.', code='immich.permission_denied', status=403)
                raise APIError('This photo is not on any record you can see.', code='immich.not_found', status=404)
        return integration, user
