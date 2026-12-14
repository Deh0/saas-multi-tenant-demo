"""Funcionários e cargos da loja (RF082 a RF085). Só o DONO gerencia (ver core/permissions.py).

Senha provisória (RF033): gerada pelo sistema e mostrada UMA vez ao dono, que a repassa ao
funcionário. Ela NÃO vai por e-mail (um e-mail interceptado entregaria o acesso). No primeiro
login o funcionário é obrigado a criar a própria senha (must_change_password).
"""

import secrets
import string
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.shared.core.emails import enviar_email, nome_da_loja, url_da_loja
from apps.shared.core.permissions import MODULOS_ERP

from .models import AuditLog, Employee
from .tenant_jwt_views import revogar_sessoes


class ErroFuncionarios(Exception):
    pass


def senha_provisoria():
    """12 caracteres sem os que confundem na leitura (0/O, 1/l/I)."""
    alfabeto = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")
    return "".join(secrets.choice(alfabeto) for _ in range(12))


def validar_modulos(modulos):
    invalidos = [m for m in (modulos or []) if m not in MODULOS_ERP]
    if invalidos:
        raise ErroFuncionarios(f"Módulos inexistentes: {', '.join(invalidos)}.")
    return list(dict.fromkeys(modulos or []))


@transaction.atomic
def cadastrar(dados, cargo=None):
    """dados: name, surname, email, cpf, phone_number?, employee_function?, admission_date?.

    Retorna (funcionario, senha_provisoria). A senha só existe neste momento.
    """
    User = get_user_model()
    email = dados["email"].strip().lower()
    if User.objects.filter(email=email).exists():
        raise ErroFuncionarios("Já existe uma conta com este e-mail nesta loja.")
    senha = senha_provisoria()
    user = User.objects.create_user(
        email=email,
        password=senha,
        name=dados["name"],
        surname=dados["surname"],
        cpf=dados["cpf"],
        phone_number=dados.get("phone_number") or None,
        must_change_password=True,
    )
    funcionario = Employee.objects.create(
        user=user,
        role=cargo,
        employee_function=dados.get("employee_function") or None,
        admission_date=dados.get("admission_date") or timezone.localdate(),
    )
    # RF087.1: boas-vindas com o endereço de acesso (sem a senha: ela é entregue pelo dono)
    enviar_email(
        email,
        f"{nome_da_loja()}: seu acesso ao sistema",
        f"Olá, {user.name}!\n\nVocê foi cadastrado(a) na equipe da {nome_da_loja()}.\n"
        f"Acesse {url_da_loja('/login')} com este e-mail e a senha provisória que você recebeu "
        "do responsável pela loja. No primeiro acesso você vai criar a sua própria senha.\n\n"
        "Se você não esperava este e-mail, avise a loja.\n",
    )
    return funcionario, senha


def redefinir_senha(funcionario):
    """RF034 (equipe): o dono gera uma nova senha provisória e derruba as sessões abertas."""
    user = funcionario.user
    senha = senha_provisoria()
    user.set_password(senha)
    user.must_change_password = True
    user.failed_login_attempts = 0
    user.locked_until = None
    user.save(update_fields=["password", "must_change_password", "failed_login_attempts", "locked_until"])
    revogar_sessoes(user)
    return senha


def desativar(funcionario):
    """RF083: encerra as sessões na hora e impede novos logins; o histórico é preservado."""
    funcionario.status = "inactive"
    funcionario.termination_date = funcionario.termination_date or timezone.localdate()
    funcionario.save(update_fields=["status", "termination_date", "updated_at"])
    funcionario.user.is_active = False
    funcionario.user.save(update_fields=["is_active"])
    revogar_sessoes(funcionario.user)


def reativar(funcionario):
    funcionario.status = "active"
    funcionario.termination_date = None
    funcionario.save(update_fields=["status", "termination_date", "updated_at"])
    funcionario.user.is_active = True
    funcionario.user.save(update_fields=["is_active"])


def excluir_cargo(cargo, confirmar=False):
    """RF084: avisa quem perde as permissões; só exclui com confirmação."""
    afetados = list(cargo.employees.select_related("user"))
    if afetados and not confirmar:
        raise ErroFuncionarios(
            "Este cargo tem funcionários: "
            + ", ".join(f.user.get_full_name() for f in afetados)
            + ". Confirme para excluir (eles ficarão sem cargo e sem acesso aos módulos)."
        )
    cargo.delete()  # Employee.role é SET_NULL


def indicadores(dias=30):
    """RF086.1: ativos, desativados e cadastrados no período."""
    desde = timezone.now() - timedelta(days=dias)
    return {
        "ativos": Employee.objects.filter(status="active").count(),
        "desativados": Employee.objects.exclude(status="active").count(),
        "novos": Employee.objects.filter(created_at__gte=desde).count(),
        "dias": dias,
    }


def atividades(funcionario, limite=50):
    """RF085: o que o funcionário fez (a trilha de auditoria filtrada por ele)."""
    return AuditLog.objects.filter(user=funcionario.user).order_by("-created_at")[:limite]


def cargo_do_usuario(user):
    """RF038: nome do cargo para o cabeçalho ("Dona da loja" para o UserMaster)."""
    from apps.shared.core.permissions import eh_dono

    if eh_dono(user):
        return "Dono(a) da loja"
    funcionario = Employee.objects.filter(user=user).select_related("role").first()
    if funcionario is None:
        return None
    return funcionario.role.name if funcionario.role else (funcionario.employee_function or "Equipe")


def desempenho(funcionario, dias=30):
    """RF051.1/RF086: vendas no balcão feitas pela pessoa nos últimos `dias`."""
    from django.db.models import Count, Sum

    from apps.modules.orders.models import Order

    desde = timezone.now() - timedelta(days=dias)
    dados = (
        Order.objects.filter(sold_by=funcionario.user, created_at__gte=desde)
        .exclude(status="canceled")
        .aggregate(vendas=Count("id"), total=Sum("total_price"))
    )
    return {"dias": dias, "vendas": dados["vendas"], "total": str(dados["total"] or "0.00")}
