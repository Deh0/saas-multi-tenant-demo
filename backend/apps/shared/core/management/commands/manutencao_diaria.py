"""Tarefas diárias de manutenção, em TODAS as lojas (rode uma vez por dia pelo cron).

    python manage.py manutencao_diaria

Em cada loja:
1. cancela pedidos não pagos depois de PEDIDO_EXPIRA_HORAS (o estoque reservado volta);
2. envia UM lembrete de carrinho abandonado a quem aceitou receber marketing;
3. apaga tokens de sessão já vencidos (a lista de revogados não cresce para sempre);
4. apaga carrinhos parados há mais de CARRINHO_RETENCAO_DIAS;
5. apaga registros de auditoria mais antigos que AUDITORIA_RETENCAO_DIAS.

No schema público (usuários da plataforma) só os itens 3 e 5.
Um erro em uma loja é registrado e não impede as outras.
"""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone
from django_tenants.utils import get_public_schema_name, get_tenant_model, schema_context, tenant_context


def limpar_tokens_e_auditoria():
    from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

    from apps.shared.users.models import AuditLog

    agora = timezone.now()
    tokens, _ = OutstandingToken.objects.filter(expires_at__lt=agora).delete()
    # QuerySet.delete() não passa pelo AuditLog.delete() (que bloqueia exclusões avulsas):
    # este é o ÚNICO lugar em que a auditoria é apagada, e só pela regra de retenção.
    limite = agora - timedelta(days=settings.AUDITORIA_RETENCAO_DIAS)
    auditoria, _ = AuditLog.objects.filter(created_at__lt=limite).delete()
    return {"tokens": tokens, "auditoria": auditoria}


def manutencao_da_loja():
    from apps.modules.orders import notificacoes
    from apps.modules.orders import services as pedidos
    from apps.modules.orders.models import Cart

    resultado = {"pedidos_expirados": pedidos.expirar_pedidos_nao_pagos()}
    resultado["lembretes_de_carrinho"] = notificacoes.lembrar_carrinhos_abandonados()
    limite = timezone.now() - timedelta(days=settings.CARRINHO_RETENCAO_DIAS)
    parados = Cart.objects.com_ultima_atividade().filter(ultima_atividade__lt=limite).values_list("pk", flat=True)
    resultado["carrinhos"], _ = Cart.objects.filter(pk__in=list(parados)).delete()
    resultado.update(limpar_tokens_e_auditoria())
    return resultado


class Command(BaseCommand):
    help = "Manutenção diária de todas as lojas (pedidos expirados, tokens, carrinhos e auditoria)."

    def handle(self, *args, **options):
        publico = get_public_schema_name()
        falhas = 0

        with schema_context(publico):
            self.stdout.write(f"[plataforma] {limpar_tokens_e_auditoria()}")
            lojas = list(get_tenant_model().objects.exclude(schema_name=publico).order_by("schema_name"))

        for loja in lojas:
            try:
                # tenant_context (e não só o schema): os e-mails precisam saber qual é a loja
                with tenant_context(loja):
                    self.stdout.write(f"[{loja.schema_name}] {manutencao_da_loja()}")
            except Exception as erro:  # noqa: BLE001 - uma loja com problema não para as outras
                falhas += 1
                self.stderr.write(f"[{loja.schema_name}] ERRO: {erro!r}")

        if falhas:
            self.stderr.write(self.style.ERROR(f"{falhas} loja(s) com erro."))
            raise SystemExit(1)
        self.stdout.write(self.style.SUCCESS("Manutenção concluída."))
