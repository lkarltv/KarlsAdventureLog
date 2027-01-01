from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.exceptions import APIError
from integrations.models import GarminActivity, GarminIntegration
from integrations.serializers import GarminIntegrationSerializer, GarminLeftOutSerializer
from integrations.services.garmin_connect import GarminConnect
from integrations.tasks import start_garmin_sync
from integrations.throttling import GarminAuthThrottle

_NOT_CONNECTED = OpenApiResponse(description='You have not connected Garmin (`garmin.not_connected`).')
_REFUSED = OpenApiResponse(description='Garmin refused the key (`garmin.key_refused`).')
_AWAY = OpenApiResponse(description='Garmin did not answer (`garmin.unreachable`, `garmin.busy`).')


class GarminViewSet(viewsets.GenericViewSet):
    """
    Your connection to Garmin Connect, which brings your activities in by itself. Routed as a
    singleton. It uses the personal API key from Garmin Connect's settings, which is never returned.
    """

    openapi_tags = ['Integrations']
    queryset = GarminIntegration.objects.none()
    serializer_class = GarminIntegrationSerializer

    def get_throttles(self):
        if getattr(self, 'action', None) in ('create', 'partial_update'):
            return [GarminAuthThrottle()]
        return super().get_throttles()

    def get_integration(self):
        integration = GarminIntegration.objects.filter(user=self.request.user).first()
        if integration is None:
            raise APIError('Connect Garmin first.', code='garmin.not_connected', status=status.HTTP_404_NOT_FOUND)
        return integration

    def _answer(self, integration, code=status.HTTP_200_OK):
        integration.refresh_from_db()
        return Response(self.get_serializer(integration).data, status=code)

    @extend_schema(responses={200: GarminIntegrationSerializer, 404: _NOT_CONNECTED})
    def retrieve(self, request):
        """Get your Garmin connection, and how its last sync went"""
        return self._answer(self.get_integration())

    @extend_schema(responses={
        201: GarminIntegrationSerializer, 400: _REFUSED, 503: _AWAY,
        409: OpenApiResponse(description='Already connected (`garmin.integration_exists`). Use PATCH.'),
    })
    def create(self, request):
        """
        Connect Garmin

        Tries the key first, then starts bringing in the activities since `sync_from`.
        """
        if GarminIntegration.objects.filter(user=request.user).exists():
            raise APIError('You already have a Garmin connection. Change it instead.',
                           code='garmin.integration_exists', status=status.HTTP_409_CONFLICT)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        GarminConnect(serializer.validated_data['api_key']).connect()
        integration = serializer.save(user=request.user)
        start_garmin_sync(integration)
        return self._answer(integration, status.HTTP_201_CREATED)

    @extend_schema(responses={200: GarminIntegrationSerializer, 400: _REFUSED, 404: _NOT_CONNECTED, 503: _AWAY})
    def partial_update(self, request):
        """
        Change your Garmin connection

        Send what changes. Without `api_key` the current one stays. Something new to bring in, such as
        an earlier `sync_from`, comes with the next sync.
        """
        integration = self.get_integration()
        serializer = self.get_serializer(integration, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if 'api_key' in serializer.validated_data:
            GarminConnect(serializer.validated_data['api_key']).connect()
            serializer.save(last_error='', last_error_code='')
        else:
            serializer.save()
        return self._answer(integration)

    @extend_schema(responses={204: OpenApiResponse(description='Disconnected.'), 404: _NOT_CONNECTED})
    def destroy(self, request):
        """
        Disconnect Garmin

        Activities that were brought in stay.
        """
        self.get_integration().delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={202: GarminIntegrationSerializer, 404: _NOT_CONNECTED})
    @action(detail=False, methods=['post'])
    def sync(self, request):
        """
        Look for new Garmin activities now

        Answers at once; `syncing` turns false when it is done. One that is running already goes on.
        """
        integration = self.get_integration()
        start_garmin_sync(integration)
        return self._answer(integration, status.HTTP_202_ACCEPTED)

    @extend_schema(responses={200: GarminLeftOutSerializer(many=True), 404: _NOT_CONNECTED})
    @action(detail=False, methods=['get'], url_path='left-out', pagination_class=None)
    def left_out(self, request):
        """
        List the Garmin activities that could not be brought in

        The latest 50, with the reason: no GPS, or a recording that could not be read.
        """
        self.get_integration()
        rows = GarminActivity.objects.filter(
            user=request.user, outcome__in=[GarminActivity.Outcome.NO_GPS, GarminActivity.Outcome.FAILED],
        ).order_by('-start_date', '-garmin_id')[:50]
        return Response(GarminLeftOutSerializer(rows, many=True).data)
