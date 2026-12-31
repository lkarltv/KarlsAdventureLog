from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated


class OwnViewSet(viewsets.GenericViewSet):
    """Records of the signed-in user, found through ``owner``."""

    permission_classes = [IsAuthenticated]
    owner = 'user'

    def get_queryset(self):
        rows = super().get_queryset()
        if getattr(self, 'swagger_fake_view', False):
            return rows.none()
        return rows.filter(**{self.owner: self.request.user})
