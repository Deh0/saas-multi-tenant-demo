"""Regras de recuperação e troca de senha (RF004 / RF005).

Fluxo de "Esqueci minha senha":
1. O cliente informa o e-mail. A resposta é SEMPRE a mesma, exista a conta ou não
   (assim ninguém descobre quais e-mails são clientes da loja).
2. Se a conta existe, enviamos um link com uid + token. O token é do Django
   (default_token_generator): vale por PASSWORD_RESET_TIMEOUT e deixa de valer assim
   que a senha muda ou o usuário faz login (porque depende do hash e do last_login).
3. Com o link, o cliente define a nova senha. Todas as sessões abertas são encerradas.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from apps.shared.core.emails import enviar_email, nome_da_loja, url_da_loja

from .auditoria import registrar
from .models import AuditLog
from .tenant_jwt_views import revogar_sessoes


class LinkInvalido(Exception):
    pass


def pedir_redefinicao(request, email):
    """Envia o link de redefinição, se houver conta ativa com este e-mail nesta loja."""
    user = get_user_model().objects.filter(email__iexact=email.strip(), is_active=True).first()
    registrar(
        request, AuditLog.SENHA_REDEFINICAO_PEDIDA, user=user, email=email.strip().lower(), conta_existe=bool(user)
    )
    if user is None:
        return
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = url_da_loja(f"/redefinir-senha?uid={uid}&token={token}")
    loja = nome_da_loja()
    enviar_email(
        user.email,
        f"{loja}: redefinição de senha",
        f"Olá, {user.name}!\n\n"
        f"Recebemos um pedido para redefinir a senha da sua conta na {loja}.\n"
        f"Para criar uma nova senha, acesse o link abaixo (válido por 1 hora):\n\n{link}\n\n"
        "Se você não fez esse pedido, ignore este e-mail: sua senha continua a mesma.\n",
    )


def usuario_do_link(uid, token):
    try:
        pk = force_str(urlsafe_base64_decode(uid))
        user = get_user_model().objects.get(pk=pk, is_active=True)
    except (TypeError, ValueError, OverflowError, get_user_model().DoesNotExist) as erro:
        raise LinkInvalido from erro
    if not default_token_generator.check_token(user, token):
        raise LinkInvalido
    return user


def definir_nova_senha(request, user, nova_senha, acao):
    """Valida, grava a nova senha, desbloqueia a conta e encerra as outras sessões."""
    validate_password(nova_senha, user)
    user.set_password(nova_senha)
    user.failed_login_attempts = 0
    user.locked_until = None
    user.save(update_fields=["password", "failed_login_attempts", "locked_until"])
    revogar_sessoes(user)
    registrar(request, acao, user=user)
    enviar_email(
        user.email,
        f"{nome_da_loja()}: sua senha foi alterada",
        f"Olá, {user.name}!\n\nA senha da sua conta foi alterada agora há pouco.\n"
        'Se não foi você, use a opção "Esqueci minha senha" imediatamente e fale com a loja.\n',
    )
