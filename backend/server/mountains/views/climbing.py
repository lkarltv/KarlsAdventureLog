"""Crags, their sectors, routes and topos, and the logbook. Everyone sees only their own."""

from django.db.models import Count, Max, Q
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.pagination import StandardResultsSetPagination
from core.serializers import validated
from mountains.models import SENDS, Ascent, ClimbingRoute, Crag, Sector, Topo
from mountains.serializers import (
    AscentQuerySerializer, AscentSerializer, ClimbingRouteSerializer, ClimbingStatsQuerySerializer,
    ClimbingStatsSerializer, CragCreateSerializer, CragListQuerySerializer, CragListSerializer, CragSerializer,
    RouteQuerySerializer, RoutesAddSerializer, SectorSerializer, TopoLinesSerializer, TopoSerializer,
)
from mountains.services import climbing


class OwnViewSet(viewsets.GenericViewSet):
    """Records of the signed-in user, found through ``owner``."""

    openapi_tags = ['Climbing']
    permission_classes = [IsAuthenticated]
    owner = 'crag__user'

    def get_queryset(self):
        rows = super().get_queryset()
        if getattr(self, 'swagger_fake_view', False):
            return rows.none()
        return rows.filter(**{self.owner: self.request.user})


@extend_schema_view(
    list=extend_schema(parameters=[CragListQuerySerializer], responses=CragListSerializer(many=True)),
    create=extend_schema(request=CragCreateSerializer, responses={201: CragSerializer}),
)
class CragViewSet(mixins.RetrieveModelMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin, OwnViewSet):
    """
    Crags: your places with climbing on them.

    A crag comes with its sectors, routes (with your ascents) and topos. Its name, position, photos and visits
    are those of its `location`. Deleting a crag deletes its routes, topos and ascents, and keeps the location.
    """

    queryset = Crag.objects.all()
    serializer_class = CragSerializer
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']
    owner = 'user'

    def get_queryset(self):
        rows = super().get_queryset().select_related('location')
        if self.action == 'list':
            return rows.prefetch_related('location__images')
        return rows.prefetch_related(
            'sectors', 'routes__ascents__route__crag__location', 'routes__crag__location', 'topos__image', 'topos__lines',
        )

    def list(self, request):
        params = validated(CragListQuerySerializer, request.query_params)
        rows = self.get_queryset()
        if params.get('location'):
            rows = rows.filter(location=params['location'])
        if params.get('q'):
            named = ClimbingRoute.objects.filter(name__icontains=params['q'], crag__user=request.user).values('crag')
            rows = rows.filter(Q(location__name__icontains=params['q']) | Q(pk__in=named))
        rows = rows.annotate(
            route_count=Count('routes', distinct=True),
            sent_count=Count('routes', filter=Q(routes__ascents__style__in=SENDS), distinct=True),
            project_count=Count('routes', filter=Q(routes__is_project=True), distinct=True),
            last_climbed=Max('routes__ascents__date'),
        ).order_by('location__name', 'pk')
        return Response(CragListSerializer(rows, many=True, context=self.get_serializer_context()).data)

    def create(self, request):
        fields = dict(validated(CragCreateSerializer, request.data, context=self.get_serializer_context()))
        where = {name: fields.pop(name) for name in ('location', 'name', 'latitude', 'longitude') if name in fields}
        crag = climbing.create_crag(request.user, fields, **where)
        return Response(self.get_serializer(crag).data, status=status.HTTP_201_CREATED)


class SectorViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                    mixins.DestroyModelMixin, OwnViewSet):
    """The parts of a crag. Deleting one keeps its routes, without a sector."""

    queryset = Sector.objects.all()
    serializer_class = SectorSerializer

    def perform_create(self, serializer):
        position = serializer.validated_data.get('position')
        serializer.save(position=position or climbing.next_position(serializer.validated_data['crag'].sectors))


@extend_schema_view(list=extend_schema(parameters=[RouteQuerySerializer]))
class ClimbingRouteViewSet(viewsets.ModelViewSet, OwnViewSet):
    """Routes, boulders and via ferratas at a crag, each with your ascents of it."""

    queryset = ClimbingRoute.objects.all()
    serializer_class = ClimbingRouteSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return super().get_queryset().select_related('crag__location').prefetch_related('ascents__route__crag__location')

    def filter_queryset(self, queryset):
        if self.action != 'list':
            return queryset
        params = validated(RouteQuerySerializer, self.request.query_params)
        if params.get('crag'):
            queryset = queryset.filter(crag=params['crag'])
        if params.get('discipline'):
            queryset = queryset.filter(discipline=params['discipline'])
        if params['projects']:
            queryset = queryset.filter(is_project=True)
        if params.get('q'):
            queryset = queryset.filter(Q(name__icontains=params['q']) | Q(grade__iexact=params['q']))
        return queryset.order_by('crag__location__name', 'position', 'created_at', 'pk')

    def perform_create(self, serializer):
        fields = serializer.validated_data
        serializer.save(position=fields.get('position') or climbing.next_position(fields['crag'].routes))

    @extend_schema(request=RoutesAddSerializer, responses={201: ClimbingRouteSerializer(many=True)}, filters=False)
    @action(detail=False, methods=['post'], url_path='add-many', pagination_class=None)
    def add_many(self, request):
        """
        Add several routes to one crag

        All of them or none: one unknown grade refuses the whole list.
        """
        fields = validated(RoutesAddSerializer, request.data, context=self.get_serializer_context())
        routes = climbing.add_routes(fields['crag'], fields['routes'])
        return Response(self.get_serializer(routes, many=True).data, status=status.HTTP_201_CREATED)


class TopoViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                  mixins.DestroyModelMixin, OwnViewSet):
    """Photos of a crag with its routes drawn on them. Deleting a topo keeps the photo and the routes."""

    queryset = Topo.objects.select_related('image').prefetch_related('lines')
    serializer_class = TopoSerializer

    def perform_create(self, serializer):
        fields = dict(serializer.validated_data)
        serializer.instance = climbing.add_topo(fields.pop('crag'), fields.pop('image'), **fields)

    @extend_schema(request=TopoLinesSerializer, responses=TopoSerializer)
    @action(detail=True, methods=['put'])
    def lines(self, request, pk=None):
        """
        Replace everything drawn on a topo

        Send every line that should be there; one that is left out is taken off the photo.
        """
        topo = self.get_object()
        fields = validated(TopoLinesSerializer, request.data, context=self.get_serializer_context())
        climbing.draw_lines(topo, [dict(line) for line in fields['lines']])
        return Response(self.get_serializer(self.get_object()).data)


@extend_schema_view(
    list=extend_schema(parameters=[AscentQuerySerializer]),
    create=extend_schema(description='A project climbed onsight, flash or redpoint stops being one.'),
)
class AscentViewSet(viewsets.ModelViewSet, OwnViewSet):
    """Your logbook: every ascent and attempt, newest first."""

    queryset = Ascent.objects.select_related('route__crag__location')
    serializer_class = AscentSerializer
    pagination_class = StandardResultsSetPagination
    owner = 'route__crag__user'

    def filter_queryset(self, queryset):
        if self.action != 'list':
            return queryset
        params = validated(AscentQuerySerializer, self.request.query_params)
        for name, lookup in (
            ('route', 'route'), ('crag', 'route__crag'), ('activity', 'activity'), ('year', 'date__year'), ('style', 'style'),
        ):
            if params.get(name):
                queryset = queryset.filter(**{lookup: params[name]})
        return queryset

    def perform_create(self, serializer):
        serializer.instance = climbing.log_ascent(serializer.validated_data)


class ClimbingStatsView(APIView):
    openapi_tags = ['Climbing']
    permission_classes = [IsAuthenticated]

    @extend_schema(parameters=[ClimbingStatsQuerySerializer], responses=ClimbingStatsSerializer)
    def get(self, request):
        """
        Your climbing in numbers

        Totals, a grade pyramid for each scale, and every year. The years are always all there.
        """
        params = validated(ClimbingStatsQuerySerializer, request.query_params)
        stats = climbing.climbing_stats(
            request.user, year=params.get('year'), disciplines=params.get('discipline') or (),
        )
        return Response(ClimbingStatsSerializer(stats).data)
