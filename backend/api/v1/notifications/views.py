"""Notificações internas da equipe (RF078). Cada pessoa vê só as próprias.

GET    /api/v1/notifications/?unread=1       lista (as mais recentes primeiro)
GET    /api/v1/notifications/count/          {"unread": n} (para o sininho do cabeçalho)
POST   /api/v1/notifications/<id>/read/      | /unread/
POST   /api/v1/notifications/read-all/
DELETE /api/v1/notifications/<id>/
"""

from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.modules.notifications.models import Notificacao
from apps.shared.core.permissions import IsTenantStaff


class NotificacaoSerializer(serializers.ModelSerializer):
    lida = serializers.SerializerMethodField()

    class Meta:
        model = Notificacao
        fields = ["id", "kind", "title", "message", "link", "lida", "created_at"]

    def get_lida(self, obj):
        return obj.read_at is not None


class NotificacaoViewSet(mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificacaoSerializer
    permission_classes = [IsTenantStaff]

    def get_queryset(self):
        # Só as do próprio usuário: ninguém lê as notificações dos colegas
        qs = Notificacao.objects.filter(recipient=self.request.user)
        if self.request.query_params.get("unread"):
            qs = qs.filter(read_at__isnull=True)
        return qs

    @action(detail=False, methods=["get"])
    def count(self, request):
        return Response({"unread": Notificacao.objects.filter(recipient=request.user, read_at__isnull=True).count()})

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        notificacao = self.get_object()
        notificacao.read_at = notificacao.read_at or timezone.now()
        notificacao.save(update_fields=["read_at"])
        return Response(NotificacaoSerializer(notificacao).data)

    @action(detail=True, methods=["post"])
    def unread(self, request, pk=None):
        notificacao = self.get_object()
        notificacao.read_at = None
        notificacao.save(update_fields=["read_at"])
        return Response(NotificacaoSerializer(notificacao).data)

    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        total = Notificacao.objects.filter(recipient=request.user, read_at__isnull=True).update(read_at=timezone.now())
        return Response({"marcadas": total})
