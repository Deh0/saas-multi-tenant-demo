"""Confirmação de e-mail (o campo User.email_verified_at já existia no model).

O link leva um token ASSINADO pelo Django (django.core.signing) com o id do usuário e o
e-mail. Não precisa de tabela: a assinatura com a SECRET_KEY impede falsificação, o
TimestampSigner faz o link expirar e, se o e-mail da conta mudar, o token antigo deixa de valer.
A compra não é bloqueada: confirmar o e-mail evita que avisos e a recuperação de senha
se percam por um erro de digitação.
"""

from django.contrib.auth import get_user_model
from django.core import signing
from django.utils import timezone

from apps.shared.core.emails import enviar_email, nome_da_loja, url_da_loja

from .auditoria import registrar
from .models import AuditLog

SALT = "users.verificacao-email"
VALIDADE = 3 * 24 * 3600  # 3 dias


class TokenInvalido(Exception):
    pass


def gerar_token(user):
    return signing.TimestampSigner(salt=SALT).sign_object({"id": user.pk, "email": user.email})


def enviar_confirmacao(user):
    link = url_da_loja(f"/confirmar-email?token={gerar_token(user)}")
    loja = nome_da_loja()
    return enviar_email(
        user.email,
        f"{loja}: confirme o seu e-mail",
        f"Olá, {user.name}!\n\nConfirme que este e-mail é seu para receber os avisos dos pedidos "
        f"e poder recuperar a senha quando precisar:\n\n{link}\n\n"
        "O link vale por 3 dias. Se você não criou uma conta, ignore esta mensagem.\n",
    )


def confirmar(request, token):
    try:
        dados = signing.TimestampSigner(salt=SALT).unsign_object(token, max_age=VALIDADE)
    except signing.BadSignature as erro:  # inclui SignatureExpired
        raise TokenInvalido from erro
    user = get_user_model().objects.filter(pk=dados.get("id"), email=dados.get("email"), is_active=True).first()
    if user is None:
        raise TokenInvalido
    if user.email_verified_at is None:
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified_at"])
        registrar(request, AuditLog.EMAIL_CONFIRMADO, user=user)
    return user
