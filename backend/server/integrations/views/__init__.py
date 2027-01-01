"""Views for the external-service integrations."""

from .endurain import EndurainViewSet
from .garmin import GarminViewSet
from .immich import ImmichViewSet
from .integration import IntegrationStatusView, IntegrationTestView
from .strava import StravaViewSet
from .wanderer import WandererViewSet

__all__ = ['EndurainViewSet', 'GarminViewSet', 'ImmichViewSet', 'IntegrationStatusView', 'IntegrationTestView', 'StravaViewSet', 'WandererViewSet']
