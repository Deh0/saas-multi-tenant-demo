"""Criação de notificações internas (RF078)."""

from datetime import timedelta

from django.utils import timezone

from apps.shared.core.permissions import pode_acessar_modulo

from .models import Notificacao


def equipe(modulo=None):
    """Donos e funcionários ativos; com `modulo`, só quem tem acesso a ele (ex.: "financeiro")."""
    from django.contrib.auth import get_user_model
    from django.db.models import Q

    pessoas = (
        get_user_model()
        .objects.filter(is_active=True)
        .filter(Q(master_profile__status="active") | Q(employee_profile__status="active"))
        .distinct()
    )
    return [p for p in pessoas if modulo is None or pode_acessar_modulo(p, modulo)]


def notificar_equipe(tipo, titulo, mensagem="", link="/painel", modulo=None, evitar_repetir_horas=None):
    """Cria a notificação para cada pessoa da equipe. Retorna quantas criou.

    evitar_repetir_horas: não repete a mesma notificação (tipo + título) dentro desse prazo
    (ex.: o lembrete diário de uma conta vencida não vira uma pilha de avisos iguais).
    """
    criadas = 0
    for pessoa in equipe(modulo):
        if evitar_repetir_horas:
            desde = timezone.now() - timedelta(hours=evitar_repetir_horas)
            if Notificacao.objects.filter(recipient=pessoa, kind=tipo, title=titulo, created_at__gte=desde).exists():
                continue
        Notificacao.objects.create(recipient=pessoa, kind=tipo, title=titulo, message=mensagem, link=link)
        criadas += 1
    return criadas


def limpar_antigas(dias=90):
    """Lidas há mais de `dias` são apagadas (histórico enxuto)."""
    return Notificacao.objects.filter(read_at__lt=timezone.now() - timedelta(days=dias)).delete()[0]
