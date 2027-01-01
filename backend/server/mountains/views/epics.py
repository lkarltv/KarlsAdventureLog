"""Epics. Everyone sees only their own."""

from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.exceptions import APIError
from core.serializers import validated
from mountains.models import Epic
from mountains.serializers import EpicPhotoSerializer, EpicQuerySerializer, EpicSerializer, EpicSeriesSerializer
from mountains.services import epics

from .common import OwnViewSet


@extend_schema_view(list=extend_schema(parameters=[EpicQuerySerializer]))
class EpicViewSet(viewsets.ModelViewSet, OwnViewSet):
    """
    Several activities shown as one adventure, of any sport and over any number of days. An activity is
    part of one epic at most. Deleting an epic keeps its activities.
    """

    openapi_tags = ['Epics']
    queryset = Epic.objects.prefetch_related(*EpicSerializer.prefetches).order_by('-created_at', 'pk')
    serializer_class = EpicSerializer
    pagination_class = None

    def get_queryset(self):
        rows = super().get_queryset()
        if self.action == 'list':
            activity = validated(EpicQuerySerializer, self.request.query_params).get('activity')
            if activity:
                rows = rows.filter(parts__activity=activity)
        return rows

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @extend_schema(responses={200: EpicSeriesSerializer, 404: OpenApiResponse(description='No track to show.')})
    @action(detail=True, methods=['get'])
    def series(self, request, pk=None):
        """The tracks of an epic one after another, for charts"""
        found = epics.epic_series(self.get_object())
        if found is None:
            raise APIError('None of these activities has a track.', code='activity.no_track', status=404)
        return Response(found)

    @extend_schema(responses=EpicPhotoSerializer(many=True))
    @action(detail=True, methods=['get'], pagination_class=None)
    def photos(self, request, pk=None):
        """The photos of its activities, in the order of the days"""
        found = EpicPhotoSerializer(
            epics.photos(self.get_object()), many=True, context=self.get_serializer_context(),
        ).data
        return Response([photo for photo in found if photo is not None])
