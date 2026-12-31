"""Climbing, peaks and traverses. Mounted at ``api/``."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from mountains.views import (
    AscentViewSet, ClimbingRouteViewSet, ClimbingStatsView, CragViewSet, PeakViewSet, SectorViewSet, SummitViewSet,
    TopoViewSet, TraverseViewSet,
)

router = DefaultRouter()
router.include_root_view = False
router.register(r'climbing/crags', CragViewSet, basename='crags')
router.register(r'climbing/sectors', SectorViewSet, basename='climbing-sectors')
router.register(r'climbing/routes', ClimbingRouteViewSet, basename='climbing-routes')
router.register(r'climbing/topos', TopoViewSet, basename='topos')
router.register(r'climbing/ascents', AscentViewSet, basename='ascents')
router.register(r'peaks', PeakViewSet, basename='peaks')
router.register(r'summits', SummitViewSet, basename='summits')
router.register(r'traverses', TraverseViewSet, basename='traverses')

urlpatterns = [
    path('climbing/stats/', ClimbingStatsView.as_view(), name='climbing-stats'),
    path('', include(router.urls)),
]
