"""Modelos de e-mail dos pedidos (RF087). Equipe da loja.

GET            /api/v1/emails/templates/              eventos com o texto atual (personalizado ou padrão)
PUT/DELETE     /api/v1/emails/templates/<evento>/     salva {subject, body} / volta ao padrão
POST           /api/v1/emails/templates/<evento>/preview/  {subject, body} -> texto de exemplo
"""

from decimal import Decimal
from types import SimpleNamespace

from rest_framework.response import Response
from rest_framework.views import APIView

from apps.modules.notifications.models import ModeloEmail
from apps.modules.orders import notificacoes
from apps.shared.core.permissions import IsTenantStaff

EVENTOS = dict(ModeloEmail.EVENTOS)


def _padrao(evento):
    texto = notificacoes.TEXTOS[evento]
    return {
        "subject": notificacoes.ASSUNTOS[evento].replace("{id}", "{pedido}").replace("#{pedido}", "{pedido}"),
        "body": "Olá, {cliente}!\n\n"
        + texto
        + "\n\nPedido {pedido}\n{itens}\nTotal: {total}\n\nAcompanhe em: {link}\n\n{loja}\n",
    }


class _PedidoDeExemplo(SimpleNamespace):
    """Pedido fictício só para a pré-visualização (nada é gravado)."""


def _exemplo():
    item = SimpleNamespace(quantity=2, product_name_snapshot="Caneca esmaltada")
    return _PedidoDeExemplo(
        id=1234,
        user=SimpleNamespace(name="Maria"),
        total_price=Decimal("120.00"),
        items=SimpleNamespace(all=lambda: [item]),
    )


class ModelosView(APIView):
    permission_classes = [IsTenantStaff]

    def get(self, request):
        salvos = {m.event: m for m in ModeloEmail.objects.all()}
        return Response(
            [
                {
                    "event": evento,
                    "label": rotulo,
                    "personalizado": evento in salvos and salvos[evento].is_active,
                    **(
                        {"subject": salvos[evento].subject, "body": salvos[evento].body}
                        if evento in salvos
                        else _padrao(evento)
                    ),
                }
                for evento, rotulo in ModeloEmail.EVENTOS
            ]
            + [{"marcadores": ["{" + m + "}" for m in notificacoes.MARCADORES]}]
        )


class ModeloView(APIView):
    permission_classes = [IsTenantStaff]

    def put(self, request, evento):
        if evento not in EVENTOS:
            return Response({"detail": "Evento inválido."}, status=404)
        assunto = (request.data.get("subject") or "").strip()[:200]
        corpo = (request.data.get("body") or "").strip()[:5000]
        if not assunto or not corpo:
            return Response({"detail": "Preencha o assunto e o texto."}, status=400)
        ModeloEmail.objects.update_or_create(
            event=evento, defaults={"subject": assunto, "body": corpo, "is_active": True}
        )
        return Response({"event": evento, "subject": assunto, "body": corpo, "personalizado": True})

    def delete(self, request, evento):
        ModeloEmail.objects.filter(event=evento).delete()
        return Response({"event": evento, "personalizado": False, **_padrao(evento)})


class PreviaView(APIView):
    permission_classes = [IsTenantStaff]

    def post(self, request, evento):
        pedido = _exemplo()
        return Response(
            {
                "subject": notificacoes.preencher(request.data.get("subject") or "", pedido),
                "body": notificacoes.preencher(request.data.get("body") or "", pedido),
            }
        )
