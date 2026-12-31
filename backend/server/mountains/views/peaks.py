"""The summit log, and traverses. Everyone sees only their own."""

from django.db.models import Count, F, Max, Min
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.exceptions import APIError
from core.pagination import StandardResultsSetPagination
from core.serializers import validated
from mountains.models import Peak, Summit, Traverse
from mountains.serializers import (
    LogPeaksSerializer, PeakListSerializer, PeakOnTrackSerializer, PeakSerializer, PeaksOnTrackQuerySerializer,
    SummitQuerySerializer, SummitSerializer, TraverseSerializer, TraverseSeriesSerializer,
)
from mountains.services import peaks
from mountains.services.traverses import traverse_series
from mountains.tasks import match_peak

from .common import OwnViewSet


@extend_schema_view(
    list=extend_schema(responses=PeakListSerializer(many=True)),
    create=extend_schema(
        description='Every recording of yours that goes within 60 meters of it is logged as a summit, those you have '
        'and those to come. The ones you have are looked through in the background.'
    ),
)
class PeakViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                  mixins.DestroyModelMixin, OwnViewSet):
    """Peaks you climbed or want to, with your summits."""

    openapi_tags = ['Peaks']
    queryset = Peak.objects.all()
    serializer_class = PeakSerializer
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        rows = super().get_queryset()
        return rows if self.action == 'list' else rows.prefetch_related('summits__peak', 'summits__activity')

    def list(self, request):
        rows = self.get_queryset().annotate(
            summit_count=Count('summits'), first_summit=Min('summits__date'), last_summit=Max('summits__date'),
        ).order_by(F('elevation').desc(nulls_last=True), 'name', 'pk')
        return Response(PeakListSerializer(rows, many=True).data)

    def perform_create(self, serializer):
        peak = serializer.save(user=self.request.user)
        match_peak.defer(peak_id=str(peak.pk))

    @extend_schema(
        methods=['GET'], parameters=[PeaksOnTrackQuerySerializer], filters=False,
        responses={
            200: PeakOnTrackSerializer(many=True), 404: OpenApiResponse(description='`activity.no_track`'),
            502: OpenApiResponse(description='OpenStreetMap could not be reached.'),
        },
    )
    @extend_schema(methods=['POST'], request=LogPeaksSerializer, responses={201: SummitSerializer(many=True)}, filters=False)
    @action(detail=False, methods=['get', 'post'], url_path='on-track', pagination_class=None)
    def on_track(self, request):
        """
        Peaks a recording went over

        `GET` finds the named peaks on OpenStreetMap within 60 meters of the track, in the order they were
        reached. `POST` logs the chosen ones as summits, and keeps the peaks.
        """
        context = self.get_serializer_context()
        if request.method == 'POST':
            fields = validated(LogPeaksSerializer, request.data, context=context)
            summits = peaks.log_peaks_on_track(request.user, fields['activity'], fields['osm_ids'])
            return Response(SummitSerializer(summits, many=True).data, status=status.HTTP_201_CREATED)
        activity = validated(PeaksOnTrackQuerySerializer, request.query_params, context=context)['activity']
        found = peaks.peaks_on_track(request.user, activity)
        logged = set(Summit.objects.filter(activity=activity).values_list('peak', flat=True))
        for item in found:
            item.logged = item.peak is not None and item.peak.pk in logged
        return Response(PeakOnTrackSerializer(found, many=True).data)


@extend_schema_view(list=extend_schema(parameters=[SummitQuerySerializer]))
class SummitViewSet(viewsets.ModelViewSet, OwnViewSet):
    """Your summit log, newest first."""

    openapi_tags = ['Peaks']
    queryset = Summit.objects.select_related('peak', 'activity')
    serializer_class = SummitSerializer
    pagination_class = StandardResultsSetPagination
    owner = 'peak__user'

    def filter_queryset(self, queryset):
        if self.action != 'list':
            return queryset
        params = validated(SummitQuerySerializer, self.request.query_params)
        for name, lookup in (('activity', 'activity'), ('peak', 'peak'), ('year', 'date__year')):
            if params.get(name):
                queryset = queryset.filter(**{lookup: params[name]})
        return queryset


class TraverseViewSet(viewsets.ModelViewSet, OwnViewSet):
    """Several recordings that were one outing, such as a tour from hut to hut. Deleting one keeps the recordings."""

    openapi_tags = ['Peaks']
    queryset = Traverse.objects.prefetch_related(
        'activities__visit__location', 'activities__day__collection', 'activities__collection',
    ).order_by('-created_at', 'pk')
    serializer_class = TraverseSerializer
    pagination_class = None

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @extend_schema(responses={200: TraverseSeriesSerializer, 404: OpenApiResponse(description='No track to show.')})
    @action(detail=True, methods=['get'])
    def series(self, request, pk=None):
        """The tracks of a traverse one after another, for charts"""
        found = traverse_series(self.get_object())
        if found is None:
            raise APIError('None of these recordings has a track.', code='activity.no_track', status=404)
        return Response(found)
